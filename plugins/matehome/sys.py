#!/usr/bin/env python3
"""Read-only system summary for Mate Home (/etc/matehome/sys.py)."""
import json
import os
import subprocess as sp
import time


def read_text(p, default=""):
    try:
        with open(p, "r") as f:
            return f.read().strip()
    except Exception:
        return default


def cpu_pct():
    def snap():
        parts = read_text("/proc/stat").splitlines()[0].split()[1:]
        vals = [int(x) for x in parts[:8]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        return sum(vals), idle
    try:
        t1, i1 = snap()
        time.sleep(0.12)
        t2, i2 = snap()
        dt = max(1, t2 - t1)
        return round(100.0 * (dt - (i2 - i1)) / dt, 1)
    except Exception:
        return 0.0


def mem_info():
    m = {}
    for line in read_text("/proc/meminfo").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            m[k] = int(v.strip().split()[0])
    total = m.get("MemTotal", 0)
    avail = m.get("MemAvailable", m.get("MemFree", 0))
    used = max(0, total - avail)
    pct = round(100.0 * used / total, 1) if total else 0.0
    return {
        "total_mb": round(total / 1024),
        "used_mb": round(used / 1024),
        "avail_mb": round(avail / 1024),
        "pct": pct,
    }


def disk_info(path):
    try:
        st = os.statvfs(path)
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        used = max(0, total - free)
        return {
            "total": total,
            "free": free,
            "used": used,
            "pct": round(100.0 * free / total, 1) if total else 0.0,
        }
    except Exception:
        return {"total": 0, "free": 0, "used": 0, "pct": 0.0}


def default_wan():
    try:
        out = sp.check_output(["ip", "-4", "route", "show", "default"], text=True, timeout=2)
        for line in out.splitlines():
            parts = line.split()
            if "dev" in parts:
                return parts[parts.index("dev") + 1]
    except Exception:
        pass
    return ""


def iface_bytes(dev):
    if not dev:
        return 0, 0
    rx = int(read_text(f"/sys/class/net/{dev}/statistics/rx_bytes", "0") or 0)
    tx = int(read_text(f"/sys/class/net/{dev}/statistics/tx_bytes", "0") or 0)
    return rx, tx


def wan_ips(dev):
    if not dev:
        return "", ""
    ipv4, ipv6 = "", ""
    try:
        out = sp.check_output(["ip", "-4", "-o", "addr", "show", "dev", dev, "scope", "global"], text=True, timeout=2)
        for line in out.splitlines():
            parts = line.split()
            if "inet" in parts:
                addr = parts[parts.index("inet") + 1].split("/")[0]
                if addr:
                    ipv4 = addr
                    break
    except Exception:
        pass
    try:
        out = sp.check_output(["ip", "-6", "-o", "addr", "show", "dev", dev, "scope", "global"], text=True, timeout=2)
        cands = []
        for line in out.splitlines():
            if "deprecated" in line:
                continue
            parts = line.split()
            if "inet6" in parts:
                addr = parts[parts.index("inet6") + 1].split("/")[0]
                low = addr.lower()
                if addr and not low.startswith(("fd", "fc", "fe80:")):
                    cands.append((0 if "temporary" not in line else 1, addr))
        if cands:
            cands.sort(key=lambda x: x[0])
            ipv6 = cands[0][1]
    except Exception:
        pass
    return ipv4, ipv6


def main():
    wan = default_wan()
    ipv4, ipv6 = wan_ips(wan)
    rx, tx = iface_bytes(wan)
    temp_raw = read_text("/sys/class/thermal/thermal_zone0/temp", "0")
    temp_c = round(int(temp_raw) / 1000.0, 1) if temp_raw.isdigit() else None
    up_raw = read_text("/proc/uptime", "0").split()[0]
    uptime = int(float(up_raw)) if up_raw else 0
    conns = int(read_text("/proc/sys/net/netfilter/nf_conntrack_count", "0") or 0)
    load = read_text("/proc/loadavg", "0 0 0").split()[:3]

    out = {
        "ok": True,
        "time": time.time(),
        "uptime": uptime,
        "cpu": cpu_pct(),
        "load": load,
        "mem": mem_info(),
        "temp": temp_c,
        "nas": disk_info("/mnt/nas"),
        "overlay": disk_info("/overlay"),
        "wan": wan,
        "ipv4": ipv4,
        "ipv6": ipv6,
        "rx": rx,
        "tx": tx,
        "conns": conns,
    }
    print(json.dumps(out))


if __name__ == "__main__":
    main()
