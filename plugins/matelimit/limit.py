#!/usr/bin/env python3
"""
Mate NAS IP/MAC Rate Limiter, Kick & Blacklist Engine (/etc/matelimit/limit.py)

Coexists cleanly with /etc/ocguard/meter.py on br-lan clsact:
  - pref 10..49   : matelimit BLACKLIST (L2 drop ingress/egress, before LAN bypass)
  - pref 50       : meter.py LAN-local bypass (192.168.1.0/24 action pass) — untouched
  - pref 1000..1999: meter.py traffic counters — untouched
  - pref 2000..2999: matelimit RATE LIMIT (act_police drop, internet only, LAN/NAS full speed)
"""

import json
import os
import re
import subprocess
import sys
import time

os.umask(0o077)

BASE_DIR = "/etc/matelimit"
CONF_PATH = os.path.join(BASE_DIR, "config.json")
METER_PATH = "/tmp/oc-meter"
LEASES_PATH = "/tmp/dhcp.leases"
LAN_DEV = "br-lan"
WIFI_UBUS = "hostapd.wlan0"
MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")

BLK_PREF_MIN, BLK_PREF_MAX = 10, 49
LIM_PREF_MIN, LIM_PREF_MAX = 2000, 2999


def run(cmd, check=False):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=8)
        if check and p.returncode != 0:
            raise RuntimeError(p.stderr.strip() or p.stdout.strip() or f"rc={p.returncode}")
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        if check:
            raise
        return 1, "", str(e)


def norm_mac(mac):
    m = (mac or "").strip().lower()
    if not MAC_RE.match(m):
        return ""
    return m


def load_conf():
    try:
        with open(CONF_PATH, "r") as f:
            d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("devices"), dict):
                return d
    except Exception:
        pass
    return {"devices": {}}


def save_conf(conf):
    os.makedirs(BASE_DIR, exist_ok=True)
    tmp = CONF_PATH + ".new"
    with open(tmp, "w") as f:
        json.dump(conf, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONF_PATH)


def read_wifi_clients():
    rc, out, _ = run(["ubus", "call", WIFI_UBUS, "get_clients"])
    if rc != 0 or not out.strip():
        return {}
    try:
        data = json.loads(out)
        return {norm_mac(k): v for k, v in data.get("clients", {}).items() if norm_mac(k)}
    except Exception:
        return {}


def read_leases():
    res = {}
    try:
        with open(LEASES_PATH, "r") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 4:
                    exp, mac, ip, host = parts[0], norm_mac(parts[1]), parts[2], parts[3]
                    if mac:
                        res[mac] = {
                            "ip": ip,
                            "host": "" if host == "*" else host,
                            "exp": int(exp) if exp.isdigit() else 0,
                        }
    except Exception:
        pass
    return res


def read_neigh():
    # Returns mac -> {ip, state, online}
    res = {}
    rc, out, _ = run(["ip", "-4", "neigh", "show", "dev", LAN_DEV])
    if rc != 0:
        return res
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        ip = parts[0]
        if "lladdr" in parts:
            idx = parts.index("lladdr")
            if idx + 1 < len(parts):
                mac = norm_mac(parts[idx + 1])
                state = parts[-1]
                if mac:
                    # Prefer REACHABLE/DELAY/PROBE over STALE
                    prev = res.get(mac)
                    rank = {"REACHABLE": 3, "DELAY": 2, "PROBE": 2, "STALE": 1}.get(state, 0)
                    prev_rank = prev["rank"] if prev else -1
                    if rank >= prev_rank:
                        res[mac] = {"ip": ip, "state": state, "rank": rank}
    return res


def read_meter():
    try:
        with open(METER_PATH, "r") as f:
            return json.load(f).get("rows", {})
    except Exception:
        return {}


