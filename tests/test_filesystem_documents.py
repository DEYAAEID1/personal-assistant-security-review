import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from personal_assistant.tools import filesystem, document_engine
from personal_assistant.tools.catalog import public_catalog
from personal_assistant.tools.policy import validate_invocation


class FileAndDocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {"ASSISTANT_FILE_ROOTS": str(self.root)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_list_search_info_and_read_are_bounded_to_root(self):
        f = self.root / "hello.md"
        f.write_text("# hello", encoding="utf-8")
        self.assertEqual(filesystem.read_text(str(f))["content"], "# hello")
        self.assertEqual(filesystem.file_info(str(f))["suffix"], ".md")
        self.assertEqual(len(filesystem.list_directory(str(self.root))["items"]), 1)
        self.assertEqual(len(filesystem.search_files(str(self.root), "hello")["matches"]), 1)

    def test_path_outside_allowed_root_is_rejected(self):
        with self.assertRaises(PermissionError):
            filesystem._safe_path("/etc/passwd")

    def test_create_text_never_overwrites_existing_file(self):
        f = self.root / "new.txt"
        filesystem.create_text(str(f), "first")
        with self.assertRaises(FileExistsError):
            filesystem.create_text(str(f), "second")
        self.assertEqual(f.read_text(), "first")

    def test_document_catalog_is_registered_and_mutations_are_blocked_by_policy(self):
        catalog = {x["id"]: x for x in public_catalog()}
        self.assertIn("filesystem", catalog)
        self.assertIn("document_engine", catalog)
        with self.assertRaises(PermissionError):
            validate_invocation("filesystem", "create_text", {"path": str(self.root / "x.txt"), "content": "x"})


    def test_copy_file_creates_separate_output(self):
        source = self.root / "original.txt"
        output = self.root / "copy.txt"
        source.write_text("keep source", encoding="utf-8")
        filesystem.copy_file(str(source), str(output))
        self.assertEqual(source.read_text(), "keep source")
        self.assertEqual(output.read_text(), "keep source")

    def test_pdf_page_edit_writes_new_copy(self):
        from pypdf import PdfReader, PdfWriter
        source = self.root / "two-pages.pdf"
        output = self.root / "one-page.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        writer.add_blank_page(width=300, height=300)
        with source.open("wb") as handle:
            writer.write(handle)
        result = document_engine.edit_pdf_pages(str(source), str(output), [0])
        self.assertEqual(result["remaining_pages"], 1)
        self.assertEqual(len(PdfReader(str(source)).pages), 2)
        self.assertEqual(len(PdfReader(str(output)).pages), 1)

    def test_docx_replacement_preserves_run_bold_style(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx optional dependency is not installed")
        source = self.root / "styled.docx"
        output = self.root / "styled-copy.docx"
        doc = Document()
        run = doc.add_paragraph().add_run("Old")
        run.bold = True
        doc.save(source)
        document_engine.copy_edit_document(str(source), str(output), {"Old": "New"})
        edited = Document(output)
        self.assertEqual(edited.paragraphs[0].runs[0].text, "New")
        self.assertTrue(edited.paragraphs[0].runs[0].bold)

    def test_create_and_read_docx_when_dependency_is_available(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx optional dependency is not installed")
        path = self.root / "sample.docx"
        document_engine.create_document(str(path), "First paragraph\nSecond paragraph")
        result = document_engine.read_document(str(path))
        self.assertEqual(result["paragraphs"], ["First paragraph", "Second paragraph"])

    def test_edit_creates_new_copy_and_preserves_source(self):
        source = self.root / "source.txt"
        output = self.root / "edited.txt"
        source.write_text("old value", encoding="utf-8")
        result = document_engine.copy_edit_document(str(source), str(output), {"old": "new"})
        self.assertTrue(result["edited_copy_created"])
        self.assertEqual(source.read_text(), "old value")
        self.assertEqual(output.read_text(), "new value")


if __name__ == "__main__":
    unittest.main()
