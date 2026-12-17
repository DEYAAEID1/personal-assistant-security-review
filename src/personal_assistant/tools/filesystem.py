"""Bounded local file-system operations. Mutations are new-file-only by design."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

MAX_READ_BYTES = 2 * 1024 * 1024
MAX_SEARCH_RESULTS = 200
TEXT_EXTENSIONS = {".txt", ".md", ".json", ".yaml", ".yml", ".toml", ".ini", ".csv", ".py", ".js", ".ts", ".html", ".css", ".sql", ".log"}


def allowed_roots() -> list[Path]:
    raw = os.getenv("ASSISTANT_FILE_ROOTS", str(Path.home()))
    roots = []
    for item in raw.split(os.pathsep):
        if item.strip():
            path = Path(item).expanduser().resolve()
            if path.exists() and path.is_dir():
                roots.append(path)
    return roots


def _safe_path(raw: str, *, must_exist: bool = True) -> Path:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 2048:
        raise ValueError("مسار الملف غير صالح.")
    path = Path(raw).expanduser()
    # Resolve existing parents as well, preventing symlink traversal outside roots.
    resolved = path.resolve(strict=must_exist)
    roots = allowed_roots()
    if not any(resolved == root or root in resolved.parents for root in roots):
        raise PermissionError("المسار خارج مجلدات الوصول المسموح بها.")
    return resolved


def list_directory(path: str, *, limit: int = 200) -> dict[str, Any]:
    target = _safe_path(path)
    if not target.is_dir():
        raise ValueError("المسار ليس مجلداً.")
    limit = max(1, min(int(limit), 500))
    items = []
    with os.scandir(target) as entries:
        for entry in sorted(entries, key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.casefold()))[:limit]:
            try:
                st = entry.stat(follow_symlinks=False)
                items.append({"name": entry.name, "type": "directory" if entry.is_dir(follow_symlinks=False) else "file",
                              "size_bytes": st.st_size if entry.is_file(follow_symlinks=False) else None})
            except OSError:
                items.append({"name": entry.name, "type": "unknown"})
    return {"path": str(target), "items": items, "count": len(items), "limit": limit}


def file_info(path: str) -> dict[str, Any]:
    target = _safe_path(path)
    st = target.stat()
    return {"path": str(target), "name": target.name, "is_file": target.is_file(),
            "is_directory": target.is_dir(), "size_bytes": st.st_size,
            "suffix": target.suffix.lower(), "modified_ns": st.st_mtime_ns}


def search_files(path: str, query: str, *, limit: int = 50) -> dict[str, Any]:
    root = _safe_path(path)
    if not root.is_dir():
        raise ValueError("مسار البحث يجب أن يكون مجلداً.")
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("عبارة البحث غير صالحة.")
    limit = max(1, min(int(limit), MAX_SEARCH_RESULTS))
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(current) / d).is_symlink()]
        for name in dirs + files:
            if query.casefold() in name.casefold():
                found.append(str(Path(current) / name))
                if len(found) >= limit:
                    return {"root": str(root), "query": query, "matches": found, "truncated": True}
    return {"root": str(root), "query": query, "matches": found, "truncated": False}


def read_text(path: str, *, max_bytes: int = MAX_READ_BYTES) -> dict[str, Any]:
    target = _safe_path(path)
    if not target.is_file() or target.suffix.lower() not in TEXT_EXTENSIONS:
        raise ValueError("هذا النوع غير مدعوم كملف نصي.")
    size = target.stat().st_size
    if size > min(max_bytes, MAX_READ_BYTES):
        raise ValueError("الملف أكبر من حد القراءة؛ استخدم قراءة مجزأة لاحقاً.")
    data = target.read_text(encoding="utf-8")
    return {"path": str(target), "content": data, "characters": len(data), "encoding": "utf-8"}


def create_text(path: str, content: str) -> dict[str, Any]:
    target = _safe_path(path, must_exist=False)
    if target.suffix.lower() not in TEXT_EXTENSIONS:
        raise ValueError("امتداد الملف غير مدعوم.")
    if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_READ_BYTES:
        raise ValueError("محتوى الملف غير صالح أو كبير جداً.")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive create: never overwrite an existing file.
    with target.open("x", encoding="utf-8", newline="") as handle:
        handle.write(content)
    return {"created": True, "path": str(target), "bytes": target.stat().st_size}


def create_directory(path: str) -> dict[str, Any]:
    target = _safe_path(path, must_exist=False)
    target.mkdir(parents=True, exist_ok=False)
    return {"created": True, "path": str(target), "type": "directory"}


def move_rename(source_path: str, output_path: str) -> dict[str, Any]:
    """Move or rename a file/directory without replacing an existing destination."""
    source = _safe_path(source_path)
    output = _safe_path(output_path, must_exist=False)
    if source == output or source in output.parents:
        raise ValueError("لا يمكن نقل المسار إلى نفسه أو إلى مجلد داخله.")
    if output.exists():
        raise FileExistsError("الوجهة موجودة مسبقاً؛ لن يتم استبدالها.")
    output.parent.mkdir(parents=True, exist_ok=True)
    source.rename(output)
    return {"moved": True, "source": str(source), "output": str(output)}


def copy_file(source_path: str, output_path: str) -> dict[str, Any]:
    import shutil
    source = _safe_path(source_path)
    output = _safe_path(output_path, must_exist=False)
    if not source.is_file():
        raise ValueError("المصدر يجب أن يكون ملفاً.")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive destination reservation prevents accidental overwrite.
    with output.open("xb") as handle:
        pass
    try:
        shutil.copy2(source, output)
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return {"copied": True, "source": str(source), "output": str(output), "bytes": output.stat().st_size}
