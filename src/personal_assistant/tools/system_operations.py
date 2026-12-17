"""Cross-platform command, process, service and development-environment primitives.

Mutating actions are declared for later integration but remain blocked by policy.
"""
from __future__ import annotations
import os, platform, shutil, subprocess
from pathlib import Path

MAX_COMMAND_SECONDS = 30
MAX_OUTPUT_CHARS = 20000


def _platform_name() -> str:
    value = platform.system().lower()
    return value if value in {"windows", "linux", "darwin"} else "unsupported"


def _shell_argv(command: str, shell: str = "auto") -> list[str]:
    if not isinstance(command, str) or not command.strip() or len(command) > 8000:
        raise ValueError("الأمر غير صالح أو يتجاوز الحد المسموح.")
    os_name = _platform_name()
    choice = (shell or "auto").lower()
    if choice == "auto":
        choice = "powershell" if os_name == "windows" else ("zsh" if os_name == "darwin" else "bash")
    if choice in {"powershell", "pwsh"}:
        exe = shutil.which("pwsh") or shutil.which("powershell")
        if not exe: raise RuntimeError("PowerShell غير مثبت أو غير موجود في PATH.")
        return [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command]
    if choice == "cmd":
        if os_name != "windows": raise ValueError("CMD متاح على Windows فقط.")
        return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", command]
    if choice in {"bash", "zsh", "sh"}:
        if os_name == "windows": raise ValueError("Shell Unix غير متاح على Windows دون بيئة توافق.")
        exe = shutil.which(choice)
        if not exe: raise RuntimeError(f"{choice} غير مثبت.")
        return [exe, "-lc", command]
    raise ValueError("نوع shell غير مدعوم.")


def run_command(command: str, shell: str = "auto", timeout_seconds: int = 10, cwd: str | None = None) -> dict:
    timeout = max(1, min(int(timeout_seconds), MAX_COMMAND_SECONDS))
    workdir = None
    if cwd:
        workdir = Path(cwd).expanduser().resolve()
        if not workdir.is_dir(): raise ValueError("مجلد العمل غير موجود.")
    argv = _shell_argv(command, shell)
    try:
        proc = subprocess.run(argv, cwd=str(workdir) if workdir else None, capture_output=True,
                              text=True, errors="replace", timeout=timeout, check=False,
                              stdin=subprocess.DEVNULL)
        return {"platform": _platform_name(), "shell": shell, "return_code": proc.returncode,
                "stdout": (proc.stdout or "")[-MAX_OUTPUT_CHARS:],
                "stderr": (proc.stderr or "")[-MAX_OUTPUT_CHARS:], "timed_out": False}
    except subprocess.TimeoutExpired as exc:
        return {"platform": _platform_name(), "shell": shell, "return_code": None,
                "stdout": str(exc.stdout or "")[-MAX_OUTPUT_CHARS:],
                "stderr": str(exc.stderr or "")[-MAX_OUTPUT_CHARS:], "timed_out": True}


def process_list(limit: int = 50) -> dict:
    limit = max(1, min(int(limit), 200))
    system = _platform_name()
    if system == "windows":
        cmd = ["tasklist", "/FO", "CSV", "/NH"]
    elif system in {"linux", "darwin"}:
        cmd = ["ps", "-A", "-o", "pid=,ppid=,comm="]
    else: raise RuntimeError("نظام التشغيل غير مدعوم.")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
    lines = (result.stdout or "").splitlines()
    return {"platform": system, "processes": lines[:limit], "count_returned": min(len(lines), limit),
            "truncated": len(lines) > limit}


def process_terminate(pid: int) -> dict:
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 1 or pid == os.getpid():
        raise ValueError("معرّف العملية غير صالح أو محمي.")
    import signal
    os.kill(pid, signal.SIGTERM)
    return {"requested": True, "pid": pid, "signal": "SIGTERM"}


def service_status(name: str) -> dict:
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        raise ValueError("اسم الخدمة غير صالح.")
    system = _platform_name()
    if system == "linux": argv = ["systemctl", "is-active", name]
    elif system == "darwin": argv = ["launchctl", "print", f"system/{name}"]
    elif system == "windows": argv = ["sc.exe", "query", name]
    else: raise RuntimeError("نظام التشغيل غير مدعوم.")
    if not shutil.which(argv[0]): return {"service": name, "platform": system, "state": "manager_unavailable"}
    result = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=False)
    output = ((result.stdout or "") + (result.stderr or "")).strip()
    return {"service": name, "platform": system, "return_code": result.returncode, "details": output[:4000]}


def service_control(name: str, operation: str) -> dict:
    if operation not in {"start", "stop", "restart"}: raise ValueError("عملية الخدمة غير مدعومة.")
    system = _platform_name()
    if system == "linux": argv = ["systemctl", operation, name]
    elif system == "darwin": argv = ["launchctl", operation, name]
    elif system == "windows": argv = ["sc.exe", operation, name]
    else: raise RuntimeError("نظام التشغيل غير مدعوم.")
    result = subprocess.run(argv, capture_output=True, text=True, timeout=15, check=False)
    return {"service": name, "operation": operation, "return_code": result.returncode,
            "output": ((result.stdout or "") + (result.stderr or ""))[-4000:]}


def development_environment() -> dict:
    candidates = {
        "python": [("python3", "--version"), ("python", "--version")],
        "node": [("node", "--version")], "npm": [("npm", "--version")],
        "git": [("git", "--version")], "php": [("php", "--version")],
        "composer": [("composer", "--version")], "java": [("java", "-version")],
        "dotnet": [("dotnet", "--version")], "cargo": [("cargo", "--version")],
        "go": [("go", "version")], "docker": [("docker", "--version")],
    }
    found = {}
    for label, attempts in candidates.items():
        for attempt in attempts:
            exe = shutil.which(attempt[0])
            if exe:
                result = subprocess.run([exe, *attempt[1:]], capture_output=True, text=True, timeout=5, check=False)
                found[label] = {"path": exe, "version": ((result.stdout or "") + (result.stderr or "")).strip().splitlines()[:2]}
                break
    return {"platform": _platform_name(), "architecture": platform.machine(), "tools": found}


def run_project(command: str, cwd: str, shell: str = "auto", timeout_seconds: int = 30) -> dict:
    if not cwd: raise ValueError("مجلد المشروع مطلوب.")
    return run_command(command, shell=shell, timeout_seconds=timeout_seconds, cwd=cwd)
