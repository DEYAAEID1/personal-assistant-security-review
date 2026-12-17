from __future__ import annotations
import json, os, shutil, sqlite3, uuid, re, threading, hmac
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from .config import ROOT, DB_PATH, HOST, PORT, MODEL_URL, SYSTEM_PROMPT_PATH, BRIDGE_TOKEN, INTERNAL_API_TOKEN, MAX_MESSAGE_CHARS
from .db import connect, migrate, ensure_conversation, is_mariadb, backend_name
from .model import chat, stream_chat, health as model_health, ModelUnavailable
from .memory import remember, list_memory, recall, update_memory, set_status, export_memory, import_seed, format_context
from .tools.registry import check_all
from .tools.manager import execute as execute_tool
from .phone import inspect_transport
from .bridge import create_session, send_to_qwen, transcript
from .security import request_approval, decide_approval
from .learning import initialize as initialize_learning, record_experience, create_lesson, list_learning, review_lesson, recall_lessons, format_lessons, get_experience, set_draft_status, recover_interrupted_drafts
from .conversation_titles import build_conversation_title, normalize_generated_title


def initialize():
    if not is_mariadb():
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        if DB_PATH.exists():
            backup_dir=DB_PATH.parent/"backups"; backup_dir.mkdir(exist_ok=True)
            stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            target=backup_dir/f"assistant-before-migration-{stamp}.db"
            source=sqlite3.connect(DB_PATH); backup=sqlite3.connect(target)
            source.backup(backup); backup.close(); source.close(); os.chmod(target,0o600)
    with connect() as db:
        migrate(db)
        initialize_learning(db, backend_name())
        recover_interrupted_drafts(db)
        if is_mariadb():
            cols={r["COLUMN_NAME"] for r in db.execute(
                "SELECT COLUMN_NAME FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='messages'").fetchall()}
        else:
            cols={r["name"] for r in db.execute("PRAGMA table_info(messages)")}
        if {"id","conversation_id","role","content","created_at"}.issubset(cols):
            if db.execute("SELECT COUNT(*) FROM assistant_messages").fetchone()[0]==0:
                old=db.execute("SELECT conversation_id,role,content,created_at FROM messages ORDER BY id").fetchall()
                conv_map={}
                for row in old:
                    cid=row["conversation_id"]
                    if cid not in conv_map:
                        cur=db.execute("INSERT INTO assistant_conversations(title,created_at,updated_at) VALUES(?,?,?)",
                          ("محادثة مستوردة",row["created_at"],row["created_at"]))
                        conv_map[cid]=cur.lastrowid
                    role={"assistant":"qwen","user":"user","system":"system"}.get(row["role"],"tool")
                    db.execute("INSERT INTO assistant_messages(conversation_id,sender,content,created_at) VALUES(?,?,?,?)",
                      (conv_map[cid],role,row["content"],row["created_at"]))
        seed=ROOT/"docs/personal-assistant-spec/04_MEMORY_SEED.json"
        if seed.exists(): import_seed(db,seed)
        ensure_conversation(db)


def system_prompt() -> str:
    try:
        value=SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
        if value: return value
    except OSError: pass
    return "أنت مساعد شخصي محلي مستقل يعمل باستخدام Qwen. تحدث بالعربية بوضوح. لا تدّع توفر أداة قبل فحصها."


def _is_memory_overview_request(prompt: str) -> bool:
    text=prompt.casefold()
    patterns=(
        r"محتويات\s+الذاكر",
        r"كل\s+(?:محتويات\s+)?الذاكر",
        r"اعرض\s+(?:لي\s+)?الذاكر",
        r"اذكر\s+(?:لي\s+)?الذاكر",
        r"ماذا\s+تعرف\s+عني",
        r"ما\s+الذي\s+تتذكره\s+عني",
        r"شو\s+(?:بتعرف|تعرف)\s+عني",
        r"(?:احكيلي|احكي\s+لي|خبرني|قللي|قلي)\s+.*(?:بتتذكر|تتذكر|بتعرف|تعرف)\s+عني",
        r"استرجع\s+.*(?:ذاكرتك|الذاكرة)",
        r"what\s+do\s+you\s+remember",
        r"list\s+(?:all\s+)?memories",
    )
    return any(re.search(pattern,text) for pattern in patterns)


