import unittest
from unittest.mock import patch

from personal_assistant.tools.catalog import public_catalog
from personal_assistant.tools.policy import validate_invocation
from personal_assistant.tools.manager import execute
from personal_assistant.tools import linux_system


class ToolEngineTests(unittest.TestCase):
    def test_catalog_exposes_only_declared_tools_and_actions(self):
        catalog={item["id"]:item for item in public_catalog()}
        self.assertIn("linux_system",catalog)
        self.assertIn("assistant_learning",catalog)
        self.assertEqual(
            {item["id"] for item in catalog["assistant_learning"]["actions"]},
            {"list", "recall", "record_experience", "create_lesson", "review_lesson"},
        )
        self.assertEqual(
            {item["id"] for item in catalog["linux_system"]["actions"]},
            {"overview","disk_usage","process_summary","service_status"},
        )

    def test_read_only_invocation_is_validated(self):
        spec=validate_invocation("linux_system","process_summary",{"limit":5})
        self.assertEqual(spec["permission"],"read")

    def test_unknown_tool_action_and_payload_fields_are_rejected(self):
        with self.assertRaises(PermissionError):
            validate_invocation("linux_system","run_command",{"command":"id"})
        with self.assertRaises(ValueError):
            validate_invocation("linux_system","overview",{"anything":True})
        with self.assertRaises(ValueError):
            validate_invocation("linux_system","process_summary",{"limit":True})

    def test_learning_read_actions_are_validated_and_consent_is_typed(self):
        self.assertEqual(validate_invocation("assistant_learning", "list", {})["permission"], "read")
        self.assertEqual(validate_invocation("assistant_learning", "recall", {"query": "اختبار"})["permission"], "read")
        payload={"category":"اختبار", "context":"سياق", "action":"فعل", "outcome":"نتيجة", "consent":True}
        # Valid write payload passes schema validation, then remains fail-closed until
        # the explicit permission/approval workflow is implemented.
        with patch("personal_assistant.tools.policy.has_permission", return_value=True):
            with self.assertRaises(PermissionError):
                validate_invocation("assistant_learning", "record_experience", payload)
        with self.assertRaises(ValueError):
            validate_invocation("assistant_learning", "record_experience", {**payload, "consent":"yes"})

    def test_service_names_are_allowlisted(self):
        with self.assertRaises(PermissionError):
            linux_system.service_status("ssh.service")

    def test_system_overview_returns_metadata_without_shell_access(self):
        with patch("personal_assistant.tools.manager._assert_enabled"), patch("personal_assistant.tools.manager.record_tool_event") as audit:
            result=execute("linux_system","overview",{})
        self.assertEqual(result["tool"],"linux_system")
        self.assertIn("architecture",result["result"])
        audit.assert_called_once()
        self.assertEqual(audit.call_args.kwargs["outcome"],"success")

    def test_denied_invocation_is_audited_without_persisting_payload(self):
        with patch("personal_assistant.tools.manager.record_tool_event") as audit:
            with self.assertRaises(PermissionError):
                execute("linux_system","unknown",{"password":"never-log-this"})
        audit.assert_called_once()
        self.assertEqual(audit.call_args.kwargs["outcome"],"denied")
        self.assertNotIn("never-log-this",str(audit.call_args))


if __name__ == "__main__":
    unittest.main()
