"""Fail-closed policy checks for tool invocation."""
from __future__ import annotations
import json
from .catalog import TOOL_CATALOG
from ..security import has_permission

MAX_PAYLOAD_BYTES = 16_384
MAX_STRING_LENGTH = 8_000
READ_ONLY = {"read"}
MUTATING = {"write", "destructive", "external", "admin"}

def validate_invocation(tool_id: str, action: str, payload: dict) -> dict:
    if not isinstance(tool_id, str) or not isinstance(action, str):
        raise ValueError("معرّف الأداة أو العملية غير صالح.")
    tool = TOOL_CATALOG.get(tool_id)
    if not tool:
        raise PermissionError("الأداة غير موجودة في قائمة الأدوات المسموح بها.")
    spec = tool["actions"].get(action)
    if not spec:
        raise PermissionError("العملية غير موجودة في قائمة السماح لهذه الأداة.")
    if not isinstance(payload, dict):
        raise ValueError("مدخلات الأداة يجب أن تكون كائناً.")
    try:
        encoded=json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("مدخلات الأداة لا يمكن ترميزها بأمان.") from exc
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise ValueError("مدخلات الأداة أكبر من الحد المسموح.")
    allowed=spec["payload"]
    unknown=set(payload)-set(allowed)
    if unknown:
        raise ValueError("مدخلات غير معروفة: " + ", ".join(sorted(unknown)))
    for key, kind in allowed.items():
        required=not kind.endswith("?")
        base=kind.rstrip("?")
        if key not in payload:
            if required:
                raise ValueError(f"الحقل {key} مطلوب.")
            continue
        value=payload[key]
        if base=="string":
            if not isinstance(value,str) or len(value)>MAX_STRING_LENGTH:
                raise ValueError(f"الحقل {key} يجب أن يكون نصاً صالحاً.")
        elif base=="integer":
            if isinstance(value,bool) or not isinstance(value,int):
                raise ValueError(f"الحقل {key} يجب أن يكون رقماً صحيحاً.")
        elif base=="boolean":
            if not isinstance(value,bool):
                raise ValueError(f"الحقل {key} يجب أن يكون true أو false.")
        elif base=="number":
            if isinstance(value,bool) or not isinstance(value,(int,float)):
                raise ValueError(f"الحقل {key} يجب أن يكون رقماً.")
    permission=spec["permission"]
    if permission in READ_ONLY:
        return spec
    if permission not in MUTATING or not has_permission(permission, f"{tool_id}.{action}"):
        raise PermissionError("هذه العملية تحتاج منحة صلاحية صريحة ومحددة النطاق.")
    raise PermissionError("منحة الصلاحية وحدها لا تكفي: يلزم تفعيل مسار الموافقة والتنفيذ لهذه العملية.")

