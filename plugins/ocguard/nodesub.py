#!/usr/bin/env python3
"""
Manual Node Picker & Easy Subscription Manager for Mate NAS (/etc/ocguard/nodesub.py)
Endpoints:
  - nodes_list              : list selectable groups, nodes with live delays, auto vs manual state
  - nodes_pick <grp> <node> : switch selector group to chosen node (and optionally close stale conns)
  - nodes_auto              : restore auto-failover mode on default & AI groups
  - nodes_test <grp>        : run delay test on group via Clash API
  - subs_list               : list OpenClash subscriptions & active config (URLs masked)
  - subs_add <name> <url> <activate> : download, validate YAML, register UCI subscribe, optionally activate
  - subs_activate <name>    : switch active config_path to <name>.yaml and restart OpenClash
  - subs_update <name>      : re-download subscription YAML, validate, and restart if active
  - subs_delete <name>      : delete non-active subscription from UCI and /etc/openclash/config/
"""

import json
import os
import re
import subprocess as sp
import sys
import time
import urllib.parse as P
import urllib.request as U

os.umask(0o077)

HOST = "192.168.1.1"
CFG_DIR = "/etc/openclash/config"
NAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fa5-]{1,32}$")
AUTO_KEYWORDS = ("故障转移", "自动选择", "智能优选", "AI优选", "AI自动", "Auto", "Fallback", "URLTest", "自动")


def uci_get(key, default=""):
    try:
        out = sp.check_output(["uci", "-q", "get", key], text=True, timeout=3).strip()
        return out or default
    except Exception:
        return default


def clash_api(path, method="GET", body=None, timeout=4):
    port = uci_get("openclash.config.cn_port", "9090")
    pwd = uci_get("openclash.config.dashboard_password", "")
    url = f"http://{HOST}:{port}/{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = U.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + pwd,
        "Content-Type": "application/json",
    })
    with U.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def mask_url(url):
    if not url:
        return ""
    try:
        p = P.urlparse(url)
        return f"{p.scheme}://{p.netloc}/***" if p.netloc else "***"
    except Exception:
        return "***"


def pick_primary_groups(proxies):
    """Find the primary Default selector and AI selector dynamically (works with any subscription)."""
    selectors = [(k, v) for k, v in proxies.items() if v.get("type") == "Selector" and k != "GLOBAL"]
    if not selectors:
        return "", ""
    # Default group: largest selector (or one named Proxy/节点选择/节点选择)
    selectors.sort(key=lambda kv: (-len(kv[1].get("all", [])), kv[0]))
    default_grp = selectors[0][0]
    ai_grp = ""
    for k, _ in selectors:
        if any(w in k for w in ("AI服务", "OpenAI", "ChatGPT", "AI")):
            ai_grp = k
            break
    return default_grp, ai_grp


def is_auto_choice(proxies, choice):
    if not choice:
        return False
    info = proxies.get(choice, {})
    if info.get("type") in ("Fallback", "URLTest", "LoadBalance"):
        return True
    return any(w in choice for w in AUTO_KEYWORDS)


def nodes_list():
    try:
        proxies = clash_api("proxies", timeout=4).get("proxies", {})
    except Exception:
        return {"ok": False, "error": "分流内核未响应，请稍后重试"}

    def_grp, ai_grp = pick_primary_groups(proxies)
    if not def_grp:
        return {"ok": False, "error": "未找到可选策略组"}

    def build_group(gname):
        if not gname or gname not in proxies:
            return None
        g = proxies[gname]
        cur = g.get("now", "")
        # Resolve effective leaf node
        eff = cur
        for _ in range(5):
            nxt = proxies.get(eff, {})
            if nxt.get("now"):
                eff = nxt["now"]
            else:
                break
        items = []
        for name in g.get("all", []):
            p = proxies.get(name, {})
            ptype = p.get("type", "")
            is_grp = ptype in ("Selector", "URLTest", "Fallback", "LoadBalance")
            hist = p.get("history") or []
            delay = hist[-1].get("delay") if hist else None
            # For group items, resolve delay from their active node if missing
            if delay is None and is_grp and p.get("now"):
                subh = (proxies.get(p["now"], {}).get("history") or [])
                delay = subh[-1].get("delay") if subh else None
            items.append({
                "name": name,
                "type": ptype,
                "is_group": is_grp,
                "delay": delay,
                "active": (name == cur),
            })
        return {
            "name": gname,
            "now": cur,
            "effective": eff,
            "auto": is_auto_choice(proxies, cur),
            "items": items,
        }

    dg = build_group(def_grp)
    ag = build_group(ai_grp) if ai_grp and ai_grp != def_grp else None
    manual_mode = (not dg["auto"]) or (ag is not None and not ag["auto"])
    return {
        "ok": True,
        "manual": manual_mode,
        "default_group": dg,
        "ai_group": ag,
    }