def _is_learning_request(prompt: str) -> bool:
    text=prompt.casefold()
    patterns=(
        r"تعلم\s+من\s+(?:هذا|هذه|هالشي|التجربة)",
        r"تعلم\s+(?:هذه|هذي)\s+(?:القاعدة|المعلومة|التجربة)",
        r"(?:احفظ|سجل)\s+(?:هذا|هذه)\s+(?:كدرس|كقاعدة)",
        r"اعتبر\s+(?:هذا|هذه)\s+(?:درس|قاعدة)",
        r"استفد\s+من\s+(?:هذه|هذي)\s+التجربة",
        r"لا\s+تكرر\s+(?:هذا|نفس)\s+الخطأ",
        r"learn\s+from\s+this|save\s+this\s+as\s+a\s+lesson|don't\s+repeat\s+this\s+mistake",
    )
    return any(re.search(pattern,text) for pattern in patterns)


def _is_capability_request(prompt: str) -> bool:
    text=prompt.casefold()
    patterns=(
        r"مصادر\s+(?:البيانات|المعلومات)",
        r"وظائف\s+python",
        r"استدعاء\s+(?:وظائف|ادوات|أدوات)",
        r"الأدوات\s+(?:المتاحة|الموجودة)",
        r"اسماء\s+(?:الأدوات|الادوات)",
        r"أسماء\s+(?:الأدوات|الادوات)",
        r"(?:تستطيع|يمكنك|تقدر).{0,50}(?:الذاكر|قاعدة\s+البيانات|python|api|الأدوات)",
        r"(?:الذاكر|قاعدة\s+البيانات).{0,50}(?:تستطيع|يمكنك|تقدر|الوصول|استرجاع|قراءة)",
        r"(?:access|retrieve|read).{0,40}(?:memory|database|tools)",
        r"(?:memory|database|tools).{0,40}(?:access|retrieve|read)",
    )
    return any(re.search(pattern,text) for pattern in patterns)


def _format_capability_report(tools, memory_count: int, backend: str) -> str:
    labels={
        "assistant_memory":"ذاكرة المساعد",
        "assistant_database":"قاعدة البيانات",
        "qwen_local_chat":"Qwen المحلي",
        "trusted_note8":"هاتف Note8",
        "linux_system":"إدارة Linux",
    }
    lines=[
        "نعم، **نظام المساعد الشخصي المحيط بـ Qwen لديه وصول فعلي إلى الذاكرة الدائمة** عبر طبقة Python.",
        f"- قاعدة البيانات: **{backend}** — اتصالها ناجح.",
        f"- الذاكرة الدائمة: **{memory_count} سجلاً نشطاً**؛ يمكن لـ Python عرضها والبحث فيها.",
        "",
        "**الأدوات التي فحصها النظام الآن:**",
    ]
    for item in tools:
        caps=", ".join(item.get("capabilities",[])) or "لا توجد صلاحيات متاحة حالياً"
        state="متاحة" if item.get("availability_state")=="available" else item.get("availability_state","غير معروف")
        lines.append(f"- {labels.get(item['id'],item['id'])}: {state} — {caps}.")
    lines.extend([
        "",
        "**الفرق المهم:** Qwen نفسه لا يفتح MariaDB ولا ينفّذ Python مباشرة. طبقة Python هي التي تستدعي الأدوات وتسترجع البيانات، ثم تمرّر النتائج إلى Qwen ليصوغ الإجابة. لذلك إجابة «لا أملك ذاكرة» غير صحيحة عند وصف النظام كاملاً.",
    ])
    return "\n".join(lines)