def list_devices(caller_ip=""):
    conf = load_conf()
    cfg_devs = conf.get("devices", {})
    wifi = read_wifi_clients()
    leases = read_leases()
    neigh = read_neigh()
    meter = read_meter()

    all_macs = set(cfg_devs.keys()) | set(wifi.keys()) | set(leases.keys()) | set(neigh.keys())
    items = []
    for mac in sorted(all_macs):
        if not norm_mac(mac):
            continue
        w = wifi.get(mac)
        l = leases.get(mac, {})
        n = neigh.get(mac, {})
        m = meter.get(mac, {})
        c = cfg_devs.get(mac, {})

        ip = l.get("ip") or n.get("ip") or m.get("ip") or c.get("last_ip") or ""
        host = l.get("host") or m.get("name") or ""
        if host == "未命名设备":
            host = ""
        note = c.get("note", "").strip()
        name = note or host or "未命名设备"

        in_wifi = w is not None and bool(w.get("authorized", True))
        n_state = n.get("state", "")
        online = in_wifi or (n_state in ("REACHABLE", "DELAY", "PROBE"))
        if in_wifi:
            conn = "Wi-Fi"
            signal = w.get("signal")
        elif n_state in ("REACHABLE", "DELAY", "PROBE"):
            conn = "有线"
            signal = None
        else:
            conn = "离线"
            signal = None

        is_self = bool(caller_ip and ip and ip == caller_ip)
        is_random_mac = bool(int(mac.split(":")[0], 16) & 0x02)

        items.append({
            "mac": mac,
            "ip": ip,
            "name": name,
            "host": host,
            "note": note,
            "conn": conn,
            "online": online,
            "signal": signal,
            "self": is_self,
            "random_mac": is_random_mac,
            "down_kbs": int(c.get("down_kbs", 0) or 0),
            "up_kbs": int(c.get("up_kbs", 0) or 0),
            "blocked": bool(c.get("blocked", False)),
            "downs": int(m.get("downs", 0) or 0),
            "ups": int(m.get("ups", 0) or 0),
            "down_total": int(m.get("down", 0) or 0),
            "up_total": int(m.get("up", 0) or 0),
        })

    # Sort: self first, then online, then blocked, then IP
    def sort_key(x):
        ip_parts = tuple(int(p) for p in x["ip"].split(".")) if re.match(r"^\d+\.\d+\.\d+\.\d+$", x["ip"]) else (999, 999, 999, 999)
        return (0 if x["self"] else 1, 0 if x["online"] else 1, 0 if x["blocked"] else 1, ip_parts, x["mac"])

    items.sort(key=sort_key)
    return items


def ensure_clsact():
    _, out, _ = run(["tc", "qdisc", "show", "dev", LAN_DEV])
    if "clsact" not in out:
        run(["tc", "qdisc", "add", "dev", LAN_DEV, "clsact"])
        # Preserve meter.py's pref 50 LAN bypass so NAS/LuCI stay full speed
        run(["tc", "filter", "add", "dev", LAN_DEV, "ingress", "pref", "50",
             "protocol", "ip", "u32", "match", "ip", "dst", "192.168.1.0/24", "action", "pass"])
        run(["tc", "filter", "add", "dev", LAN_DEV, "egress", "pref", "50",
             "protocol", "ip", "u32", "match", "ip", "src", "192.168.1.0/24", "action", "pass"])


def clear_tc_range(direction, pmin, pmax):
    _, out, _ = run(["tc", "filter", "show", "dev", LAN_DEV, direction])
    prefs = set()
    for line in out.splitlines():
        m = re.search(r"\bpref\s+(\d+)\b", line)
        if m:
            p = int(m.group(1))
            if pmin <= p <= pmax:
                prefs.add(p)
    for p in sorted(prefs):
        run(["tc", "filter", "del", "dev", LAN_DEV, direction, "pref", str(p)])


def sync_iptables_block(blocked_macs):
    for ipt in ("iptables", "ip6tables"):
        # Create chain if missing
        rc, _, _ = run([ipt, "-L", "MATELIMIT_BLK", "-n"])
        if rc != 0:
            run([ipt, "-N", "MATELIMIT_BLK"])
        else:
            run([ipt, "-F", "MATELIMIT_BLK"])

        # Ensure jump at top of FORWARD and INPUT
        for chain in ("FORWARD", "INPUT"):
            rc, _, _ = run([ipt, "-C", chain, "-j", "MATELIMIT_BLK"])
            if rc != 0:
                run([ipt, "-I", chain, "1", "-j", "MATELIMIT_BLK"])

        for mac in blocked_macs:
            run([ipt, "-A", "MATELIMIT_BLK", "-m", "mac", "--mac-source", mac, "-j", "DROP"])


