from __future__ import annotations
from datetime import datetime, timezone
import json
from ..model import health as model_health
from ..db import connect, backend_name
from ..phone import inspect_transport
from .catalog import TOOL_CATALOG, public_catalog
from . import filesystem, document_engine, computer_control, system_operations
from .. import learning


def check_all() -> list[dict]:
    qwen = model_health()
    phone = inspect_transport()
    phone_state = "available" if phone["service_state"] == "available" else (
        "transport_connected_service_unknown" if phone["transport_state"] == "connected" else phone["transport_state"])
    backend = backend_name()
    desktop = computer_control.status()
    roots = [str(root) for root in filesystem.allowed_roots()]
    try:
        import pypdf, docx, openpyxl, pptx, reportlab  # noqa: F401
        documents_state = "available"
    except ImportError:
        documents_state = "optional_dependencies_missing"
    runtime = {
        "assistant_memory": ("available", "local_database", {}),
        "assistant_learning": ("available", "local_database_review_gated", {"lesson_policy": "proposed_lessons_require_explicit_approval"}),
        "qwen_local_chat": (qwen["state"], "not_required_local", qwen),
        "assistant_database": ("available", "local_socket" if backend == "mariadb" else "local_file_permissions", {}),
        "trusted_note8": (phone_state, "paired_device_token" if phone["service_state"] == "available" else "not_verified", phone),
        "linux_system": ("available", "local_process", {}),
        "computer_control": ("available" if desktop["available"] else "unavailable", "local_gui_session", desktop),
        "filesystem": ("available" if roots else "no_allowed_roots", "local_filesystem", {"allowed_roots": roots}),
        "document_engine": (documents_state, "optional_local_libraries", {}),
        "system_operations": ("available", "native_os_commands", {"platform": __import__("platform").system().lower()}),
    }
    descriptions = {item["id"]: item for item in public_catalog()}
    descriptions["assistant_database"] = {
        "id": "assistant_database", "name": "قاعدة بيانات المساعد", "kind": backend,
        "description": "اتصال قاعدة البيانات المحلية للمساعد.",
        "permission_model": "read_only_by_default", "actions": [],
    }
    stamp = datetime.now(timezone.utc).isoformat()
    results = []
    with connect() as db:
        for tool_id, (availability, auth, details) in runtime.items():
            item = descriptions[tool_id]
            existing = db.execute("SELECT enabled FROM tool_registry WHERE id=?", (tool_id,)).fetchone()
            enabled = int(existing["enabled"]) if existing else 1
            capabilities = ["connection_status"] if tool_id == "assistant_database" else [action["id"] for action in item["actions"]]
            item.update({"availability_state": availability, "authentication_state": auth,
                         "details": details, "enabled": bool(enabled), "capabilities": capabilities})
            db.execute("""INSERT INTO tool_registry(id,name,kind,enabled,availability_state,authentication_state,
              capabilities_json,last_checked_at,details_json) VALUES(?,?,?,?,?,?,?,?,?)
              ON CONFLICT(id) DO UPDATE SET name=excluded.name,kind=excluded.kind,
              availability_state=excluded.availability_state,authentication_state=excluded.authentication_state,
              capabilities_json=excluded.capabilities_json,last_checked_at=excluded.last_checked_at,
              details_json=excluded.details_json""",
              (tool_id, item["name"], item["kind"], enabled, availability, auth,
               json.dumps(item["capabilities"]), stamp, json.dumps(details, ensure_ascii=False)))
            results.append(item)
    return results
