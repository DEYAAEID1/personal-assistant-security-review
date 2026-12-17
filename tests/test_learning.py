import sqlite3
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from personal_assistant import server
from personal_assistant.learning import (
    initialize, record_experience, create_lesson, review_lesson,
    list_learning, recall_lessons, format_lessons, get_experience, set_draft_status, recover_interrupted_drafts,
)

class LearningTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        initialize(self.db)

    def tearDown(self):
        self.db.close()

    def experience(self, **overrides):
        data=dict(category="برمجة",context="تعطل اتصال MariaDB بعد تغيير الإعدادات",
          action="فحص متغيرات البيئة وسجل الخدمة",outcome="عاد الاتصال بعد تصحيح الإعداد",
          success=True,feedback="افحص الإعداد الفعلي قبل تعديل الكود",consent=True)
        data.update(overrides)
        return record_experience(self.db,**data)

    def test_consent_required_and_validation(self):
        with self.assertRaises(PermissionError):
            self.experience(consent=False)
        with self.assertRaises(ValueError):
            self.experience(success="yes")

    def test_proposed_lesson_not_used_until_approved(self):
        exp=self.experience()
        lesson=create_lesson(self.db,experience_id=exp["id"],
          trigger_text="عند فشل اتصال MariaDB",lesson_text="افحص إعدادات البيئة والسجل أولاً")
        self.assertEqual(lesson["status"],"proposed")
        self.assertEqual(recall_lessons(self.db,"فشل اتصال MariaDB"),[])
        approved=review_lesson(self.db,lesson["id"],approved=True,consent=True)
        self.assertEqual(approved["status"],"approved")
        recalled=recall_lessons(self.db,"فشل اتصال MariaDB")
        self.assertEqual(len(recalled),1)
        self.assertIn("افحص إعدادات البيئة",format_lessons(recalled))

    def test_rejection_and_single_review(self):
        exp=self.experience()
        lesson=create_lesson(self.db,experience_id=exp["id"],
          trigger_text="اختبار",lesson_text="درس تجريبي")
        rejected=review_lesson(self.db,lesson["id"],approved=False,consent=True)
        self.assertEqual(rejected["status"],"rejected")
        with self.assertRaises(KeyError):
            review_lesson(self.db,lesson["id"],approved=True,consent=True)
        self.assertEqual(recall_lessons(self.db,"اختبار"),[])

    def test_background_draft_is_saved_as_proposed(self):
        exp=self.experience()
        set_draft_status(self.db,exp["id"],"generating")
        @contextmanager
        def isolated_connect():
            yield self.db
        with patch.object(server,"connect",isolated_connect), patch.object(
            server,"chat",return_value="TRIGGER: عند تعطل اتصال قاعدة البيانات\nLESSON: افحص حالة الخدمة والإعدادات أولاً"):
            server._generate_learning_draft(exp["id"])
        updated=get_experience(self.db,exp["id"])
        self.assertEqual(updated["draft_status"],"ready")
        items=list_learning(self.db)["lessons"]
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]["status"],"proposed")
        self.assertEqual(recall_lessons(self.db,"تعطل اتصال قاعدة البيانات"),[])

    def test_interrupted_draft_recovery(self):
        exp=self.experience()
        set_draft_status(self.db,exp["id"],"generating")
        recover_interrupted_drafts(self.db)
        self.assertEqual(get_experience(self.db,exp["id"])["draft_status"],"failed")
        exp2=self.experience(category="تجربة ثانية")
        lesson=create_lesson(self.db,experience_id=exp2["id"],
          trigger_text="حالة",lesson_text="درس محفوظ")
        set_draft_status(self.db,exp2["id"],"generating")
        recover_interrupted_drafts(self.db)
        self.assertEqual(get_experience(self.db,exp2["id"])["draft_status"],"ready")

    def test_background_generation_failure_is_recorded(self):
        exp=self.experience()
        set_draft_status(self.db,exp["id"],"generating")
        @contextmanager
        def isolated_connect():
            yield self.db
        with patch.object(server,"connect",isolated_connect), patch.object(
            server,"chat",side_effect=RuntimeError("model unavailable")):
            server._generate_learning_draft(exp["id"])
        self.assertEqual(get_experience(self.db,exp["id"])["draft_status"],"failed")

    def test_explicit_chat_learning_command_records_experience(self):
        self.assertTrue(server._is_learning_request("تعلم من هذا، لا تكرر الخطأ"))
        self.assertTrue(server._is_learning_request("احفظ هذا كدرس"))
        self.assertFalse(server._is_learning_request("علمني أساسيات بايثون"))
        @contextmanager
        def isolated_connect():
            yield self.db
        messages=[{"role":"system","content":"system"},
          {"role":"assistant","content":"الإجابة السابقة التي سببت التصحيح"},
          {"role":"user","content":"تعلم من هذا: تحقق من السجلات أولاً"}]
        with patch.object(server,"_prepare_chat",return_value=(77,messages,False,[],False)), \
             patch.object(server,"connect",isolated_connect), \
             patch.object(server.threading,"Thread") as thread, \
             patch.object(server,"_save_assistant_answer"):
            cid,answer=server._learning_command_turn("تعلم من هذا: تحقق من السجلات أولاً",77)
        self.assertEqual(cid,77)
        self.assertIn("تجربة تعليمية",answer)
        exp=list_learning(self.db)["experiences"][0]
        self.assertEqual(exp["action_text"],"الإجابة السابقة التي سببت التصحيح")
        self.assertEqual(exp["draft_status"],"generating")
        thread.assert_called_once()
        thread.return_value.start.assert_called_once()

    def test_stats_and_experience_are_persisted(self):
        exp=self.experience()
        result=list_learning(self.db)
        self.assertEqual(result["stats"]["experiences"],1)
        self.assertEqual(result["experiences"][0]["id"],exp["id"])
        self.assertEqual(result["stats"]["lessons_proposed"],0)

if __name__=="__main__":
    unittest.main()
