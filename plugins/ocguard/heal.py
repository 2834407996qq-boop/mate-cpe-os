#!/usr/bin/env python3
"""
One-click self-healing toolkit for Mate NAS OpenClash (/etc/ocguard/heal.py)
Actions:
  - fast     : auto-fix stuck proxy groups -> recheck delays -> close hung connections -> re-enable smart mode
  - flush    : close hung Clash connections + flush dnsmasq cache (no restart)
  - restart  : safe restart OpenClash + reload dnsmasq + re-enable smart mode
  - rollback : restore /etc/ocguard/good.yaml -> restart OpenClash
"""

import fcntl
import json
import os
import shutil
import subprocess as sp
import sys
import time
import urllib.parse as P
import urllib.request as U

BASE = "/etc/ocguard"
TMP = "/tmp/ocguard"
LOCK = "/tmp/ocguard-heal.lock"
HOST = "192.168.1.1"
RAW = "/etc/openclash/config/MateNAS.yaml"
GOOD = os.path.join(BASE, "good.yaml")
DIRECT_FLAG = os.path.join(BASE, "direct")


def uci_get(k, default=""):
    try:
        out = sp.check_output(["uci", "-q", "get", "openclash.config." + k], text=True, timeout=3).strip()
        return out or default
    except Exception:
        return default


def api(path, method="GET", body=None, timeout=4):
    port = uci_get("cn_port", "9090")
    pwd = uci_get("dashboard_password", "")
    url = f"http://{HOST}:{port}/{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = U.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + pwd,
        "Content-Type": "application/json",
    })
    with U.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def trigger_guard(cmd):
    try:
        os.makedirs(TMP, exist_ok=True)
        nxt = os.path.join(TMP, "next")
        act = os.path.join(TMP, "action")
        with open(nxt, "w") as f:
            f.write(cmd)
        os.replace(nxt, act)
    except Exception:
        pass


def clear_direct():
    try:
        if os.path.exists(DIRECT_FLAG):
            os.unlink(DIRECT_FLAG)
    except Exception:
        pass


