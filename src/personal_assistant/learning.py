"""A review-gated learning layer: experiences are recorded, lessons stay proposed until approved."""
from __future__ import annotations
import re
import unicodedata
from datetime import datetime, timezone

STATUSES = {"proposed", "approved", "rejected", "archived"}

def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def initialize(conn, backend: str = "sqlite") -> None:
    if backend == "mariadb":
        conn.execute("""CREATE TABLE IF NOT EXISTS learning_experiences (
          id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
          category VARCHAR(80) NOT NULL, context TEXT NOT NULL, action_text TEXT NOT NULL,
          outcome TEXT NOT NULL, success TINYINT NULL, feedback TEXT NOT NULL,
          source VARCHAR(40) NOT NULL DEFAULT 'user_feedback', created_at VARCHAR(40) NOT NULL,
          draft_status VARCHAR(20) NOT NULL DEFAULT 'not_started',
          INDEX idx_learning_experiences_created(created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
        conn.execute("""CREATE TABLE IF NOT EXISTS learning_lessons (
          id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
          experience_id BIGINT NOT NULL, trigger_text TEXT NOT NULL, lesson_text TEXT NOT NULL,
          confidence DOUBLE NOT NULL DEFAULT 0.5, status VARCHAR(20) NOT NULL DEFAULT 'proposed',
          created_at VARCHAR(40) NOT NULL, reviewed_at VARCHAR(40) NULL,
          INDEX idx_learning_lessons_status(status),
          CONSTRAINT fk_learning_lesson_experience FOREIGN KEY(experience_id)
            REFERENCES learning_experiences(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        conn.execute("""CREATE TABLE IF NOT EXISTS learning_experiences (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          category TEXT NOT NULL, context TEXT NOT NULL, action_text TEXT NOT NULL,
          outcome TEXT NOT NULL, success INTEGER, feedback TEXT NOT NULL,
          source TEXT NOT NULL DEFAULT 'user_feedback', created_at TEXT NOT NULL,
          draft_status TEXT NOT NULL DEFAULT 'not_started'
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_learning_experiences_created ON learning_experiences(created_at)")
        conn.execute("""CREATE TABLE IF NOT EXISTS learning_lessons (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          experience_id INTEGER NOT NULL REFERENCES learning_experiences(id) ON DELETE CASCADE,
          trigger_text TEXT NOT NULL, lesson_text TEXT NOT NULL,
          confidence REAL NOT NULL DEFAULT 0.5,
          status TEXT NOT NULL DEFAULT 'proposed' CHECK(status IN ('proposed','approved','rejected','archived')),
          created_at TEXT NOT NULL, reviewed_at TEXT
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_learning_lessons_status ON learning_lessons(status)")
    if backend == "mariadb":
        cols={r["COLUMN_NAME"] for r in conn.execute(
          "SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='learning_experiences'").fetchall()}
        if "draft_status" not in cols:
            conn.execute("ALTER TABLE learning_experiences ADD COLUMN draft_status VARCHAR(20) NOT NULL DEFAULT 'not_started'")
    else:
        cols={r["name"] for r in conn.execute("PRAGMA table_info(learning_experiences)").fetchall()}
        if "draft_status" not in cols:
            conn.execute("ALTER TABLE learning_experiences ADD COLUMN draft_status TEXT NOT NULL DEFAULT 'not_started'")
    conn.commit()

def recover_interrupted_drafts(conn):
    """Mark background drafts interrupted by a service restart without losing lessons."""
    conn.execute("""UPDATE learning_experiences SET draft_status='ready'
      WHERE draft_status='generating' AND id IN
      (SELECT experience_id FROM learning_lessons WHERE status='proposed')""")
    conn.execute("""UPDATE learning_experiences SET draft_status='failed'
      WHERE draft_status='generating'""")
    conn.commit()

def record_experience(conn, *, category: str, context: str, action: str,
                      outcome: str, success=None, feedback: str = "", consent=False):
    if consent is not True:
        raise PermissionError("يلزم تأكيد صريح لتسجيل التجربة.")
    fields = {"category": (category, 80), "context": (context, 3000),
              "action": (action, 3000), "outcome": (outcome, 2000),
              "feedback": (feedback, 2000)}
    for name, (value, maximum) in fields.items():
        if not isinstance(value, str) or (name != "feedback" and not value.strip()) or len(value) > maximum:
            raise ValueError(f"حقل {name} غير صالح أو يتجاوز الحد.")
    if success is not None and type(success) is not bool:
        raise ValueError("success يجب أن يكون true أو false أو null.")
    cur = conn.execute("""INSERT INTO learning_experiences
      (category,context,action_text,outcome,success,feedback,source,created_at)
      VALUES(?,?,?,?,?,?,?,?)""",
      (category.strip(),context.strip(),action.strip(),outcome.strip(),
       None if success is None else int(success),feedback.strip(),"user_feedback",_now()))
    conn.commit()
    return get_experience(conn, cur.lastrowid)

def set_draft_status(conn, experience_id: int, status: str):
    if status not in {"not_started", "generating", "ready", "failed"}:
        raise ValueError("حالة توليد الدرس غير صالحة.")
    cur=conn.execute("UPDATE learning_experiences SET draft_status=? WHERE id=?",(status,experience_id))
    if cur.rowcount != 1:
        raise KeyError("التجربة غير موجودة.")
    conn.commit()

def get_experience(conn, experience_id: int):
    row = conn.execute("SELECT * FROM learning_experiences WHERE id=?", (experience_id,)).fetchone()
    return dict(row) if row else None

def create_lesson(conn, *, experience_id: int, trigger_text: str,
                  lesson_text: str, confidence: float = 0.5):
    exp = get_experience(conn, experience_id)
    if exp is None:
        raise KeyError("التجربة غير موجودة.")
    if not isinstance(trigger_text,str) or not trigger_text.strip() or len(trigger_text)>1500:
        raise ValueError("وصف الحالة التي ينطبق عليها الدرس غير صالح.")
    if not isinstance(lesson_text,str) or not lesson_text.strip() or len(lesson_text)>2000:
        raise ValueError("نص الدرس غير صالح.")
    confidence=float(confidence)
    if not 0 <= confidence <= 1:
        raise ValueError("الثقة يجب أن تكون بين 0 و1.")
    cur=conn.execute("""INSERT INTO learning_lessons
      (experience_id,trigger_text,lesson_text,confidence,status,created_at)
      VALUES(?,?,?,?, 'proposed', ?)""",
      (experience_id,trigger_text.strip(),lesson_text.strip(),confidence,_now()))
    conn.commit()
    return dict(conn.execute("SELECT * FROM learning_lessons WHERE id=?",(cur.lastrowid,)).fetchone())

def review_lesson(conn, lesson_id: int, *, approved: bool, consent=False):
    if consent is not True:
        raise PermissionError("يلزم تأكيد صريح لمراجعة الدرس.")
    if not isinstance(approved,bool):
        raise ValueError("قرار المراجعة غير صالح.")
    status="approved" if approved else "rejected"
    cur=conn.execute("""UPDATE learning_lessons SET status=?,reviewed_at=?
      WHERE id=? AND status='proposed'""",(status,_now(),lesson_id))
    if cur.rowcount != 1:
        raise KeyError("الدرس غير موجود أو تمت مراجعته سابقاً.")
    conn.commit()
    return dict(conn.execute("SELECT * FROM learning_lessons WHERE id=?",(lesson_id,)).fetchone())

def list_learning(conn, *, limit=50):
    limit=max(1,min(int(limit),100))
    experiences=[dict(x) for x in conn.execute(
      "SELECT * FROM learning_experiences ORDER BY id DESC LIMIT ?",(limit,)).fetchall()]
    lessons=[dict(x) for x in conn.execute(
      "SELECT * FROM learning_lessons ORDER BY id DESC LIMIT ?",(limit,)).fetchall()]
    stats={
      "experiences":conn.execute("SELECT COUNT(*) FROM learning_experiences").fetchone()[0],
      "lessons_proposed":conn.execute("SELECT COUNT(*) FROM learning_lessons WHERE status='proposed'").fetchone()[0],
      "lessons_approved":conn.execute("SELECT COUNT(*) FROM learning_lessons WHERE status='approved'").fetchone()[0],
      "lessons_rejected":conn.execute("SELECT COUNT(*) FROM learning_lessons WHERE status='rejected'").fetchone()[0],
    }
    return {"experiences":experiences,"lessons":lessons,"stats":stats}

def _tokens(value: str):
    value=unicodedata.normalize("NFKC",value or "").casefold()
    value="".join(ch for ch in value if not unicodedata.combining(ch))
    value=value.translate(str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ى":"ي","ـ":""}))
    return set(re.findall(r"[a-z0-9_]+|[ء-ي]{2,}",value))

def recall_lessons(conn, query: str, *, limit=4):
    tokens=_tokens(query)
    if not tokens:
        return []
    rows=conn.execute("SELECT * FROM learning_lessons WHERE status='approved' ORDER BY confidence DESC, id DESC LIMIT 200").fetchall()
    ranked=[]
    for row in rows:
        item=dict(row)
        hay=_tokens(item["trigger_text"]+" "+item["lesson_text"])
        score=len(tokens & hay)/len(tokens)
        if score>0:
            ranked.append((score,item))
    ranked.sort(key=lambda x:(x[0],x[1]["confidence"],x[1]["id"]),reverse=True)
    return [item for score,item in ranked[:max(1,min(int(limit),20))] if score>=0.2]

def format_lessons(items, *, max_chars=900):
    if not items:
        return ""
    lines=["دروس سابقة راجعها المستخدم واعتمدها؛ استخدمها عند انطباقها فقط:"]
    used=len(lines[0])
    for item in items:
        line=f"- عند {item['trigger_text']}: {item['lesson_text']}"
        if used+len(line)+1>max_chars:
            break
        lines.append(line); used+=len(line)+1
    return "\n".join(lines)