def nodes_pick(grp, node, clear_conns=True):
    try:
        clash_api(f"proxies/{P.quote(grp, safe='')}", method="PUT", body={"name": node}, timeout=4)
        if clear_conns:
            try:
                clash_api("connections", method="DELETE", timeout=2)
            except Exception:
                pass
        return {"ok": True, "msg": f"已切换「{grp}」至 {node}"}
    except Exception as e:
        return {"ok": False, "error": f"切换节点失败：{e}"}


def nodes_auto():
    try:
        proxies = clash_api("proxies", timeout=4).get("proxies", {})
    except Exception:
        return {"ok": False, "error": "分流内核未响应"}

    def_grp, ai_grp = pick_primary_groups(proxies)
    changed = []

    def pick_auto_for(gname, prefs):
        if not gname or gname not in proxies:
            return
        opts = proxies[gname].get("all", [])
        target = ""
        for cand in prefs:
            if cand in opts:
                target = cand
                break
        if not target:
            for o in opts:
                if proxies.get(o, {}).get("type") in ("Fallback", "URLTest"):
                    target = o
                    break
        if target:
            clash_api(f"proxies/{P.quote(gname, safe='')}", method="PUT", body={"name": target}, timeout=3)
            changed.append(f"{gname}→{target}")

    pick_auto_for(def_grp, ["故障转移", "自动选择", "⚡ 智能优选"])
    if ai_grp and ai_grp != def_grp:
        pick_auto_for(ai_grp, ["🤖 AI优选", "🧠 AI自动", "故障转移", "自动选择"])
    try:
        clash_api("connections", method="DELETE", timeout=2)
    except Exception:
        pass
    return {"ok": True, "msg": "已切回自动故障转移" + ("（" + "、".join(changed) + "）" if changed else "")}


def nodes_test(grp):
    try:
        url = "https://chatgpt.com/cdn-cgi/trace" if ("AI" in grp or "OpenAI" in grp) else "https://www.gstatic.com/generate_204"
        q = P.urlencode({"url": url, "timeout": 3500})
        res = clash_api(f"group/{P.quote(grp, safe='')}/delay?{q}", timeout=10)
        ok_cnt = sum(1 for v in res.values() if isinstance(v, int) and v > 0)
        return {"ok": True, "tested": len(res), "reachable": ok_cnt, "msg": f"测速完成：{ok_cnt} / {len(res)} 个节点可用"}
    except Exception as e:
        return {"ok": False, "error": f"测速超时或失败：{e}"}


# ---------------- Subscription Management ----------------

def read_uci_subs():
    out = ""
    try:
        out = sp.check_output(["uci", "-q", "show", "openclash"], text=True, timeout=3)
    except Exception:
        return {}
    subs = {}
    for line in out.splitlines():
        m = re.match(r"^openclash\.([^.=]+)=config_subscribe$", line)
        if m:
            subs.setdefault(m.group(1), {"sec": m.group(1)})
    for line in out.splitlines():
        m = re.match(r"^openclash\.([^.=]+)\.([^=]+)='(.*)'$", line)
        if m and m.group(1) in subs:
            subs[m.group(1)][m.group(2)] = m.group(3)
    return subs


def count_yaml_proxies(path):
    try:
        out = sp.check_output([
            "ruby", "-ryaml", "-e",
            "d=YAML.load_file(ARGV[0],aliases:true); "
            "p=d.is_a?(Hash) ? (d['proxies'].is_a?(Array) ? d['proxies'].length : 0) : -1; "
            "pp=d.is_a?(Hash) && d['proxy-providers'].is_a?(Hash) ? d['proxy-providers'].length : 0; "
            "puts \"#{p},#{pp}\"",
            path
        ], text=True, stderr=sp.DEVNULL, timeout=6).strip()
        a, b = out.split(",")
        return int(a), int(b)
    except Exception:
        return -1, 0