def _prepare_chat(prompt: str, conversation_id: int | None = None):
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>MAX_MESSAGE_CHARS:
        raise ValueError("الرسالة فارغة أو تتجاوز الحد المسموح.")
    overview=_is_memory_overview_request(prompt)
    capability=_is_capability_request(prompt)
    with connect() as db:
        cid=int(conversation_id) if conversation_id is not None else ensure_conversation(db)
        conversation=db.execute(
            "SELECT c.id,c.title FROM assistant_conversations c WHERE c.id=?",(cid,)
        ).fetchone()
        if not conversation:
            raise ValueError("المحادثة المطلوبة غير موجودة")
        # Assign the title once, from the first user message only. Never overwrite a chosen title.
        if conversation["title"] == "محادثة جديدة":
            title=build_conversation_title(prompt)
            if title != "محادثة جديدة":
                db.execute("UPDATE assistant_conversations SET title=? WHERE id=? AND title='محادثة جديدة'",(title,cid))
        db.execute("INSERT INTO assistant_messages(conversation_id,sender,content) VALUES(?,?,?)",(cid,"user",prompt))

    if overview:
        result=execute_tool("assistant_memory","list",{"limit":50})
    elif capability:
        result={"items":[]}
    else:
        result=execute_tool("assistant_memory","search",{"query":prompt,"limit":8})
    memories=result.get("items",[])
    context=format_context(memories,max_chars=1500)
    with connect() as db:
        lessons=recall_lessons(db,prompt,limit=4)
    lesson_context=format_lessons(lessons,max_chars=900)

    with connect() as db:
        history=[{"role":{"user":"user","qwen":"assistant"}.get(r["sender"],"assistant"),"content":r["content"]}
          for r in db.execute("SELECT sender,content FROM assistant_messages WHERE conversation_id=? ORDER BY id DESC LIMIT 6",(cid,)).fetchall()[::-1]]

    # Bound the prompt sent to the small on-device model; retain the newest turns first.
    budget=1200
    kept=[]
    for item in reversed(history):
        content=item["content"]
        if len(content)>700:
            content=content[-700:]
        cost=len(content)
        if budget-cost<0:
            break
        kept.append({**item,"content":content})
        budget-=cost
    history=list(reversed(kept))

    runtime=""
    if memories:
        runtime=f"نتائج الذاكرة التالية استرجعها Python فعلياً من MariaDB ({len(memories)} سجل):"
    system=system_prompt()+"\n\n"+runtime
    if context:
        system += "\n\n"+context
    elif overview:
        system += "\n\nلم تُرجع قاعدة البيانات أي سجلات ذاكرة نشطة لهذا الطلب."
    if lesson_context:
        system += "\n\n"+lesson_context
    messages=[{"role":"system","content":system}]+history
    return cid,messages,overview,memories,capability


def _format_memory_inventory(items):
    labels={"profile":"ملف شخصي","preference":"تفضيل","project":"مشروع","episode":"حدث","skill":"مهارة","environment":"بيئة","tool_note":"ملاحظة أداة"}
    lines=[f"استرجعت طبقة Python من قاعدة MariaDB **{len(items)} سجلاً نشطاً** في الذاكرة الدائمة:"]
    for index,item in enumerate(items,1):
        value=json.dumps(item["value"],ensure_ascii=False,separators=(",",":"))
        lines.append(f"{index}. **{labels.get(item['kind'],item['kind'])} — {item['key']}**: {value}")
    if not items:
        lines.append("لا توجد سجلات ذاكرة نشطة.")
    lines.append("هذه سجلات قاعدة البيانات، وليست مجرد سجل المحادثة الحالية.")
    return "\n".join(lines)


def _generate_learning_draft(experience_id: int) -> None:
    """Run slow local-model lesson drafting off the HTTP request thread."""
    try:
        with connect() as db:
            experience=get_experience(db,experience_id)
        if not experience:
            return
        generated=chat([
          {"role":"system","content":"استخرج درساً عملياً واحداً من التجربة فقط. أعد سطرين بالضبط: TRIGGER: الحالة التي ينطبق عليها الدرس، ثم LESSON: الإجراء أو المبدأ المستفاد. لا تخترع معلومات ولا تكتب مقدمات."},
          {"role":"user","content":json.dumps({k:experience[k] for k in ("category","context","action_text","outcome","success","feedback")},ensure_ascii=False)}
        ])
        trigger=next((line.split(":",1)[1].strip() for line in generated.splitlines() if line.strip().upper().startswith("TRIGGER:")),"")
        lesson=next((line.split(":",1)[1].strip() for line in generated.splitlines() if line.strip().upper().startswith("LESSON:")),"")
        with connect() as db:
            if trigger and lesson:
                create_lesson(db,experience_id=experience_id,trigger_text=trigger,lesson_text=lesson,confidence=0.55)
                set_draft_status(db,experience_id,"ready")
            else:
                set_draft_status(db,experience_id,"failed")
    except Exception:
        try:
            with connect() as db:
                set_draft_status(db,experience_id,"failed")
        except Exception:
            pass


