"""Read-only, bounded Linux inspection tools. No arbitrary shell execution."""
from __future__ import annotations
import os
import platform
import shutil
import subprocess
from pathlib import Path

ALLOWED_SERVICES = {
    "deyaa-personal-assistant.service": "user",
    "deyaa-assistant-web.service": "user",
    "mariadb.service": "system",
}

def _run_fixed(args: list[str], timeout: float = 3.0) -> str:
    uid=os.getuid()
    env={
        "PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C",
        "HOME":str(Path.home()),
        "XDG_RUNTIME_DIR":f"/run/user/{uid}",
        "DBUS_SESSION_BUS_ADDRESS":f"unix:path=/run/user/{uid}/bus",
    }
    result=subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          check=False, env=env)
    output=(result.stdout or result.stderr).strip()
    return output[:12_000]

def overview() -> dict:
    mem={}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value=line.split(":",1)
            if key in {"MemTotal","MemAvailable","SwapTotal","SwapFree"}:
                mem[key]=int(value.strip().split()[0])*1024
    except (OSError, ValueError):
        mem={}
    uptime=None
    try: uptime=float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError): pass
    return {
        "hostname": platform.node(),
        "os": platform.platform(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "memory_bytes": mem,
        "uptime_seconds": uptime,
    }

def disk_usage() -> dict:
    paths={"/":"/", "home":str(Path.home()), "project":str(Path(__file__).resolve().parents[3])}
    result={}
    for label, raw in paths.items():
        path=Path(raw)
        try:
            usage=shutil.disk_usage(path)
            result[label]={"path":str(path),"total_bytes":usage.total,
                           "used_bytes":usage.used,"free_bytes":usage.free}
        except OSError as exc:
            result[label]={"error":type(exc).__name__}
    return result

def process_summary(limit: int = 10) -> dict:
    limit=max(1,min(limit,20))
    output=_run_fixed(["/usr/bin/ps","-eo","pid,comm,pcpu,pmem","--sort=-pcpu"])
    lines=output.splitlines()
    return {"processes":lines[:limit+1], "count":max(0,len(lines)-1)}

def service_status(service: str) -> dict:
    if service not in ALLOWED_SERVICES:
        raise PermissionError("اسم الخدمة غير موجود في القائمة المسموح بها.")
    scope=ALLOWED_SERVICES[service]
    args=["/usr/bin/systemctl"]
    if scope=="user":
        args.append("--user")
    args.extend(["is-active",service])
    try:
        state=_run_fixed(args,timeout=3.0)
        if state not in {"active","inactive","failed","activating","deactivating","unknown"}:
            state="unknown"
    except (OSError, subprocess.TimeoutExpired):
        state="unavailable"
    return {"service":service,"scope":scope,"state":state}

def execute(action: str, payload: dict) -> dict:
    if action=="overview":
        return overview()
    if action=="disk_usage":
        return disk_usage()
    if action=="process_summary":
        return process_summary(payload.get("limit",10))
    if action=="service_status":
        return service_status(payload["service"])
    raise PermissionError("عملية Linux غير مسموح بها.")
