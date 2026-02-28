from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import re

try:
    import chardet
except ImportError:
    chardet = None

try:
    from PyPDF2 import PdfReader
except ImportError:
        PdfReader = None

try:
    import docx
except ImportError:
    docx = None

def _file_metadata(file_path: Path) -> Dict:
    stat = file_path.stat()
    return {
        "name": file_path.name,
        "path": str(file_path.resolve()),
        "size": stat.st_size,
        "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        "extension": file_path.suffix.lower(),
    }

def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()

    if chardet is not None:
        detected = chardet.detect(raw)
        encoding = detected.get("encoding") or "utf-8"
        try:
            return raw.decode(encoding, errors="ignore")
        except Exception:
            return raw.decode("utf-8", errors="ignore")

    return raw.decode("utf-8", errors="ignore")

def read_file(filepath: str) -> Dict:
    """Read PDF/TXT/DOCX file content and return structured response."""
    path = Path(filepath)

    try:
        if not path.exists() or not path.is_file():
            return {
                "status": "error",
                "message": f"File not found: {filepath}",
                "content": "",
                "metadata": {"path": str(path)},
            }

        ext = path.suffix.lower()

        if ext == ".txt":
            content = _read_text_file(path)
        elif ext == ".pdf":
            if PdfReader is None:
                return {
                    "status": "error",
                    "message": "PDF parser is not installed. Install pypdf.",
                    "content": "",
                    "metadata": _file_metadata(path),
                }
            reader = PdfReader(str(path))
            content = "\n".join((page.extract_text() or "") for page in reader.pages)
        elif ext == ".docx":
            if docx is None:
                return {
                    "status": "error",
                    "message": "python-docx is not installed.",
                    "content": "",
                    "metadata": _file_metadata(path),
                }
            document = docx.Document(str(path))
            content = "\n".join(p.text for p in document.paragraphs)
        else:
            return {
                "status": "error",
                "message": f"Unsupported file type: {ext}",
                "content": "",
                "metadata": _file_metadata(path),
            }

        return {
            "status": "success",
            "message": "File read successfully",
            "content": content,
            "metadata": _file_metadata(path),
        }
    except Exception as exc:
        return {
            "status": "error",
            "message": f"Error reading file {filepath}: {exc}",
            "content": "",
            "metadata": {"path": str(path)},
        }

def list_files(directory: str, extension: Optional[str] = None) -> List[Dict]:
    """List files in a directory with optional extension filter and metadata."""
    path = Path(directory)

    try:
        if not path.exists() or not path.is_dir():
            return []

        normalized_ext = None
        if extension:
            normalized_ext = extension.lower()
            if not normalized_ext.startswith("."):
                normalized_ext = f".{normalized_ext}"

        files: List[Dict] = []
        for file in path.iterdir():
            if not file.is_file():
                continue
            if normalized_ext and file.suffix.lower() != normalized_ext:
                continue

            meta = _file_metadata(file)
            files.append(
                {
                    "name": meta["name"],
                    "path": meta["path"],
                    "size": meta["size"],
                    "modified": meta["modified"],
                    "extension": meta["extension"],
                }
            )

        return files
    except Exception:
        return []


def write_file(filepath: str, content: str) -> Dict:
    """Write content to file and create parent directories if needed."""
    path = Path(filepath)

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return {
            "status": "success",
            "message": f"File written: {filepath}",
            "metadata": _file_metadata(path),
        }
    except Exception as exc:
        return {
            "status": "error",
            "message": f"Error writing file {filepath}: {exc}",
            "metadata": {"path": str(path)},
        }


def search_in_file(filepath: str, keyword: str) -> Dict:
    """Case-insensitive keyword search with surrounding context snippets."""
    if not keyword:
        return {
            "status": "error",
            "message": "Keyword cannot be empty",
            "file_path": filepath,
            "keyword": keyword,
            "matches": [],
            "total_matches": 0,
        }

    file_result = read_file(filepath)
    if file_result.get("status") != "success":
        return {
            "status": "error",
            "message": file_result.get("message", "Unable to read file"),
            "file_path": filepath,
            "keyword": keyword,
            "matches": [],
            "total_matches": 0,
        }

    content = file_result.get("content", "")
    matches = []
    context_window = 60

    for match in re.finditer(re.escape(keyword), content, flags=re.IGNORECASE):
        start, end = match.span()
        left = max(0, start - context_window)
        right = min(len(content), end + context_window)

        matches.append(
            {
                "match": content[start:end],
                "start": start,
                "end": end,
                "context": content[left:right].strip(),
            }
        )

    return {
        "status": "success",
        "file_path": filepath,
        "keyword": keyword,
        "total_matches": len(matches),
        "matches": matches,
    }