def _save_assistant_answer(conversation_id: int, answer: str) -> None:
    with connect() as db:
        db.execute("INSERT INTO assistant_messages(conversation_id,sender,content) VALUES(?,?,?)",(conversation_id,"qwen",answer))
        db.execute("UPDATE assistant_conversations SET updated_at=? WHERE id=?",(datetime.now(timezone.utc).isoformat(),conversation_id))


def _refine_conversation_title(conversation_id: int, current_prompt: str) -> None:
    """Use local Qwen to refine the fallback title once, after the first topic turn."""
    try:
        with connect() as db:
            conversation=db.execute("SELECT title FROM assistant_conversations WHERE id=?",(conversation_id,)).fetchone()
            messages=db.execute(
                "SELECT content FROM assistant_messages WHERE conversation_id=? AND sender='user' ORDER BY id",
                (conversation_id,),
            ).fetchall()
        if not conversation:
            return
        first_topic=next((row["content"] for row in messages
                          if build_conversation_title(row["content"]) != "محادثة جديدة"),None)
        if not first_topic or first_topic.strip() != current_prompt.strip():
            return
        fallback=build_conversation_title(first_topic)
        if conversation["title"] != fallback:
            return
        generated=chat([
            {"role":"system","content":"اكتب عنواناً قصيراً لهذه المحادثة بالعربية، من 3 إلى 6 كلمات. أخرج العنوان فقط بلا علامات اقتباس أو شرح. استند إلى موضوع رسالة المستخدم ولا تخترع تفاصيل."},
            {"role":"user","content":first_topic[:1800]},
        ],temperature=0.2)
        title=normalize_generated_title(generated,fallback)
        if title != fallback:
            with connect() as db:
                db.execute("UPDATE assistant_conversations SET title=? WHERE id=? AND title=?",(title,conversation_id,fallback))
    except Exception:
        # Title refinement is optional; the deterministic local fallback remains valid.
        return


def _learning_command_turn(prompt: str, conversation_id: int | None = None):
    cid,messages,_,_,_=_prepare_chat(prompt,conversation_id)
    previous=next((item["content"] for item in reversed(messages[1:-1])
                   if item.get("role")=="assistant" and item.get("content","").strip()),"")
    with connect() as db:
        experience=record_experience(db,category="تعلّم من المحادثة",
          context=prompt,action=previous or "توجيه مباشر من المستخدم",
          outcome="طلب المستخدم تحويل هذا التوجيه إلى درس قابل للمراجعة",
          success=None,feedback=prompt,consent=True)
        set_draft_status(db,experience["id"],"generating")
    threading.Thread(target=_generate_learning_draft,args=(experience["id"],),daemon=True).start()
    answer="سجلت توجيهك كتجربة تعليمية مستقلة عن الذاكرة الشخصية. Qwen يصوغ الآن درساً مقترحاً؛ لن أعتبره قاعدة معتمدة قبل مراجعتك."
    _save_assistant_answer(cid,answer)
    _refine_conversation_title(cid,prompt)
    return cid,answer


def _computer_control_request(prompt: str) -> str | None:
    """Recognize explicit, read-only requests for the built-in desktop tool.

    The current local Qwen endpoint advertises completion-only capability, so
    this deterministic adapter bridges a small, explicit intent to the tool
    engine without pretending native model tool-calling is enabled.
    """
    text = prompt.casefold().strip()
    patterns = (
        r"(?:افحص|تحقق من|اعرض|شو|ما هي|ما حالة|هل)\s*(?:لي\s*)?(?:حالة\s*)?(?:أداة\s*)?التحكم\s*(?:ب|على)\s*(?:سطح المكتب|الكمبيوتر)",
        r"(?:افحص|تحقق من|اعرض)\s*(?:حالة\s*)?(?:سطح المكتب|الكمبيوتر)",
        r"(?:desktop|computer)\s+(?:control\s+)?status",
        r"is\s+(?:the\s+)?desktop\s+control\s+available",
    )
    return "status" if any(re.search(pattern, text) for pattern in patterns) else None


def _explicit_tool_command(prompt: str):
    """Parse an explicit tool invocation independently of model function-calling."""
    match = re.fullmatch(r"/tool\s+([a-z_]+)\s+([a-z_]+)(?:\s+(\{.*\}))?", prompt.strip(), re.DOTALL)
    if not match:
        return None
    tool_id, action, raw_payload = match.groups()
    try:
        payload = json.loads(raw_payload) if raw_payload else {}
    except ValueError as exc:
        raise ValueError("صيغة JSON لمدخلات الأداة غير صحيحة.") from exc
    if not isinstance(payload, dict):
        raise ValueError("مدخلات الأداة يجب أن تكون كائناً JSON.")
    return tool_id, action, payload


