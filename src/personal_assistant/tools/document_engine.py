"""Document readers and new-output writers. Editing always writes to a new path."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024


def _path(raw: str, *, exists: bool = True) -> Path:
    from .filesystem import _safe_path
    return _safe_path(raw, must_exist=exists)


def _check_size(path: Path) -> None:
    if path.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("حجم المستند يتجاوز 20MB.")


def read_document(path: str) -> dict[str, Any]:
    target = _path(path)
    if not target.is_file():
        raise ValueError("المسار ليس ملفاً.")
    _check_size(target)
    ext = target.suffix.lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("قراءة PDF تتطلب تثبيت document-engine.") from exc
        reader = PdfReader(str(target))
        pages = [(page.extract_text() or "") for page in reader.pages]
        return {"path": str(target), "format": "pdf", "pages": pages, "page_count": len(pages)}
    if ext == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError("قراءة Word تتطلب تثبيت document-engine.") from exc
        doc = Document(str(target))
        paragraphs = [p.text for p in doc.paragraphs]
        tables = [[[cell.text for cell in row.cells] for row in table.rows] for table in doc.tables]
        return {"path": str(target), "format": "docx", "paragraphs": paragraphs, "tables": tables}
    if ext in {".xlsx", ".xlsm"}:
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise RuntimeError("قراءة Excel تتطلب تثبيت document-engine.") from exc
        book = load_workbook(target, read_only=True, data_only=True)
        sheets = {ws.title: [list(row) for row in ws.iter_rows(values_only=True)] for ws in book.worksheets}
        book.close()
        return {"path": str(target), "format": ext[1:], "sheets": sheets}
    if ext == ".pptx":
        try:
            from pptx import Presentation
        except ImportError as exc:
            raise RuntimeError("قراءة PowerPoint تتطلب تثبيت document-engine.") from exc
        deck = Presentation(str(target))
        slides = []
        for slide in deck.slides:
            slides.append([shape.text for shape in slide.shapes if getattr(shape, "has_text_frame", False)])
        return {"path": str(target), "format": "pptx", "slides": slides, "slide_count": len(slides)}
    if ext in {".txt", ".md", ".json", ".csv", ".yaml", ".yml"}:
        from .filesystem import read_text
        item = read_text(str(target))
        if ext == ".json":
            item["parsed"] = json.loads(item["content"])
        item["format"] = ext[1:]
        return item
    raise ValueError("صيغة المستند غير مدعومة.")


def create_document(path: str, content: Any) -> dict[str, Any]:
    target = _path(path, exists=False)
    ext = target.suffix.lower()
    target.parent.mkdir(parents=True, exist_ok=True)
    if ext in {".txt", ".md", ".json", ".csv"}:
        if ext == ".json":
            serialized = json.dumps(content, ensure_ascii=False, indent=2)
        elif isinstance(content, str):
            serialized = content
        else:
            raise ValueError("هذا النوع يتطلب محتوى نصياً.")
        with target.open("x", encoding="utf-8") as handle:
            handle.write(serialized)
        return {"created": True, "path": str(target), "format": ext[1:]}
    if ext == ".pdf":
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.units import mm
        except ImportError as exc:
            raise RuntimeError("إنشاء PDF يتطلب تثبيت document-engine.") from exc
        if not isinstance(content, str):
            raise ValueError("محتوى PDF يجب أن يكون نصاً.")
        from xml.sax.saxutils import escape
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        styles = getSampleStyleSheet()
        body_style = styles["BodyText"]
        if any("\u0600" <= char <= "\u06ff" for char in content):
            try:
                import arabic_reshaper
                from bidi.algorithm import get_display
            except ImportError as exc:
                raise RuntimeError("دعم العربية في PDF يتطلب arabic-reshaper وpython-bidi.") from exc
            candidates = [
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"),
                Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
            ]
            font_path = next((font for font in candidates if font.exists()), None)
            if font_path is None:
                raise RuntimeError("لم أعثر على خط عربي مناسب لإنشاء PDF على هذا الجهاز.")
            if "DeyaaArabic" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("DeyaaArabic", str(font_path)))
            body_style.fontName = "DeyaaArabic"
        doc = SimpleDocTemplate(str(target), pagesize=A4, rightMargin=18*mm, leftMargin=18*mm)
        story = []
        for line in content.splitlines():
            rendered = line
            if any("\u0600" <= char <= "\u06ff" for char in line):
                rendered = get_display(arabic_reshaper.reshape(line))
            story.append(Paragraph(escape(rendered) or " ", body_style))
            story.append(Spacer(1, 3))
        doc.build(story)
        return {"created": True, "path": str(target), "format": "pdf"}
    if ext == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError("إنشاء Word يتطلب تثبيت document-engine.") from exc
        if not isinstance(content, str):
            raise ValueError("محتوى Word يجب أن يكون نصياً.")
        doc = Document()
        for line in content.splitlines():
            doc.add_paragraph(line)
        doc.save(str(target))
        return {"created": True, "path": str(target), "format": "docx"}
    if ext in {".xlsx", ".xlsm"}:
        try:
            from openpyxl import Workbook
        except ImportError as exc:
            raise RuntimeError("إنشاء Excel يتطلب تثبيت document-engine.") from exc
        if not isinstance(content, (list, dict)):
            raise ValueError("محتوى Excel يجب أن يكون صفوفاً أو كائناً من أسماء الأوراق والصفوف.")
        book = Workbook()
        if isinstance(content, dict):
            first = True
            for title, rows in content.items():
                ws = book.active if first else book.create_sheet()
                ws.title = str(title)[:31]
                first = False
                for row in rows:
                    ws.append(list(row))
        else:
            ws = book.active
            for row in content:
                ws.append(list(row))
        book.save(str(target))
        return {"created": True, "path": str(target), "format": ext[1:]}
    if ext == ".pptx":
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
        except ImportError as exc:
            raise RuntimeError("إنشاء PowerPoint يتطلب تثبيت document-engine.") from exc
        if not isinstance(content, list) or not all(isinstance(x, str) for x in content):
            raise ValueError("محتوى PowerPoint يجب أن يكون قائمة بعناوين الشرائح.")
        deck = Presentation()
        for title in content:
            slide = deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text = title
        deck.save(str(target))
        return {"created": True, "path": str(target), "format": "pptx"}
    raise ValueError("صيغة الإنشاء غير مدعومة.")


def copy_edit_document(source_path: str, output_path: str, replacements: dict[str, str]) -> dict[str, Any]:
    """Apply text replacements to a copy; source is never modified and output must not exist."""
    source = _path(source_path)
    output = _path(output_path, exists=False)
    if source.suffix.lower() != output.suffix.lower():
        raise ValueError("يجب أن يحتفظ الملف الناتج بنفس الامتداد.")
    if not isinstance(replacements, dict) or not replacements or len(replacements) > 100:
        raise ValueError("قائمة التعديلات غير صالحة.")
    if any(not isinstance(k, str) or not k or not isinstance(v, str) for k, v in replacements.items()):
        raise ValueError("كل استبدال يجب أن يحتوي نصاً قديماً وجديداً.")
    ext = source.suffix.lower()
    if ext in {".txt", ".md", ".json", ".csv"}:
        from .filesystem import read_text
        text = read_text(str(source))["content"]
        for old, new in replacements.items():
            text = text.replace(old, new)
        with output.open("x", encoding="utf-8") as handle:
            handle.write(text)
    elif ext == ".docx":
        from docx import Document
        doc = Document(str(source))
        def replace_paragraph_runs(paragraph):
            # Replacing within individual runs retains the run formatting.
            for run in paragraph.runs:
                for old, new in replacements.items():
                    if old in run.text:
                        run.text = run.text.replace(old, new)
        for paragraph in doc.paragraphs:
            replace_paragraph_runs(paragraph)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        replace_paragraph_runs(paragraph)
        doc.save(str(output))
    elif ext in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook
        book = load_workbook(source)
        for ws in book.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str):
                        for old, new in replacements.items():
                            cell.value = cell.value.replace(old, new)
        book.save(str(output))
    elif ext == ".pptx":
        from pptx import Presentation
        deck = Presentation(str(source))
        for slide in deck.slides:
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    for paragraph in shape.text_frame.paragraphs:
                        for run in paragraph.runs:
                            for old, new in replacements.items():
                                run.text = run.text.replace(old, new)
        deck.save(str(output))
    else:
        raise ValueError("التعديل النصي غير مدعوم لهذه الصيغة حالياً.")
    return {"edited_copy_created": True, "source": str(source), "output": str(output)}



def edit_pdf_pages(source_path: str, output_path: str, remove_pages: list[int]) -> dict[str, Any]:
    """Remove selected zero-based pages into a new PDF; original remains untouched."""
    from pypdf import PdfReader, PdfWriter
    source = _path(source_path)
    output = _path(output_path, exists=False)
    if source.suffix.lower() != ".pdf" or output.suffix.lower() != ".pdf":
        raise ValueError("المصدر والنتيجة يجب أن يكونا PDF.")
    if not isinstance(remove_pages, list) or not remove_pages:
        raise ValueError("حدد صفحات للحذف من النسخة الناتجة.")
    reader = PdfReader(str(source))
    indexes = set()
    for index in remove_pages:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(reader.pages):
            raise ValueError("رقم صفحة غير صالح.")
        indexes.add(index)
    if len(indexes) >= len(reader.pages):
        raise ValueError("لا يمكن أن تكون النسخة الناتجة بلا صفحات.")
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index not in indexes:
            writer.add_page(page)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle:
        writer.write(handle)
    return {"edited_copy_created": True, "source": str(source), "output": str(output),
            "removed_pages": sorted(indexes), "remaining_pages": len(writer.pages)}
