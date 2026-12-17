"""Append-only audit trail for tool execution attempts."""
from __future__ import annotations
import json
from ..db import connect

def record_tool_event(*, tool_id: str, action: str, outcome: str,
                      actor: str = "local_assistant", details: dict | None = None) -> None:
    safe_details={"tool_id":tool_id, "action":action}
    if details:
        safe_details.update(details)
    # Never persist raw payloads, prompts, file contents, or credentials.
    with connect() as db:
        db.execute(
            "INSERT INTO audit_events(event_type,actor,target,outcome,details_json) VALUES(?,?,?,?,?)",
            ("tool_execution", actor, f"{tool_id}.{action}", outcome,
             json.dumps(safe_details, ensure_ascii=False, separators=(",", ":"))),
        )
