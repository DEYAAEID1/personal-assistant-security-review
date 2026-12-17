"""Declarative allowlist for tools exposed to the local assistant."""
from __future__ import annotations

TOOL_CATALOG = {
    "assistant_memory": {
        "name": "ذاكرة المساعد", "kind": "internal_python",
        "description": "قراءة الذاكرة الشخصية والبحث فيها.",
        "actions": {
            "list": {"permission": "read", "payload": {"limit": "integer?", "kind": "string?"}},
            "search": {"permission": "read", "payload": {"query": "string", "limit": "integer?"}},
        },
    },
    "assistant_learning": {
        "name": "التعلّم من التجارب", "kind": "internal_python",
        "description": "تسجيل التجارب واستخلاص دروس مقترحة ومراجعتها، ولا تُستخدم الدروس إلا بعد اعتمادها.",
        "actions": {
            "list": {"permission": "read", "payload": {"limit": "integer?"}},
            "recall": {"permission": "read", "payload": {"query": "string", "limit": "integer?"}},
            "record_experience": {"permission": "write", "payload": {
                "category": "string", "context": "string", "action": "string",
                "outcome": "string", "success": "boolean?", "feedback": "string?", "consent": "boolean"
            }},
            "create_lesson": {"permission": "write", "payload": {
                "experience_id": "integer", "trigger_text": "string", "lesson_text": "string", "confidence": "number?"
            }},
            "review_lesson": {"permission": "write", "payload": {
                "lesson_id": "integer", "approved": "boolean", "consent": "boolean"
            }},
        },
    },
    "qwen_local_chat": {
        "name": "Qwen المحلي", "kind": "http_api",
        "description": "إرسال رسالة إلى النموذج المحلي.",
        "actions": {"chat_completion": {"permission": "read", "payload": {"message": "string"}}},
    },
    "trusted_note8": {
        "name": "موارد Note8", "kind": "android_device",
        "description": "قراءة معلومات الجهاز والتنزيلات من الهاتف المقترن.",
        "actions": {
            "device_info": {"permission": "read", "payload": {}},
            "list_downloads": {"permission": "read", "payload": {}},
        },
    },
    "linux_system": {
        "name": "إدارة Linux", "kind": "local_system",
        "description": "قراءة معلومات النظام والأقراص والعمليات والخدمات المسموح بها.",
        "actions": {
            "overview": {"permission": "read", "payload": {}},
            "disk_usage": {"permission": "read", "payload": {}},
            "process_summary": {"permission": "read", "payload": {"limit": "integer?"}},
            "service_status": {"permission": "read", "payload": {"service": "string"}},
        },
    },
    "computer_control": {
        "name": "التحكم بسطح المكتب", "kind": "local_python",
        "description": "قراءة الشاشة والتحكم بالماوس ولوحة المفاتيح.",
        "actions": {
            "status": {"permission": "read", "payload": {}},
            "screen_info": {"permission": "read", "payload": {}},
            "screenshot": {"permission": "read", "payload": {}},
            "move_pointer": {"permission": "write", "payload": {"x": "integer", "y": "integer"}},
            "click": {"permission": "write", "payload": {"x": "integer", "y": "integer", "button": "string?", "clicks": "integer?"}},
            "type_text": {"permission": "write", "payload": {"text": "string"}},
            "press_key": {"permission": "write", "payload": {"key": "string"}},
            "hotkey": {"permission": "write", "payload": {"keys": "string"}},
            "scroll": {"permission": "write", "payload": {"amount": "integer", "x": "integer?", "y": "integer?"}},
        },
    },
    "filesystem": {
        "name": "الملفات والمجلدات", "kind": "local_python",
        "description": "استعراض الملفات والبحث وقراءة النصوص وإنشاء ملفات جديدة.",
        "actions": {
            "list_directory": {"permission": "read", "payload": {"path": "string", "limit": "integer?"}},
            "file_info": {"permission": "read", "payload": {"path": "string"}},
            "search_files": {"permission": "read", "payload": {"path": "string", "query": "string", "limit": "integer?"}},
            "read_text": {"permission": "read", "payload": {"path": "string"}},
            "create_text": {"permission": "write", "payload": {"path": "string", "content": "string"}},
            "create_directory": {"permission": "write", "payload": {"path": "string"}},
            "copy_file": {"permission": "write", "payload": {"source_path": "string", "output_path": "string"}},
            "move_rename": {"permission": "write", "payload": {"source_path": "string", "output_path": "string"}},
        },
    },
    "system_operations": {
        "name": "أوامر النظام والبيئة البرمجية", "kind": "cross_platform_system",
        "description": "تنفيذ أوامر shell، عرض العمليات والخدمات، فحص أدوات التطوير وتشغيل المشاريع عبر Windows وLinux وmacOS.",
        "actions": {
            "run_command": {"permission": "admin", "payload": {"command": "string", "shell": "string?", "timeout_seconds": "integer?", "cwd": "string?"}},
            "process_list": {"permission": "read", "payload": {"limit": "integer?"}},
            "process_terminate": {"permission": "admin", "payload": {"pid": "integer"}},
            "service_status": {"permission": "read", "payload": {"name": "string"}},
            "service_control": {"permission": "admin", "payload": {"name": "string", "operation": "string"}},
            "development_environment": {"permission": "read", "payload": {}},
            "run_project": {"permission": "admin", "payload": {"command": "string", "cwd": "string", "shell": "string?", "timeout_seconds": "integer?"}},
        },
    },
    "document_engine": {
        "name": "المستندات", "kind": "local_python",
        "description": "قراءة PDF وWord وExcel وPowerPoint وإنشاء مستندات ونسخ معدلة.",
        "actions": {
            "read_document": {"permission": "read", "payload": {"path": "string"}},
            "create_document": {"permission": "write", "payload": {"path": "string", "content": "string"}},
            "copy_edit_document": {"permission": "write", "payload": {"source_path": "string", "output_path": "string", "replacements_json": "string"}},
            "edit_pdf_pages": {"permission": "write", "payload": {"source_path": "string", "output_path": "string", "remove_pages_json": "string"}},
        },
    },
}


def public_catalog() -> list[dict]:
    """Return a JSON-safe catalog without exposing implementation details."""
    result = []
    for tool_id, spec in TOOL_CATALOG.items():
        result.append({
            "id": tool_id,
            "name": spec["name"],
            "kind": spec["kind"],
            "description": spec["description"],
            "permission_model": "read_only_by_default",
            "actions": [
                {"id": action, "permission": meta["permission"], "payload": meta["payload"]}
                for action, meta in spec["actions"].items()
            ],
        })
    return result