def subs_list():
    active_path = uci_get("openclash.config.config_path", "")
    active_base = os.path.basename(active_path)
    uci_subs = read_uci_subs()
    by_name = {}

    for sec, info in uci_subs.items():
        name = info.get("name") or sec
        by_name[name] = {
            "sec": sec,
            "name": name,
            "url_masked": mask_url(info.get("address", "")),
            "has_url": bool(info.get("address")),
            "enabled": info.get("enabled", "1") == "1",
        }

    if os.path.isdir(CFG_DIR):
        for fn in sorted(os.listdir(CFG_DIR)):
            if not fn.endswith((".yaml", ".yml")):
                continue
            name = os.path.splitext(fn)[0]
            by_name.setdefault(name, {
                "sec": "",
                "name": name,
                "url_masked": "本地配置",
                "has_url": False,
                "enabled": True,
            })

    items = []
    for name, info in sorted(by_name.items()):
        fp = os.path.join(CFG_DIR, name + ".yaml")
        if not os.path.isfile(fp) and os.path.isfile(os.path.join(CFG_DIR, name + ".yml")):
            fp = os.path.join(CFG_DIR, name + ".yml")
        exists = os.path.isfile(fp)
        st = os.stat(fp) if exists else None
        p_cnt, pp_cnt = count_yaml_proxies(fp) if exists else (0, 0)
        items.append({
            "sec": info["sec"],
            "name": name,
            "file": os.path.basename(fp),
            "active": (os.path.basename(fp) == active_base),
            "url_masked": info["url_masked"],
            "has_url": info["has_url"],
            "size": st.st_size if st else 0,
            "mtime": int(st.st_mtime) if st else 0,
            "proxies": max(0, p_cnt),
            "providers": pp_cnt,
        })

    items.sort(key=lambda x: (0 if x["active"] else 1, x["name"]))
    return {"ok": True, "active": active_base, "items": items}


def download_and_validate(url, dest_path):
    if not re.match(r"^https?://", url.strip()):
        return False, "订阅链接必须以 http:// 或 https:// 开头", 0
    tmp = dest_path + ".dl.tmp"
    try:
        # Use curl for better TLS/redirect compatibility on OpenWrt
        r = sp.run([
            "curl", "-fsSL", "--max-time", "18",
            "-A", "clash.meta",
            "-o", tmp, url.strip()
        ], stdout=sp.PIPE, stderr=sp.PIPE, text=True, timeout=22)
        if r.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) < 100:
            raise RuntimeError(r.stderr.strip() or f"下载失败 (curl={r.returncode})")
        p_cnt, pp_cnt = count_yaml_proxies(tmp)
        if p_cnt < 0 or (p_cnt == 0 and pp_cnt == 0):
            raise RuntimeError("下载的内容不是有效的 Clash / Mihomo YAML 订阅（未包含节点列表）")
        os.makedirs(CFG_DIR, exist_ok=True)
        os.replace(tmp, dest_path)
        return True, "", p_cnt
    except Exception as e:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass
        return False, str(e), 0


def restart_openclash_bg():
    sp.Popen(
        ["/bin/sh", "-c", "/etc/init.d/openclash restart >/dev/null 2>&1"],
        stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL, start_new_session=True,
    )


