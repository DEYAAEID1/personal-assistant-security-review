import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from personal_assistant.tools import system_operations, filesystem
from personal_assistant.tools.catalog import public_catalog
from personal_assistant.tools.policy import validate_invocation


class SystemOperationsTests(unittest.TestCase):
    def test_cross_platform_shell_selection(self):
        with patch.object(system_operations, "_platform_name", return_value="linux"), patch("shutil.which", return_value="/bin/bash"):
            self.assertEqual(system_operations._shell_argv("echo ok", "auto")[0], "/bin/bash")
        with patch.object(system_operations, "_platform_name", return_value="windows"), patch("shutil.which", return_value="C:/pwsh.exe"):
            self.assertEqual(system_operations._shell_argv("Write-Output ok", "powershell")[0], "C:/pwsh.exe")

    def test_run_command_is_bounded_and_reports_exit_code(self):
        fake = MagicMock(returncode=0, stdout="ok", stderr="")
        with patch.object(system_operations, "_shell_argv", return_value=["fake"]), patch("subprocess.run", return_value=fake) as run:
            result = system_operations.run_command("echo ok", timeout_seconds=999)
        self.assertEqual(result["return_code"], 0)
        self.assertEqual(run.call_args.kwargs["timeout"], system_operations.MAX_COMMAND_SECONDS)

    def test_development_environment_detects_available_tools(self):
        fake = MagicMock(returncode=0, stdout="Python 3.12", stderr="")
        with patch("shutil.which", side_effect=lambda name: "/usr/bin/python3" if name == "python3" else None), patch("subprocess.run", return_value=fake):
            result = system_operations.development_environment()
        self.assertIn("python", result["tools"])

    def test_catalog_contains_system_capabilities_and_mutations_remain_blocked(self):
        catalog = {x["id"]: x for x in public_catalog()}
        self.assertIn("system_operations", catalog)
        self.assertIn("run_command", {x["id"] for x in catalog["system_operations"]["actions"]})
        with self.assertRaises(PermissionError):
            validate_invocation("system_operations", "run_command", {"command": "echo no"})
        with self.assertRaises(PermissionError):
            validate_invocation("system_operations", "process_terminate", {"pid": 99999})

    def test_move_rename_never_overwrites_destination(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"ASSISTANT_FILE_ROOTS": tmp}):
            root = Path(tmp)
            source, dest = root / "a.txt", root / "b.txt"
            source.write_text("source")
            dest.write_text("keep")
            with self.assertRaises(FileExistsError):
                filesystem.move_rename(str(source), str(dest))
            self.assertEqual(source.read_text(), "source")
            self.assertEqual(dest.read_text(), "keep")

    def test_move_rename_moves_file_within_allowed_root(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"ASSISTANT_FILE_ROOTS": tmp}):
            root = Path(tmp)
            source, dest = root / "a.txt", root / "sub" / "b.txt"
            source.write_text("source")
            filesystem.move_rename(str(source), str(dest))
            self.assertFalse(source.exists())
            self.assertEqual(dest.read_text(), "source")


if __name__ == "__main__":
    unittest.main()
