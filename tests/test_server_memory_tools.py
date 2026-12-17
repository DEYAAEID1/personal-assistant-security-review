import unittest
from personal_assistant.server import (
    _format_memory_inventory, _is_memory_overview_request,
    _is_capability_request, _format_capability_report, _is_trusted_local_request,
)


class ServerMemoryToolTests(unittest.TestCase):
    def test_loopback_request_origin_validation(self):
        self.assertTrue(_is_trusted_local_request("127.0.0.1:8765", "http://127.0.0.1:8765", "same-origin"))
        self.assertTrue(_is_trusted_local_request("localhost:8765", "http://localhost:8765", "same-origin"))
        self.assertFalse(_is_trusted_local_request("attacker.example:8765", None, None))
        self.assertFalse(_is_trusted_local_request("127.0.0.1:8765", "https://attacker.example", "cross-site"))
        self.assertFalse(_is_trusted_local_request("127.0.0.1:8765", "null", "cross-site"))

    def test_arabic_memory_inventory_intent(self):
        self.assertTrue(_is_memory_overview_request("عرفني عن كل محتويات الذاكرة الخاصة بك"))
        self.assertTrue(_is_memory_overview_request("اعرض لي الذاكرة"))
        self.assertTrue(_is_memory_overview_request("شو بتعرف عني؟"))
        self.assertTrue(_is_memory_overview_request("احكيلي شو بتتذكر عني"))
        self.assertTrue(_is_memory_overview_request("استرجع ذاكرتك واحكيلي شو بتعرف عني؟"))
        self.assertFalse(_is_memory_overview_request("كيف حالك اليوم؟"))

    def test_capability_questions_are_answered_by_runtime_not_llm_guessing(self):
        self.assertTrue(_is_capability_request("هل تستطيع الوصول إلى الذاكرة الدائمة واسترجاع معلوماتي؟"))
        self.assertTrue(_is_capability_request("ما مصادر البيانات التي تستطيع الوصول إليها؟"))
        self.assertTrue(_is_capability_request("هل تستطيع استدعاء وظائف Python أو API؟"))
        self.assertFalse(_is_capability_request("اكتب لي فكرة إعلان قصيرة"))

    def test_capability_report_distinguishes_qwen_from_python(self):
        report = _format_capability_report(
            [{"id":"assistant_memory","availability_state":"available","capabilities":["list","search"]}],
            13,
            "mariadb",
        )
        self.assertIn("13 سجلاً نشطاً", report)
        self.assertIn("Qwen نفسه لا يفتح MariaDB", report)
        self.assertIn("ذاكرة المساعد", report)

    def test_inventory_is_built_from_retrieved_records(self):
        items = [
            {"kind": "profile", "key": "preferred_language", "value": "Arabic"},
            {"kind": "project", "key": "local_personal_assistant", "value": {"model": "Qwen"}},
        ]
        answer = _format_memory_inventory(items)
        self.assertIn("2 سجلاً نشطاً", answer)
        self.assertIn("preferred_language", answer)
        self.assertIn("local_personal_assistant", answer)
        self.assertIn("قاعدة البيانات", answer)


if __name__ == "__main__":
    unittest.main()