def subs_add(name, url, activate=True):
    name = (name or "").strip()
    if not NAME_RE.match(name):
        return {"ok": False, "error": "名称仅支持中英文、数字、下划线和短横线（1-32字）"}
    dest = os.path.join(CFG_DIR, name + ".yaml")
    ok, err, p_cnt = download_and_validate(url, dest)
    if not ok:
        return {"ok": False, "error": err}

    # Register/update UCI config_subscribe section
    subs = read_uci_subs()
    sec = None
    for s, info in subs.items():
        if info.get("name") == name:
            sec = s
            break
    if not sec:
        sec = "sub_" + re.sub(r"[^a-z0-9]", "", name.lower())[:12]
        if not sec or sec in subs or sec == "sub_":
            sec = "sub_" + str(int(time.time()))[-6:]
        sp.run(["uci", "set", f"openclash.{sec}=config_subscribe"], check=True)
    sp.run(["uci", "set", f"openclash.{sec}.enabled=1"], check=True)
    sp.run(["uci", "set", f"openclash.{sec}.name={name}"], check=True)
    sp.run(["uci", "set", f"openclash.{sec}.sub_convert=0"], check=True)
    sp.run(["uci", "set", f"openclash.{sec}.sub_ua=clash.meta"], check=True)
    sp.run(["uci", "set", f"openclash.{sec}.address={url.strip()}"], check=True)
    if activate:
        sp.run(["uci", "set", f"openclash.config.config_path={dest}"], check=True)
    sp.run(["uci", "commit", "openclash"], check=True)

    if activate:
        restart_openclash_bg()
        return {"ok": True, "msg": f"已导入「{name}」（{p_cnt} 个节点）并正在切换重启内核，约 15-20 秒生效"}
    return {"ok": True, "msg": f"已保存订阅「{name}」（{p_cnt} 个节点），可随时一键启用"}


def subs_activate(name):
    name = (name or "").strip()
    fp = os.path.join(CFG_DIR, name + ".yaml")
    if not os.path.isfile(fp):
        return {"ok": False, "error": "配置文件不存在"}
    sp.run(["uci", "set", f"openclash.config.config_path={fp}"], check=True)
    sp.run(["uci", "commit", "openclash"], check=True)
    restart_openclash_bg()
    return {"ok": True, "msg": f"正在切换到「{name}」并重启内核，约 15-20 秒生效"}


def subs_update(name):
    name = (name or "").strip()
    subs = read_uci_subs()
    url = ""
    for info in subs.values():
        if info.get("name") == name:
            url = info.get("address", "")
            break
    if not url:
        return {"ok": False, "error": "该配置没有绑定远程订阅链接"}
    dest = os.path.join(CFG_DIR, name + ".yaml")
    ok, err, p_cnt = download_and_validate(url, dest)
    if not ok:
        return {"ok": False, "error": f"更新失败（保留原配置）：{err}"}
    active_path = uci_get("openclash.config.config_path", "")
    if os.path.basename(active_path) == os.path.basename(dest):
        restart_openclash_bg()
        return {"ok": True, "msg": f"已更新「{name}」（{p_cnt} 个节点）并重启生效"}
    return {"ok": True, "msg": f"已更新「{name}」（{p_cnt} 个节点）"}


def subs_delete(name):
    name = (name or "").strip()
    active_base = os.path.basename(uci_get("openclash.config.config_path", ""))
    if active_base in (name + ".yaml", name + ".yml"):
        return {"ok": False, "error": "不能删除当前正在使用的订阅，请先切换到其他订阅"}
    subs = read_uci_subs()
    for sec, info in subs.items():
        if info.get("name") == name:
            sp.run(["uci", "-q", "delete", f"openclash.{sec}"])
    sp.run(["uci", "commit", "openclash"])
    for ext in (".yaml", ".yml"):
        fp = os.path.join(CFG_DIR, name + ext)
        if os.path.isfile(fp):
            os.unlink(fp)
    return {"ok": True, "msg": f"已删除订阅「{name}」"}


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "nodes_list"
    if cmd == "nodes_list":
        res = nodes_list()
    elif cmd == "nodes_pick" and len(args) >= 3:
        res = nodes_pick(args[1], args[2])
    elif cmd == "nodes_auto":
        res = nodes_auto()
    elif cmd == "nodes_test" and len(args) >= 2:
        res = nodes_test(args[1])
    elif cmd == "subs_list":
        res = subs_list()
    elif cmd == "subs_add" and len(args) >= 3:
        res = subs_add(args[1], args[2], (args[3] if len(args) > 3 else "1") == "1")
    elif cmd == "subs_activate" and len(args) >= 2:
        res = subs_activate(args[1])
    elif cmd == "subs_update" and len(args) >= 2:
        res = subs_update(args[1])
    elif cmd == "subs_delete" and len(args) >= 2:
        res = subs_delete(args[1])
    else:
        res = {"ok": False, "error": "无效参数"}
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
