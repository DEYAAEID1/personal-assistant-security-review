import unittest
from personal_assistant.conversation_titles import build_conversation_title, normalize_generated_title


class ConversationTitleTests(unittest.TestCase):
    def test_memory_inventory_title(self):
        self.assertEqual(build_conversation_title("أريد منك جرداً كاملاً لكل ما هو محفوظ في ذاكرتك"), "جرد الذاكرة الدائمة")

    def test_identity_correction_title(self):
        self.assertEqual(build_conversation_title("Important identity correction: I am ChatGPT, not Deyaa."), "تصحيح هوية المساعد")

    def test_database_title(self):
        self.assertEqual(build_conversation_title("كيف ننقل الجداول إلى MariaDB؟"), "تطوير قاعدة البيانات")

    def test_greeting_does_not_lock_title(self):
        self.assertEqual(build_conversation_title("مرحبا"), "محادثة جديدة")

    def test_local_assistant_naming_topic(self):
        self.assertEqual(
            build_conversation_title("كيفك؟ قبل ما نبدأ، شو بتحب نسمّيك؟ خلّينا نختار إلك اسم."),
            "اختيار اسم للمساعد المحلي",
        )

    def test_generated_title_is_cleaned(self):
        self.assertEqual(normalize_generated_title("عنوان المحادثة: تطوير المساعد المحلي", "fallback"), "تطوير المساعد المحلي")
        self.assertEqual(normalize_generated_title("بالطبع، يمكنني مساعدتك", "fallback"), "fallback")

    def test_generic_fallback_is_short(self):
        title = build_conversation_title("بدي طريقة عملية لتوصيل الهاتف القديم باللابتوب")
        self.assertTrue(1 <= len(title.split()) <= 5)
        self.assertNotEqual(title, "محادثة جديدة")


if __name__ == "__main__":
    unittest.main()