def _assistant_tool_reply(prompt: str) -> tuple[str | None, list[dict]]:
    command = _explicit_tool_command(prompt)
    if command is None:
        action = _computer_control_request(prompt)
        if action is None:
            return None, []
        tool_id, payload = "computer_control", {}
    else:
        tool_id, action, payload = command
    try:
        result = execute_tool(tool_id, action, payload)
        reply = "نفّذت طبقة Python استدعاء الأداة المطلوب. النتيجة الفعلية:\n" + json.dumps(result, ensure_ascii=False, indent=2)[:7000]
    except Exception as exc:
        reply = f"وصل الطلب إلى محرك الأدوات، لكن التنفيذ رُفض أو تعذّر: {str(exc)[:500]}"
    return reply, [{"tool_id": tool_id, "action": action}]


def chat_turn(prompt: str, conversation_id: int | None = None) -> dict:
    if _is_learning_request(prompt):
        cid,answer=_learning_command_turn(prompt,conversation_id)
        return {"reply":answer,"conversation_id":cid}
    cid,messages,overview,memories,capability=_prepare_chat(prompt,conversation_id)
    tools_used = []
    if overview:
        answer=_format_memory_inventory(memories)
    elif capability:
        tools=check_all()
        memory_count=execute_tool("assistant_memory","list",{"limit":50})["count"]
        answer=_format_capability_report(tools,memory_count,backend_name())
    else:
        tool_reply, tools_used = _assistant_tool_reply(prompt)
        answer = tool_reply if tool_reply is not None else chat(messages)
    _save_assistant_answer(cid,answer)
    _refine_conversation_title(cid,prompt)
    return {"reply":answer,"conversation_id":cid,"tools_used":tools_used}


def stream_chat_turn(prompt: str, conversation_id: int | None = None):
    if _is_learning_request(prompt):
        cid,answer=_learning_command_turn(prompt,conversation_id)
        yield ("delta",{"text":answer})
        yield ("done",{"conversation_id":cid})
        return
    cid,messages,overview,memories,capability=_prepare_chat(prompt,conversation_id)
    tool_reply, tools_used = _assistant_tool_reply(prompt) if not (overview or capability) else (None, [])
    parts=[]
    if overview:
        source=_format_memory_inventory(memories)
        chunks=(source[offset:offset+120] for offset in range(0,len(source),120))
    elif capability:
        tools=check_all()
        memory_count=execute_tool("assistant_memory","list",{"limit":50})["count"]
        source=_format_capability_report(tools,memory_count,backend_name())
        chunks=(source[offset:offset+120] for offset in range(0,len(source),120))
    elif tool_reply is not None:
        chunks=(tool_reply[offset:offset+120] for offset in range(0,len(tool_reply),120))
    else:
        chunks=stream_chat(messages)
    for chunk in chunks:
        if chunk:
            parts.append(chunk)
            yield ("delta",{"text":chunk})
    answer="".join(parts)
    if not answer.strip():
        raise ModelUnavailable("لم يُنتج النموذج نصاً قابلاً للعرض.")
    _save_assistant_answer(cid,answer)
    _refine_conversation_title(cid,prompt)
    yield ("done",{"conversation_id":cid,"tools_used":tools_used})


def _is_trusted_local_request(host: str, origin: str | None, fetch_site: str | None, port: int = PORT) -> bool:
    """Reject DNS-rebinding hosts and cross-origin browser requests to the loopback API."""
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if (host or "").strip().lower() not in allowed_hosts:
        return False
    if fetch_site and fetch_site.lower() == "cross-site":
        return False
    if origin:
        parsed = urlparse(origin)
        if parsed.scheme != "http" or parsed.netloc.lower() not in allowed_hosts:
            return False
    return True