def apply_rules():
    conf = load_conf()
    devs = conf.get("devices", {})
    ensure_clsact()

    # Clear only our own tc priority bands
    for d in ("ingress", "egress"):
        clear_tc_range(d, BLK_PREF_MIN, BLK_PREF_MAX)
        clear_tc_range(d, LIM_PREF_MIN, LIM_PREF_MAX)

    blocked_macs = []
    blk_pref = BLK_PREF_MIN
    lim_pref = LIM_PREF_MIN

    for mac in sorted(devs.keys()):
        m = norm_mac(mac)
        if not m:
            continue
        cfg = devs[mac]
        if cfg.get("blocked"):
            blocked_macs.append(m)
            if blk_pref <= BLK_PREF_MAX:
                run(["tc", "filter", "add", "dev", LAN_DEV, "ingress", "pref", str(blk_pref),
                     "protocol", "all", "u32", "match", "ether", "src", m, "action", "drop"])
                run(["tc", "filter", "add", "dev", LAN_DEV, "egress", "pref", str(blk_pref),
                     "protocol", "all", "u32", "match", "ether", "dst", m, "action", "drop"])
                blk_pref += 1
            continue

        down_kbs = int(cfg.get("down_kbs", 0) or 0)
        up_kbs = int(cfg.get("up_kbs", 0) or 0)

        if down_kbs > 0 and lim_pref <= LIM_PREF_MAX:
            kbit = down_kbs * 8
            burst = max(32768, min(2097152, int(down_kbs * 1024 * 0.25)))
            run(["tc", "filter", "add", "dev", LAN_DEV, "egress", "pref", str(lim_pref),
                 "protocol", "all", "u32", "match", "ether", "dst", m,
                 "action", "police", "rate", f"{kbit}kbit", "burst", str(burst), "drop"])
            lim_pref += 1

        if up_kbs > 0 and lim_pref <= LIM_PREF_MAX:
            kbit = up_kbs * 8
            burst = max(32768, min(2097152, int(up_kbs * 1024 * 0.25)))
            run(["tc", "filter", "add", "dev", LAN_DEV, "ingress", "pref", str(lim_pref),
                 "protocol", "all", "u32", "match", "ether", "src", m,
                 "action", "police", "rate", f"{kbit}kbit", "burst", str(burst), "drop"])
            lim_pref += 1

    sync_iptables_block(blocked_macs)
    return {"ok": True, "blocked": len(blocked_macs), "limited": (lim_pref - LIM_PREF_MIN)}


def kick_wifi(mac, ban_ms=60000):
    payload = json.dumps({
        "addr": mac,
        "reason": 5,
        "deauth": True,
        "ban_time": int(ban_ms),
    })
    rc, _, err = run(["ubus", "call", WIFI_UBUS, "del_client", payload])
    return rc == 0, err.strip()


