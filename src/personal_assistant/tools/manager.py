from __future__ import annotations
import json, urllib.request
from ..model import chat
from ..phone import inspect_transport
from ..db import connect
from ..memory import list_memory, recall
from .. import learning
from .policy import validate_invocation
from .audit import record_tool_event
from . import linux_system, filesystem, document_engine, computer_control, system_operations


def _dispatch(tool_id: str, action: str, payload: dict) -> dict:
    if tool_id == "assistant_memory" and action in {"list", "search"}:
        limit = max(1, min(int(payload.get("limit", 20)), 50))
        with connect() as db:
            if action == "list":
                items = list_memory(db, kind=payload.get("kind"), limit=limit)
            else:
                query = payload.get("query", "")
                if not isinstance(query, str) or not query.strip() or len(query) > 500:
                    raise ValueError("عبارة البحث في الذاكرة غير صالحة.")
                items = recall(db, query, limit=limit)
        return {"tool": "assistant_memory", "action": action, "count": len(items), "items": items}
    if tool_id == "assistant_learning":
        with connect() as db:
            if action == "list":
                return {"tool": tool_id, "action": action, "result": learning.list_learning(db, limit=payload.get("limit", 50))}
            if action == "recall":
                query = payload.get("query", "")
                if not isinstance(query, str) or not query.strip() or len(query) > 500:
                    raise ValueError("عبارة البحث في الدروس غير صالحة.")
                items = learning.recall_lessons(db, query, limit=payload.get("limit", 4))
                return {"tool": tool_id, "action": action, "count": len(items), "items": items}
            if action == "record_experience":
                result = learning.record_experience(
                    db, category=payload["category"], context=payload["context"],
                    action=payload["action"], outcome=payload["outcome"],
                    success=payload.get("success"), feedback=payload.get("feedback", ""),
                    consent=payload["consent"])
                return {"tool": tool_id, "action": action, "result": result}
            if action == "create_lesson":
                result = learning.create_lesson(
                    db, experience_id=payload["experience_id"], trigger_text=payload["trigger_text"],
                    lesson_text=payload["lesson_text"], confidence=payload.get("confidence", 0.5))
                return {"tool": tool_id, "action": action, "result": result}
            if action == "review_lesson":
                result = learning.review_lesson(
                    db, lesson_id=payload["lesson_id"], approved=payload["approved"], consent=payload["consent"])
                return {"tool": tool_id, "action": action, "result": result}
        raise PermissionError("عملية التعلّم غير معلنة.")
    if tool_id == "qwen_local_chat" and action == "chat_completion":
        prompt = payload.get("message")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 8000:
            raise ValueError("رسالة الأداة غير صالحة")
        return {"result": chat([{"role": "user", "content": prompt}])}
    if tool_id == "trusted_note8" and action in {"device_info", "list_downloads"}:
        status = inspect_transport()
        if status["service_state"] != "available" or action not in status["capabilities"]:
            raise PermissionError("خدمة الهاتف أو capability المطلوبة غير متاحة.")
        import os
        token = os.getenv("PHONE_TOKEN", "")
        endpoint = "http://127.0.0.1:18766/" + ("device-info" if action == "device_info" else "downloads")
        req = urllib.request.Request(endpoint, headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))
    if tool_id == "linux_system":
        return {"tool": tool_id, "action": action, "result": linux_system.execute(action, payload)}
    if tool_id == "computer_control":
        functions = {
            "status": computer_control.status, "screen_info": computer_control.screen_info,
            "screenshot": computer_control.screenshot, "move_pointer": computer_control.move_pointer,
            "click": computer_control.click, "type_text": computer_control.type_text,
            "press_key": computer_control.press_key, "hotkey": computer_control.hotkey,
            "scroll": computer_control.scroll,
        }
        fn = functions.get(action)
        if fn is None:
            raise PermissionError("عملية التحكم غير مسموح بها.")
        args = dict(payload)
        if action == "hotkey" and isinstance(args.get("keys"), str):
            args["keys"] = json.loads(args["keys"])
        return {"tool": tool_id, "action": action, "result": fn(**args)}
    if tool_id == "filesystem":
        fn = {
            "list_directory": filesystem.list_directory, "file_info": filesystem.file_info,
            "search_files": filesystem.search_files, "read_text": filesystem.read_text,
            "create_text": filesystem.create_text, "create_directory": filesystem.create_directory,
            "copy_file": filesystem.copy_file, "move_rename": filesystem.move_rename,
        }.get(action)
        if fn is None:
            raise PermissionError("عملية الملفات غير مسموح بها.")
        return {"tool": tool_id, "action": action, "result": fn(**payload)}
    if tool_id == "system_operations":
        functions = {
            "run_command": system_operations.run_command,
            "process_list": system_operations.process_list,
            "process_terminate": system_operations.process_terminate,
            "service_status": system_operations.service_status,
            "service_control": system_operations.service_control,
            "development_environment": system_operations.development_environment,
            "run_project": system_operations.run_project,
        }
        fn = functions.get(action)
        if fn is None:
            raise PermissionError("عملية النظام غير معلنة.")
        return {"tool": tool_id, "action": action, "result": fn(**payload)}
    if tool_id == "document_engine":
        if action == "read_document":
            result = document_engine.read_document(payload["path"])
        elif action == "create_document":
            content = payload["content"]
            suffix = payload["path"].lower().rsplit(".", 1)[-1]
            if suffix in {"xlsx", "xlsm", "pptx"}:
                content = json.loads(content)
            result = document_engine.create_document(payload["path"], content)
        elif action == "copy_edit_document":
            result = document_engine.copy_edit_document(
                payload["source_path"], payload["output_path"], json.loads(payload["replacements_json"])
            )
        elif action == "edit_pdf_pages":
            result = document_engine.edit_pdf_pages(
                payload["source_path"], payload["output_path"], json.loads(payload["remove_pages_json"])
            )
        else:
            raise PermissionError("عملية المستندات غير مسموح بها.")
        return {"tool": tool_id, "action": action, "result": result}
    raise PermissionError("الأداة أو العملية غير موجودة في allowlist.")


def _assert_enabled(tool_id: str) -> None:
    with connect() as db:
        row = db.execute("SELECT enabled FROM tool_registry WHERE id=?", (tool_id,)).fetchone()
    if row is not None and not bool(row["enabled"]):
        raise PermissionError("الأداة معطّلة من سجل الأدوات.")


def execute(tool_id: str, action: str, payload: dict) -> dict:
    """Validate, authorize, execute and audit one allowlisted tool call."""
    outcome = "denied"
    try:
        validate_invocation(tool_id, action, payload)
        _assert_enabled(tool_id)
        result = _dispatch(tool_id, action, payload)
        outcome = "success"
        return result
    except PermissionError:
        outcome = "denied"
        raise
    except Exception:
        outcome = "error"
        raise
    finally:
        record_tool_event(tool_id=str(tool_id)[:191], action=str(action)[:100],
                          outcome=outcome, details={"payload_keys": sorted(payload) if isinstance(payload, dict) else []})