class Handler(BaseHTTPRequestHandler):
    server_version="DeyaaAssistant/0.3"
    def log_message(self,*args): pass
    def reject_untrusted_request(self):
        if not _is_trusted_local_request(
            self.headers.get("Host", ""),
            self.headers.get("Origin"),
            self.headers.get("Sec-Fetch-Site"),
        ):
            self.send_json({"error":"الطلب مرفوض: مصدر أو مضيف غير موثوق."},403)
            return True
        # All application API routes are private to the Laravel server-side proxy.
        # Bridge routes keep their separate BRIDGE_TOKEN authentication.
        if urlparse(self.path).path.startswith("/api/"):
            supplied = self.headers.get("X-Assistant-Internal-Token", "")
            if not INTERNAL_API_TOKEN or not hmac.compare_digest(supplied, INTERNAL_API_TOKEN):
                self.send_json({"error":"غير مصرح: واجهة API داخلية."},401)
                return True
        return False
    def send_json(self,data,status=200):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(raw))); self.send_header("Cache-Control","no-store")
        self.end_headers()
        try: self.wfile.write(raw)
        except BrokenPipeError: pass
    def send_sse_event(self,event,data):
        raw=(f"event: {event}\ndata: "+json.dumps(data,ensure_ascii=False)+"\n\n").encode("utf-8")
        self.wfile.write(raw)
        self.wfile.flush()
    def read_json(self):
        size=int(self.headers.get("Content-Length","0"))
        if size>MAX_MESSAGE_CHARS*2: raise ValueError("حجم الطلب أكبر من المسموح")
        return json.loads(self.rfile.read(size) or b"{}")
    def authorized_bridge(self):
        return bool(BRIDGE_TOKEN) and self.headers.get("Authorization")==f"Bearer {BRIDGE_TOKEN}"
    def do_GET(self):
        if self.reject_untrusted_request(): return
        path=urlparse(self.path).path
        try:
            if path=="/api/state":
                with connect() as db:
                    cid=ensure_conversation(db)
                    convs=db.execute("SELECT c.id,c.title,c.updated_at,(SELECT COUNT(*) FROM assistant_messages m WHERE m.conversation_id=c.id) message_count FROM assistant_conversations c ORDER BY c.updated_at DESC,c.id DESC LIMIT 80").fetchall()
                    msgs=db.execute("SELECT sender AS role,content,created_at FROM assistant_messages WHERE conversation_id=? ORDER BY id",(cid,)).fetchall()
                    tasks=[dict(x) for x in db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 50")]
                    goals=[dict(x) for x in db.execute("SELECT * FROM goals ORDER BY created_at DESC LIMIT 50")]
                    counts={"memory":db.execute("SELECT (SELECT COUNT(*) FROM memory)+(SELECT COUNT(*) FROM personal_memory WHERE status='active')").fetchone()[0],"facts":db.execute("SELECT COUNT(*) FROM facts").fetchone()[0],"tasks":db.execute("SELECT COUNT(*) FROM tasks WHERE status NOT IN ('done','complete','completed')").fetchone()[0],"goals":db.execute("SELECT COUNT(*) FROM goals WHERE research_status IN ('complete','completed','done')").fetchone()[0]}
                items=[dict(x,active=int(x['id'])==cid) for x in convs]
                self.send_json({"conversation_id":cid,"conversations":items,"messages":[dict(x,role='assistant' if x['role']=='qwen' else x['role']) for x in msgs],"stats":counts,"tasks":tasks,"goals":goals})
            elif path.startswith("/api/data/"):
                kind=path.rsplit('/',1)[-1]
                with connect() as db:
                    if kind=="memory":
                        rows=[dict(x) for x in db.execute("SELECT id,content,memory_type,source,created_at FROM memory ORDER BY id DESC LIMIT 200")]
                        rows += [dict(x,content=x['value_json'],memory_type=x['kind']) for x in db.execute("SELECT id,`key`,value_json,kind,source,created_at FROM personal_memory WHERE status='active' ORDER BY id DESC LIMIT 200")]
                    elif kind=="facts": rows=[dict(x) for x in db.execute("SELECT * FROM facts ORDER BY id DESC LIMIT 200")]
                    elif kind=="tasks": rows=[dict(x) for x in db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 200")]
                    elif kind=="goals": rows=[dict(x) for x in db.execute("SELECT * FROM goals ORDER BY created_at DESC LIMIT 200")]
                    else: return self.send_json({"error":"not found"},404)
                self.send_json({"items":rows,"total":len(rows)})
            elif path=="/api/health":
                with connect() as db: db.execute("SELECT 1")
                self.send_json({"ok":True,"service":"available","model":model_health(),"database":"available",
                  "database_backend":backend_name(),"phone":inspect_transport(),"bridge":"configured" if BRIDGE_TOKEN else "local_only"})
            elif path=="/api/tools": self.send_json({"tools":check_all()})
            elif path=="/api/phone": self.send_json(inspect_transport())
            elif path=="/api/memory":
                q=parse_qs(urlparse(self.path).query); query=(q.get("q") or [""])[0]; kind=(q.get("kind") or [None])[0]
                with connect() as db: items=list_memory(db,query=query,kind=kind,limit=200)
                self.send_json({"items":items,"count":len(items)})
            elif path=="/api/memory/export":
                with connect() as db: result=export_memory(db)
                self.send_json(result)
            elif path=="/api/learning":
                with connect() as db: result=list_learning(db,limit=50)
                self.send_json(result)
            elif path=="/api/history":
                with connect() as db:
                    cid=ensure_conversation(db)
                    rows=db.execute("SELECT sender,content,created_at FROM assistant_messages WHERE conversation_id=? ORDER BY id DESC LIMIT 80",(cid,)).fetchall()
                self.send_json({"conversation_id":cid,"messages":[dict(x) for x in rows][::-1]})
            elif path=="/api/approvals":
                with connect() as db:
                    rows=db.execute("SELECT id,action,target,status,created_at,expires_at FROM approval_requests ORDER BY created_at DESC LIMIT 50").fetchall()
                self.send_json({"items":[dict(x) for x in rows]})
            elif path.startswith("/bridge/sessions/") and path.endswith("/transcript"):
                if not self.authorized_bridge(): return self.send_json({"error":"unauthorized"},401)
                sid=path.split("/")[3]; self.send_json({"messages":transcript(sid)})
            else: self.send_json({"error":"not found"},404)
        except Exception as exc: self.send_json({"error":str(exc)},400)
    def do_POST(self):
        if self.reject_untrusted_request(): return
        path=urlparse(self.path).path
        try:
            body=self.read_json()
            if path=="/api/conversations/new":
                with connect() as db:
                    db.execute("UPDATE assistant_conversations SET status='archived' WHERE status='active'")
                    cur=db.execute("INSERT INTO assistant_conversations(title,status) VALUES('محادثة جديدة','active')")
                    cid=cur.lastrowid
                self.send_json({"conversation_id":cid},201)
            elif path=="/api/conversations/active":
                cid=int(body.get("conversation_id",0))
                with connect() as db:
                    if not db.execute("SELECT id FROM assistant_conversations WHERE id=?",(cid,)).fetchone(): return self.send_json({"error":"المحادثة غير موجودة"},404)
                    db.execute("UPDATE assistant_conversations SET status='archived' WHERE status='active'")
                    db.execute("UPDATE assistant_conversations SET status='active' WHERE id=?",(cid,))
                self.send_json({"conversation_id":cid,"active":True})
            elif path=="/api/chat/stream":
                prompt=body.get("message","")
                if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>MAX_MESSAGE_CHARS:
                    return self.send_json({"error":"الرسالة فارغة أو تتجاوز الحد المسموح."},400)
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream; charset=utf-8")
                self.send_header("Cache-Control","no-cache, no-transform")
                self.send_header("Connection","close")
                self.send_header("X-Accel-Buffering","no")
                self.end_headers()
                try:
                    for event,data in stream_chat_turn(prompt,body.get("conversation_id")):
                        self.send_sse_event(event,data)
                except ModelUnavailable as exc:
                    try: self.send_sse_event("error",{"error":str(exc)})
                    except BrokenPipeError: pass
                except BrokenPipeError:
                    pass
                except Exception as exc:
                    try: self.send_sse_event("error",{"error":"تعذر إكمال الطلب.","type":type(exc).__name__})
                    except BrokenPipeError: pass
                return
            elif path=="/api/chat":
                try: self.send_json(chat_turn(body.get("message",""),body.get("conversation_id")))
                except ModelUnavailable as exc: self.send_json({"error":str(exc)},503)
            elif path=="/api/learning/experiences":
                with connect() as db:
                    experience=record_experience(db,category=body.get("category",""),context=body.get("context",""),
                      action=body.get("action",""),outcome=body.get("outcome",""),success=body.get("success"),
                      feedback=body.get("feedback",""),consent=body.get("consent") is True)
                    set_draft_status(db,experience["id"],"generating")
                experience["draft_status"]="generating"
                threading.Thread(target=_generate_learning_draft,args=(experience["id"],),daemon=True).start()
                self.send_json({"experience":experience,"draft_status":"generating"},202)
            elif path.startswith("/api/learning/lessons/") and path.endswith("/review"):
                lesson_id=int(path.split("/")[4])
                with connect() as db: item=review_lesson(db,lesson_id,approved=body.get("approved"),consent=body.get("consent") is True)
                self.send_json({"lesson":item})
            elif path=="/api/memory":
                with connect() as db:
                    item=remember(db,kind=body.get("kind","fact"),key=body.get("key",""),value=body.get("value"),
                      source="user_explicit",confidence=body.get("confidence",0.8),sensitivity=body.get("sensitivity","normal"),
                      consent=body.get("consent") is True,sensitive_consent=body.get("sensitive_consent") is True,
                      justification=body.get("justification",""),user_confirmed=body.get("user_confirmed",False),
                      valid_until=body.get("valid_until"),metadata=body.get("metadata",{}))
                self.send_json({"item":item},201)
            elif path.startswith("/api/memory/") and path.endswith("/status"):
                mid=int(path.split("/")[3])
                with connect() as db: set_status(db,mid,body.get("status"),consent=body.get("consent") is True)
                self.send_json({"updated":True})
            elif path=="/api/tools/execute":
                self.send_json(execute_tool(body.get("tool_id",""),body.get("action",""),body.get("payload",{})))
            elif path=="/api/approvals":
                aid=request_approval(body.get("action",""),body.get("target",""),body.get("details",{}),body.get("idempotency_key",""))
                self.send_json({"approval_id":aid,"status":"pending"},201)
            elif path.startswith("/api/approvals/") and path.endswith("/decision"):
                aid=path.split("/")[3]
                status=decide_approval(aid,body.get("approved") is True)
                self.send_json({"status":status})
            elif path=="/bridge/sessions":
                if not self.authorized_bridge(): return self.send_json({"error":"unauthorized"},401)
                sid=create_session(body.get("title","ChatGPT ↔ Qwen"),body.get("max_rounds",3))
                self.send_json({"session_id":sid},201)
            elif path.startswith("/bridge/sessions/") and path.endswith("/messages"):
                if not self.authorized_bridge(): return self.send_json({"error":"unauthorized"},401)
                sid=path.split("/")[3]
                result=send_to_qwen(sid,body.get("content",""),body.get("idempotency_key",""))
                self.send_json(result)
            else: self.send_json({"error":"not found"},404)
        except PermissionError as exc: self.send_json({"error":str(exc)},403)
        except KeyError as exc: self.send_json({"error":str(exc)},404)
        except (ValueError,json.JSONDecodeError) as exc: self.send_json({"error":str(exc)},400)
        except Exception as exc: self.send_json({"error":"internal error","type":type(exc).__name__},500)
    def do_PATCH(self):
        if self.reject_untrusted_request(): return
        try:
            body=self.read_json(); path=urlparse(self.path).path
            if not path.startswith("/api/memory/"): return self.send_json({"error":"not found"},404)
            mid=int(path.split("/")[3]); consent=body.pop("consent",False) is True
            with connect() as db: item=update_memory(db,mid,body,consent=consent)
            self.send_json({"item":item})
        except PermissionError as exc: self.send_json({"error":str(exc)},403)
        except KeyError as exc: self.send_json({"error":str(exc)},404)
        except Exception as exc: self.send_json({"error":str(exc)},400)
    def do_DELETE(self):
        if self.reject_untrusted_request(): return
        try:
            path=urlparse(self.path).path
            if not path.startswith("/api/memory/"): return self.send_json({"error":"not found"},404)
            mid=int(path.split("/")[3]); body=self.read_json()
            if body.get("consent") is not True: return self.send_json({"error":"يلزم تأكيد صريح للأرشفة."},403)
            with connect() as db: set_status(db,mid,"archived",consent=True)
            self.send_json({"archived":True,"id":mid})
        except KeyError as exc: self.send_json({"error":str(exc)},404)
        except Exception as exc: self.send_json({"error":str(exc)},400)


def main():
    initialize()
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    print(f"Personal Assistant listening on http://{HOST}:{PORT}; DB={backend_name()}; Model={MODEL_URL}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()


if __name__=="__main__": main()