def caller_mac_for_ip(caller_ip):
    if not caller_ip:
        return ""
    for mac, l in read_leases().items():
        if l.get("ip") == caller_ip:
            return mac
    for mac, n in read_neigh().items():
        if n.get("ip") == caller_ip:
            return mac
    return ""


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "status"

    if cmd == "status":
        caller_ip = args[1] if len(args) > 1 else ""
        devs = list_devices(caller_ip)
        out = {
            "ok": True,
            "time": int(time.time()),
            "caller_ip": caller_ip,
            "online_count": sum(1 for d in devs if d["online"]),
            "limited_count": sum(1 for d in devs if not d["blocked"] and (d["down_kbs"] > 0 or d["up_kbs"] > 0)),
            "blocked_count": sum(1 for d in devs if d["blocked"]),
            "devices": devs,
        }
        print(json.dumps(out, ensure_ascii=False))
        return

    if cmd == "apply":
        print(json.dumps(apply_rules(), ensure_ascii=False))
        return

    if cmd == "set":
        # set <caller_ip> <mac> <down_kbs> <up_kbs> [note]
        caller_ip = args[1] if len(args) > 1 else ""
        mac = norm_mac(args[2] if len(args) > 2 else "")
        if not mac:
            print(json.dumps({"ok": False, "error": "MAC 地址无效"}, ensure_ascii=False))
            return
        try:
            down_kbs = max(0, min(1048576, int(args[3])))
            up_kbs = max(0, min(1048576, int(args[4])))
        except Exception:
            print(json.dumps({"ok": False, "error": "限速数值无效"}, ensure_ascii=False))
            return
        note = args[5].strip()[:32] if len(args) > 5 else None

        conf = load_conf()
        cur = conf["devices"].get(mac, {})
        cur["down_kbs"] = down_kbs
        cur["up_kbs"] = up_kbs
        if note is not None:
            cur["note"] = note
        leases = read_leases()
        if mac in leases:
            cur["last_ip"] = leases[mac]["ip"]
        cur["updated"] = int(time.time())

        if not cur.get("blocked") and down_kbs == 0 and up_kbs == 0 and not cur.get("note"):
            conf["devices"].pop(mac, None)
        else:
            conf["devices"][mac] = cur
        save_conf(conf)
        apply_rules()
        print(json.dumps({"ok": True}, ensure_ascii=False))
        return

    if cmd == "kick":
        # kick <caller_ip> <mac> [seconds]
        caller_ip = args[1] if len(args) > 1 else ""
        mac = norm_mac(args[2] if len(args) > 2 else "")
        secs = int(args[3]) if len(args) > 3 and args[3].isdigit() else 60
        secs = max(10, min(3600, secs))
        if not mac:
            print(json.dumps({"ok": False, "error": "MAC 地址无效"}, ensure_ascii=False))
            return
        if mac == caller_mac_for_ip(caller_ip):
            print(json.dumps({"ok": False, "error": "不能踢出当前正在操作的本机设备"}, ensure_ascii=False))
            return
        wifi = read_wifi_clients()
        if mac in wifi:
            ok, err = kick_wifi(mac, secs * 1000)
            if ok:
                print(json.dumps({"ok": True, "msg": f"已将该 Wi-Fi 设备踢出（{secs} 秒内禁止重连）"}, ensure_ascii=False))
            else:
                print(json.dumps({"ok": False, "error": f"踢出失败：{err}"}, ensure_ascii=False))
        else:
            print(json.dumps({"ok": False, "error": "该设备当前未连接 Wi-Fi（有线或已离线）；如需永久断网请使用「拉黑」"}, ensure_ascii=False))
        return

    if cmd in ("block", "unblock"):
        caller_ip = args[1] if len(args) > 1 else ""
        mac = norm_mac(args[2] if len(args) > 2 else "")
        if not mac:
            print(json.dumps({"ok": False, "error": "MAC 地址无效"}, ensure_ascii=False))
            return
        if cmd == "block" and mac == caller_mac_for_ip(caller_ip):
            print(json.dumps({"ok": False, "error": "不能拉黑当前正在操作的本机设备"}, ensure_ascii=False))
            return

        conf = load_conf()
        cur = conf["devices"].get(mac, {})
        cur["blocked"] = (cmd == "block")
        leases = read_leases()
        if mac in leases:
            cur["last_ip"] = leases[mac]["ip"]
        cur["updated"] = int(time.time())

        if not cur["blocked"] and int(cur.get("down_kbs", 0) or 0) == 0 and int(cur.get("up_kbs", 0) or 0) == 0 and not cur.get("note"):
            conf["devices"].pop(mac, None)
        else:
            conf["devices"][mac] = cur
        save_conf(conf)
        apply_rules()

        if cmd == "block":
            wifi = read_wifi_clients()
            if mac in wifi:
                kick_wifi(mac, 10000)
        print(json.dumps({"ok": True}, ensure_ascii=False))
        return

    print(json.dumps({"ok": False, "error": "未知操作"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
