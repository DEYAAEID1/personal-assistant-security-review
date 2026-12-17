from __future__ import annotations
import secrets, uuid
from datetime import datetime, timezone
from .db import connect
from .model import chat

def create_session(title: str, max_rounds: int = 3) -> str:
    if not 1<=max_rounds<=5: raise ValueError("عدد الجولات يجب أن يكون بين 1 و5")
    sid=secrets.token_urlsafe(18); now=datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("INSERT INTO bridge_sessions(id,title,max_rounds,created_at,updated_at) VALUES(?,?,?,?,?)",
          (sid,title[:160],max_rounds,now,now)); db.commit()
    return sid

def send_to_qwen(session_id: str, content: str, idempotency_key: str) -> dict:
    if not content.strip() or len(content)>8000: raise ValueError("محتوى الرسالة غير صالح")
    with connect() as db:
        existing=db.execute("SELECT * FROM bridge_messages WHERE idempotency_key=?",(idempotency_key,)).fetchone()
        if existing: return {"status":"duplicate","message_id":existing["id"]}
        session=db.execute("SELECT * FROM bridge_sessions WHERE id=?",(session_id,)).fetchone()
        if not session or session["status"]!="active": raise KeyError("الجلسة غير موجودة أو غير نشطة")
        if session["rounds_used"]>=session["max_rounds"]: raise ValueError("تم بلوغ الحد الأقصى للجولات")
        round_no=session["rounds_used"]+1; corr=str(uuid.uuid4()); stamp=datetime.now(timezone.utc).isoformat()
        mid=str(uuid.uuid4())
        db.execute("""INSERT INTO bridge_messages(id,session_id,sender,recipient,content,round_number,correlation_id,
          idempotency_key,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
          (mid,session_id,"chatgpt","qwen",content,round_no,corr,idempotency_key,"received",stamp)); db.commit()
    answer=chat([{"role":"system","content":"أنت Qwen المحلي. أجب بوضوح، ولا تدّع أنك ChatGPT."},
                 {"role":"user","content":content}])
    reply_id=str(uuid.uuid4())
    with connect() as db:
        db.execute("""INSERT INTO bridge_messages(id,session_id,sender,recipient,content,round_number,correlation_id,
          idempotency_key,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
          (reply_id,session_id,"qwen","chatgpt",answer,round_no,corr,"reply:"+idempotency_key,"succeeded",datetime.now(timezone.utc).isoformat()))
        db.execute("UPDATE bridge_sessions SET rounds_used=?,updated_at=? WHERE id=?",
          (round_no,datetime.now(timezone.utc).isoformat(),session_id)); db.commit()
    return {"status":"succeeded","session_id":session_id,"round":round_no,"correlation_id":corr,"reply":answer}

def transcript(session_id: str) -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT sender,recipient,content,round_number,status,created_at FROM bridge_messages WHERE session_id=? ORDER BY created_at",(session_id,))]
