"""Unified content-input boundary for V7.

Textbook/lesson material enters through one interface.  The parser returns a
normalized ``MaterialDocument``; text is extracted when a standard library
parser exists, and video/audio/image files keep their original path and are
marked as pending multimodal analysis rather than being silently treated as
empty text.
"""

from __future__ import annotations

import csv
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


SUPPORTED_EXTENSIONS = {
    ".txt": "text",
    ".md": "text",
    ".json": "structured_text",
    ".jsonl": "structured_records",
    ".csv": "structured_records",
    ".docx": "word_text",
    ".pptx": "presentation_text",
    ".pdf": "pdf_text",
    ".mp4": "video",
    ".mov": "video",
    ".mkv": "video",
    ".mp3": "audio",
    ".wav": "audio",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
}


@dataclass
class MaterialDocument:
    source_path: str
    kind: str
    text: str = ""
    pages: List[Dict[str, Any]] = field(default_factory=list)
    segments: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    pending_modalities: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_path": self.source_path,
            "kind": self.kind,
            "text_chars": len(self.text),
            "pages": self.pages,
            "segments": self.segments,
            "metadata": self.metadata,
            "warnings": self.warnings,
            "pending_modalities": self.pending_modalities,
        }


def _docx_text(path: Path) -> str:
    try:
        import docx
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("python-docx is required to read .docx") from exc
    document = docx.Document(str(path))
    parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.append("\t".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def _docx_segments(path: Path) -> List[Dict[str, Any]]:
    try:
        import docx
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("python-docx is required to read .docx") from exc
    document = docx.Document(str(path))
    segments: List[Dict[str, Any]] = []
    for index, paragraph in enumerate(document.paragraphs):
        if paragraph.text.strip():
            segments.append({
                "index": len(segments),
                "locator": f"word/paragraph/{index + 1}",
                "paragraph": index + 1,
                "style": str(getattr(paragraph.style, "name", "") or ""),
                "text": paragraph.text.strip(),
            })
    for table_index, table in enumerate(document.tables, start=1):
        for row_index, row in enumerate(table.rows, start=1):
            text = "\t".join(cell.text.strip() for cell in row.cells)
            if text.strip():
                segments.append({
                    "index": len(segments),
                    "locator": f"word/table/{table_index}/row/{row_index}",
                    "table": table_index,
                    "row": row_index,
                    "text": text,
                })
    return segments


def _pptx_text(path: Path) -> str:
    try:
        from pptx import Presentation
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("python-pptx is required to read .pptx") from exc
    presentation = Presentation(str(path))
    parts: List[str] = []
    for number, slide in enumerate(presentation.slides, start=1):
        lines = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                lines.append(shape.text.strip())
        parts.append("【第%d页】\n%s" % (number, "\n".join(lines)))
    return "\n\n".join(parts)


def _pptx_segments(path: Path) -> List[Dict[str, Any]]:
    try:
        from pptx import Presentation
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("python-pptx is required to read .pptx") from exc
    presentation = Presentation(str(path))
    segments = []
    for number, slide in enumerate(presentation.slides, start=1):
        lines = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                lines.append(shape.text.strip())
        if lines:
            segments.append({
                "index": len(segments),
                "locator": f"slide:{number}",
                "slide": number,
                "text": "\n".join(lines),
            })
    return segments


def _pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("pypdf is required to read .pdf") from exc
    reader = PdfReader(str(path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(pages)


def _pdf_segments(path: Path) -> List[Dict[str, Any]]:
    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("pypdf is required to read .pdf") from exc
    reader = PdfReader(str(path))
    segments = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            segments.append({
                "index": len(segments),
                "locator": f"page:{number}",
                "page": number,
                "text": text.strip(),
            })
    return segments


def _extract_text(path: Path, kind: str) -> str:
    if kind == "text":
        return path.read_text(encoding="utf-8-sig", errors="replace")
    if kind == "word_text":
        return _docx_text(path)
    if kind == "presentation_text":
        return _pptx_text(path)
    if kind == "pdf_text":
        return _pdf_text(path)
    if kind == "structured_text":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return json.dumps(data, ensure_ascii=False, indent=1)
    if kind == "structured_records":
        rows: List[str] = []
        if path.suffix.lower() == ".jsonl":
            with path.open("r", encoding="utf-8-sig") as handle:
                for line in handle:
                    if line.strip():
                        rows.append(json.dumps(json.loads(line), ensure_ascii=False))
        else:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    rows.append(json.dumps(row, ensure_ascii=False))
        return "\n".join(rows)
    return ""


class ContentIngestor:
    """Read a file/folder and produce normalized material documents."""

    def inspect(self, path: Path) -> MaterialDocument:
        path = Path(path).expanduser().resolve()
        suffix = path.suffix.lower()
        kind = SUPPORTED_EXTENSIONS.get(suffix, "unsupported")
        metadata = {
            "name": path.name,
            "size": path.stat().st_size if path.exists() else None,
            "extension": suffix,
        }
        if kind == "unsupported":
            return MaterialDocument(
                source_path=str(path),
                kind=kind,
                metadata=metadata,
                warnings=["不支持的文件类型：" + suffix],
            )
        if kind in ("video", "audio", "image"):
            return MaterialDocument(
                source_path=str(path),
                kind=kind,
                metadata=metadata,
                pending_modalities=[kind],
                warnings=["多模态文件已登记，等待后续视觉/语音解析器"],
            )
        if kind == "pdf_text":
            segments = _pdf_segments(path)
            text = "\n\n".join(item["text"] for item in segments)
        elif kind == "presentation_text":
            segments = _pptx_segments(path)
            text = "\n\n".join(
                "【第%d页】\n%s" % (item["slide"], item["text"])
                for item in segments
            )
        elif kind == "word_text":
            segments = _docx_segments(path)
            text = "\n".join(item["text"] for item in segments)
        else:
            text = _extract_text(path, kind)
            segments = [{
                "index": 0,
                "locator": "document",
                "text": text,
            }] if text.strip() else []
        pages = (
            [
                {"page": item["page"], "text": item["text"]}
                for item in segments
                if "page" in item
            ]
            if kind == "pdf_text"
            else []
        )
        if len(text.strip()) < 40:
            warnings = ["文本内容过少，可能是扫描件或图片型教材"]
            pending = ["image"] if kind == "pdf_text" else []
        else:
            warnings = []
            pending = []
        return MaterialDocument(
            source_path=str(path),
            kind=kind,
            text=text,
            pages=pages,
            segments=segments,
            metadata=metadata,
            warnings=warnings,
            pending_modalities=pending,
        )

    def inspect_many(self, paths: List[Path]) -> List[MaterialDocument]:
        documents: List[MaterialDocument] = []
        for path in paths:
            path = Path(path)
            if path.is_dir():
                for child in sorted(path.rglob("*")):
                    if child.is_file() and child.suffix.lower() in SUPPORTED_EXTENSIONS:
                        documents.append(self.inspect(child))
            elif path.is_file():
                documents.append(self.inspect(path))
        return documents
