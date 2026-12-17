from __future__ import annotations
import json, secrets
from datetime import datetime, timedelta, timezone
from .db import connect

HIGH_RISK = {
    "delete_file", "write_file", "edit_file", "install_software", "install_package",
    "uninstall_package", "execute_command", "run_command", "service_control",
    "system_config", "network_change", "send_message", "publish", "purchase",
    "account_change", "permission_change", "share_external",
}
def utcnow():
    return datetime.now(timezone.utc)
def requires_approval(action: str) -> bool:
    return action in HIGH_RISK
def request_approval(action: str, target: str, details: dict, idempotency_key: str, ttl_minutes: int = 10):
    if action not in HIGH_RISK: raise ValueError("هذه العملية لا تستخدم مسار موافقة عالية المخاطر.")
    if not isinstance(idempotency_key,str) or not idempotency_key.strip(): raise ValueError("idempotency_key مطلوب.")
    if not isinstance(details,dict): raise ValueError("تفاصيل الموافقة يجب أن تكون كائناً.")
    approval_id=secrets.token_urlsafe(18); now=utcnow()
    with connect() as db:
        existing=db.execute("SELECT id FROM approval_requests WHERE idempotency_key=?",(idempotency_key,)).fetchone()
        if existing: return existing["id"]
        db.execute("""INSERT INTO approval_requests(id,action,target,details_json,status,created_at,expires_at,idempotency_key)
          VALUES(?,?,?,?,?,?,?,?)""",(approval_id,action,target,json.dumps(details,ensure_ascii=False), "pending",
          now.isoformat(),(now+timedelta(minutes=ttl_minutes)).isoformat(),idempotency_key))
    return approval_id
def decide_approval(approval_id: str, approved: bool):
    with connect() as db:
        row=db.execute("SELECT * FROM approval_requests WHERE id=?",(approval_id,)).fetchone()
        if not row: raise KeyError("طلب الموافقة غير موجود")
        if row["status"]!="pending" or datetime.fromisoformat(row["expires_at"])<utcnow():
            raise ValueError("طلب الموافقة منتهي أو محسوم")
        status="approved" if approved else "rejected"
        db.execute("UPDATE approval_requests SET status=?,decided_at=? WHERE id=?",(status,utcnow().isoformat(),approval_id))
        db.execute("INSERT INTO audit_events(event_type,actor,target,outcome,details_json) VALUES(?,?,?,?,?)",
          ("approval_decision","user",row["target"],status,json.dumps({"action":row["action"]})))
    return status


def has_permission(capability: str, target: str) -> bool:
    """Check an exact, unrevoked capability grant; wildcard grants are not supported."""
    now=utcnow().isoformat()
    with connect() as db:
        row=db.execute(
            """SELECT id FROM permission_grants
               WHERE capability=? AND target=? AND revoked_at IS NULL
                 AND (expires_at IS NULL OR expires_at>?)
               ORDER BY id DESC LIMIT 1""",
            (capability,target,now),
        ).fetchone()
    return row is not None


def grant_permission(capability: str, target: str, *, user_confirmed: bool,
                     ttl_minutes: int | None = 60) -> int:
    """Create a narrowly scoped permission only after an explicit user confirmation."""
    if user_confirmed is not True:
        raise PermissionError("منح الصلاحية يتطلب تأكيداً صريحاً من المستخدم.")
    if not isinstance(capability,str) or not capability.strip() or len(capability)>100:
        raise ValueError("نوع الصلاحية غير صالح.")
    if not isinstance(target,str) or not target.strip() or len(target)>500:
        raise ValueError("نطاق الصلاحية غير صالح.")
    if ttl_minutes is not None and (isinstance(ttl_minutes,bool) or not isinstance(ttl_minutes,int) or not 1<=ttl_minutes<=10080):
        raise ValueError("مدة الصلاحية يجب أن تكون بين دقيقة و7 أيام.")
    now=utcnow()
    expires=(now+timedelta(minutes=ttl_minutes)).isoformat() if ttl_minutes is not None else None
    with connect() as db:
        cur=db.execute(
            "INSERT INTO permission_grants(capability,target,granted_at,expires_at,grant_source) VALUES(?,?,?,?,?)",
            (capability.strip(),target.strip(),now.isoformat(),expires,"explicit_user_confirmation"),
        )
        grant_id=cur.lastrowid
        db.execute(
            "INSERT INTO audit_events(event_type,actor,target,outcome,details_json) VALUES(?,?,?,?,?)",
            ("permission_grant","user",target.strip(),"granted",
             json.dumps({"capability":capability.strip(),"expires_at":expires},ensure_ascii=False)),
        )
    return int(grant_id)


def revoke_permission(grant_id: int, *, user_confirmed: bool) -> bool:
    if user_confirmed is not True:
        raise PermissionError("إلغاء الصلاحية يتطلب تأكيداً صريحاً من المستخدم.")
    with connect() as db:
        row=db.execute("SELECT capability,target,revoked_at FROM permission_grants WHERE id=?",(grant_id,)).fetchone()
        if not row:
            raise KeyError("منحة الصلاحية غير موجودة.")
        if row["revoked_at"] is not None:
            return False
        db.execute("UPDATE permission_grants SET revoked_at=? WHERE id=?",(utcnow().isoformat(),grant_id))
        db.execute(
            "INSERT INTO audit_events(event_type,actor,target,outcome,details_json) VALUES(?,?,?,?,?)",
            ("permission_revoke","user",row["target"],"revoked",
             json.dumps({"capability":row["capability"],"grant_id":grant_id},ensure_ascii=False)),
        )
    return True