def flush_dns_and_conns():
    closed = False
    try:
        api("connections", method="DELETE", timeout=3)
        closed = True
    except Exception:
        pass
    dns = sp.run(["killall", "-HUP", "dnsmasq"], stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    return closed and dns.returncode == 0


def recheck_group(group, url="https://www.gstatic.com/generate_204", timeout_ms=3500):
    try:
        q = P.urlencode({"url": url, "timeout": timeout_ms})
        res = api(f"group/{P.quote(group, safe='')}/delay?{q}", timeout=6)
        return sum(1 for v in res.values() if isinstance(v, int) and v > 0)
    except Exception:
        return -1


def do_fast():
    if uci_get("config_path") != RAW:
        return {"ok":False,"error":"当前订阅不适用 MateNAS 自动换线，请使用下方节点选择"}
    steps = []
    try:
        proxies = api("proxies", timeout=4).get("proxies", {})
    except Exception:
        return {
            "ok": False,
            "error": "分流内核接口无响应，请点击「重启分流内核」恢复",
        }

    # 1. Switch default/Google/AI selectors to auto-failover groups if stuck on single node or broken
    preferred = [
        ("节点选择", ["故障转移", "自动选择", "⚡ 智能优选"]),
        ("📢 谷歌服务", ["节点选择", "自动选择"]),
        ("🐟 漏网之鱼", ["节点选择", "自动选择"]),
        ("🤖 AI服务", ["🤖 AI优选"]),
    ]
    for grp, candidates in preferred:
        info = proxies.get(grp)
        if not info or info.get("type") != "Selector":
            continue
        cur = info.get("now", "")
        opts = info.get("all", [])
        if cur not in candidates:
            for cand in candidates:
                if cand in opts:
                    try:
                        api(f"proxies/{P.quote(grp, safe='')}", method="PUT", body={"name": cand}, timeout=3)
                        steps.append(f"{grp}→{cand}")
                    except Exception:
                        pass
                    break

    # 2. Force delay recheck on failover/auto groups
    ok_fb = recheck_group("故障转移", "https://www.gstatic.com/generate_204", 3500)
    ok_ai = recheck_group("🤖 AI优选", "https://chatgpt.com/cdn-cgi/trace", 4000)
    recheck_group("🧠 AI自动", "https://chatgpt.com/cdn-cgi/trace", 4000)

    # 3. Clear hung connections & reload dnsmasq
    closed = flush_dns_and_conns()

    # 4. Re-enable smart mode & trigger immediate probe
    clear_direct()
    trigger_guard("smart")

    sp.run(["logger", "-t", "ocguard", f"heal_fast steps={steps} fb={ok_fb} ai={ok_ai} closed={closed}"])
    summary = []
    if steps:
        summary.append("已切回自动故障转移（" + "、".join(steps) + "）")
    if ok_fb >= 0:
        summary.append(f"常规可用节点 {ok_fb} 个")
    if ok_ai >= 0:
        summary.append(f"AI 可用线路 {ok_ai} 条")
    if not closed: summary.append("连接或 DNS 未完全刷新")
    if closed:
        summary.append("已清理卡死连接并刷新 DNS")
    return {"ok": True, "msg": "；".join(summary) if summary else "已触发重新测速与恢复"}


def do_flush():
    closed = flush_dns_and_conns()
    trigger_guard("test")
    sp.run(["logger", "-t", "ocguard", f"heal_flush closed={closed}"])
    return {
        "ok": closed, "error": "连接或 DNS 未能完全刷新",
        "msg": "已清理所有旧连接并刷新 DNS 缓存" if closed else "连接或 DNS 未能完全刷新",
    }


def do_restart():
    clear_direct()
    sp.run(["killall", "-HUP", "dnsmasq"], stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    sp.Popen(
        ["/bin/sh", "-c", "/etc/init.d/openclash restart >/dev/null 2>&1; /etc/init.d/dnsmasq reload >/dev/null 2>&1"],
        stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL, start_new_session=True,
    )
    trigger_guard("smart")
    sp.run(["logger", "-t", "ocguard", "heal_restart triggered"])
    return {"ok": True, "msg": "已提交内核重启"}


def do_rollback():
    if not os.path.isfile(GOOD) or os.path.getsize(GOOD) < 500:
        return {"ok": False, "error": "未找到可用的历史备份配置 (good.yaml)"}
    try:
        if uci_get("config_path") != RAW:
            return {"ok":False,"error":"当前订阅不是 MateNAS，未覆盖配置"}
        stage = RAW + ".restore-tmp"
        shutil.copy2(GOOD, stage)
        os.chmod(stage, 0o600)
        if sp.run(["/etc/openclash/core/clash_meta","-t","-d","/etc/openclash","-f",stage],stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=12).returncode:
            os.unlink(stage)
            return {"ok":False,"error":"备份未通过内核校验，已保留当前配置"}
        backup = os.path.join(BASE,"before-rollback.yaml")
        shutil.copy2(RAW, backup+".tmp")
        os.chmod(backup+".tmp",0o600)
        os.replace(backup+".tmp",backup)
        os.replace(stage, RAW)
    except Exception as e:
        return {"ok": False, "error": f"恢复备份失败：{e}"}
    clear_direct()
    sp.Popen(
        ["/bin/sh", "-c", "/etc/init.d/openclash restart >/dev/null 2>&1"],
        stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL, start_new_session=True,
    )
    trigger_guard("smart")
    sp.run(["logger", "-t", "ocguard", "heal_rollback triggered"])
    return {"ok": True, "msg": "已恢复备份并提交重启"}


def main():
    op = sys.argv[1] if len(sys.argv) > 1 else "fast"
    with open(LOCK, "w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"ok": False, "error": "已有补救任务正在执行，请稍候几秒"}, ensure_ascii=False))
            return

        if op == "fast":
            res = do_fast()
        elif op == "flush":
            res = do_flush()
        elif op == "restart":
            res = do_restart()
        elif op == "rollback":
            res = do_rollback()
        else:
            res = {"ok": False, "error": "未知补救操作"}
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
