"""Local desktop control backend. No model, network listener, or shell execution lives here."""
from __future__ import annotations

import base64
import io
import os
import platform
from typing import Any


class ComputerControlUnavailable(RuntimeError):
    pass


def _backend():
    try:
        import pyautogui
    except (ImportError, SystemExit) as exc:
        raise ComputerControlUnavailable(
            "مكتبة التحكم غير جاهزة. على Linux قد تحتاج حزمة python3-tk بالإضافة إلى computer-control."
        ) from exc
    # Disable PyAutoGUI's implicit corner fail-safe only if explicitly configured.
    # Default remains enabled as an emergency stop.
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.15
    return pyautogui


def status() -> dict[str, Any]:
    system = platform.system().lower()
    session = os.getenv("XDG_SESSION_TYPE", "").lower()
    if system == "linux" and session == "wayland":
        desktop_state = "wayland_restricted"
    elif system == "linux" and not os.getenv("DISPLAY"):
        desktop_state = "no_graphical_session"
    else:
        desktop_state = "gui_session_detected"
    try:
        gui = _backend()
        width, height = gui.size()
        available = True
        reason = None
    except (Exception, SystemExit) as exc:
        available = False
        width = height = None
        reason = str(exc)[:240]
    return {
        "available": available,
        "platform": system,
        "session_type": session or ("windows" if system == "windows" else "unknown"),
        "desktop_state": desktop_state,
        "screen": {"width": int(width), "height": int(height)} if available else None,
        "emergency_stop": "move_pointer_to_top_left_corner",
        "reason": reason,
    }


def screen_info() -> dict[str, Any]:
    result = status()
    if not result["available"]:
        raise ComputerControlUnavailable(result["reason"] or "واجهة التحكم غير متاحة.")
    return result


def screenshot(*, image_format: str = "png") -> dict[str, Any]:
    if image_format not in {"png", "jpeg"}:
        raise ValueError("صيغة الصورة يجب أن تكون png أو jpeg.")
    gui = _backend()
    image = gui.screenshot()
    buffer = io.BytesIO()
    fmt = "PNG" if image_format == "png" else "JPEG"
    image.save(buffer, format=fmt)
    return {
        "format": image_format,
        "width": int(image.width),
        "height": int(image.height),
        "encoding": "base64",
        "data": base64.b64encode(buffer.getvalue()).decode("ascii"),
    }


def _coordinate(value: Any, maximum: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < maximum:
        raise ValueError(f"الإحداثي {field} خارج حدود الشاشة.")
    return value


def move_pointer(x: int, y: int) -> dict[str, Any]:
    gui = _backend()
    width, height = gui.size()
    x = _coordinate(x, int(width), "x")
    y = _coordinate(y, int(height), "y")
    gui.moveTo(x, y, duration=0.15)
    return {"moved": True, "x": x, "y": y}


def click(x: int, y: int, *, button: str = "left", clicks: int = 1) -> dict[str, Any]:
    if button not in {"left", "right", "middle"}:
        raise ValueError("نوع النقر غير مسموح.")
    if isinstance(clicks, bool) or not isinstance(clicks, int) or clicks not in {1, 2}:
        raise ValueError("عدد النقرات يجب أن يكون 1 أو 2.")
    gui = _backend()
    width, height = gui.size()
    x = _coordinate(x, int(width), "x")
    y = _coordinate(y, int(height), "y")
    gui.click(x=x, y=y, button=button, clicks=clicks)
    return {"clicked": True, "x": x, "y": y, "button": button, "clicks": clicks}


def type_text(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text or len(text) > 2000:
        raise ValueError("النص فارغ أو أطول من الحد المسموح (2000 حرف).")
    _backend().write(text, interval=0.01)
    return {"typed": True, "characters": len(text)}


def press_key(key: str) -> dict[str, Any]:
    allowed = {
        "enter", "tab", "esc", "escape", "space", "backspace", "delete",
        "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
        "ctrl", "alt", "shift", "win", "command",
    }
    if not isinstance(key, str) or key.lower() not in allowed:
        raise ValueError("المفتاح غير موجود في قائمة المفاتيح المسموحة.")
    _backend().press(key.lower())
    return {"pressed": key.lower()}


def hotkey(keys: list[str]) -> dict[str, Any]:
    allowed = {"ctrl", "alt", "shift", "win", "command", "c", "v", "x", "a", "s",
               "f", "z", "y", "t", "w", "r", "l", "p", "tab", "enter", "esc"}
    if not isinstance(keys, list) or not 2 <= len(keys) <= 3:
        raise ValueError("الاختصار يجب أن يتكون من مفتاحين أو ثلاثة.")
    normalized = [str(key).lower() for key in keys]
    if any(key not in allowed for key in normalized):
        raise ValueError("الاختصار يحتوي مفتاحاً غير مسموح.")
    _backend().hotkey(*normalized)
    return {"pressed": normalized}


def scroll(amount: int, *, x: int | None = None, y: int | None = None) -> dict[str, Any]:
    if isinstance(amount, bool) or not isinstance(amount, int) or not -20 <= amount <= 20 or amount == 0:
        raise ValueError("قيمة التمرير يجب أن تكون بين -20 و20.")
    gui = _backend()
    if (x is None) != (y is None):
        raise ValueError("يجب تحديد x وy معاً.")
    if x is not None:
        width, height = gui.size()
        gui.moveTo(_coordinate(x, int(width), "x"), _coordinate(y, int(height), "y"))
    gui.scroll(amount)
    return {"scrolled": amount}
