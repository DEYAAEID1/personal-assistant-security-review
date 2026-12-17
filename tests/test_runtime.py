import json, sqlite3, tempfile, unittest
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch
from personal_assistant.db import migrate, ensure_conversation
from personal_assistant.memory import remember, list_memory, recall, set_status, update_memory
from personal_assistant import security

class RuntimeTests(unittest.TestCase):
    def test_migration_preserves_legacy_messages(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(Path(tmp)/"test.db"); db.row_factory=sqlite3.Row
            db.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY,conversation_id INTEGER,role TEXT,content TEXT,created_at TEXT)")
            db.execute("INSERT INTO messages VALUES(1,1,'user','رسالة قديمة','2026-01-01')")
            migrate(db)
            self.assertEqual(db.execute("SELECT content FROM messages").fetchone()[0],"رسالة قديمة")
            self.assertGreater(ensure_conversation(db),0)
            db.close()

    def test_memory_consent_recall_update_archive(self):
        db=sqlite3.connect(":memory:"); db.row_factory=sqlite3.Row; migrate(db)
        item=remember(db,kind="preference",key="language",value="Arabic",consent=True,user_confirmed=True)
        self.assertEqual(len(recall(db,"Arabic")),1)
        updated=update_memory(db,item["id"],{"value":"Jordanian Arabic"},consent=True)
        self.assertEqual(updated["value"],"Jordanian Arabic")
        set_status(db,item["id"],"archived",consent=True)
        self.assertEqual(list_memory(db),[])
        db.close()

    def test_secret_memory_rejected(self):
        db=sqlite3.connect(":memory:"); db.row_factory=sqlite3.Row; migrate(db)
        with self.assertRaises(PermissionError):
            remember(db,kind="profile",key="token",value="secret",consent=True,sensitivity="secret")
        db.close()


    def test_permission_grant_requires_confirmation_and_can_be_revoked(self):
        with tempfile.TemporaryDirectory() as tmp:
            @contextmanager
            def isolated():
                c=sqlite3.connect(Path(tmp)/"permissions.db"); c.row_factory=sqlite3.Row
                c.execute("CREATE TABLE IF NOT EXISTS permission_grants(id INTEGER PRIMARY KEY AUTOINCREMENT,capability TEXT,target TEXT,granted_at TEXT,expires_at TEXT,revoked_at TEXT,grant_source TEXT)")
                c.execute("CREATE TABLE IF NOT EXISTS audit_events(event_type TEXT,actor TEXT,target TEXT,outcome TEXT,details_json TEXT)")
                try: yield c; c.commit()
                finally: c.close()
            with patch.object(security,"connect",isolated):
                with self.assertRaises(PermissionError):
                    security.grant_permission("write","linux_system.install",user_confirmed=False)
                grant_id=security.grant_permission("write","linux_system.install",user_confirmed=True,ttl_minutes=5)
                self.assertTrue(security.has_permission("write","linux_system.install"))
                self.assertFalse(security.has_permission("write","linux_system.other"))
                self.assertTrue(security.revoke_permission(grant_id,user_confirmed=True))
                self.assertFalse(security.has_permission("write","linux_system.install"))

    def test_approval_is_single_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            @contextmanager
            def isolated():
                c=sqlite3.connect(Path(tmp)/"approval.db"); c.row_factory=sqlite3.Row
                c.execute("CREATE TABLE IF NOT EXISTS approval_requests(id TEXT PRIMARY KEY,action TEXT,target TEXT,details_json TEXT,status TEXT,created_at TEXT,expires_at TEXT,decided_at TEXT,idempotency_key TEXT UNIQUE)")
                c.execute("CREATE TABLE IF NOT EXISTS audit_events(event_type TEXT,actor TEXT,target TEXT,outcome TEXT,details_json TEXT)")
                try: yield c; c.commit()
                finally: c.close()
            with patch.object(security,"connect",isolated):
                aid=security.request_approval("publish","test",{"x":1},"test-once")
                self.assertEqual(security.decide_approval(aid,True),"approved")
                with self.assertRaises(ValueError): security.decide_approval(aid,False)

if __name__=="__main__": unittest.main()