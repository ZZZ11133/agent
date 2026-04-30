from __future__ import annotations

import base64
import csv
from io import BytesIO, StringIO
from pathlib import Path
from typing import Iterable

from fastapi import HTTPException, UploadFile

from app.config import get_settings
from app.models import AssetKind, UploadedAsset
from app.utils import compact_whitespace


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
SPREADSHEET_EXTENSIONS = {".csv", ".tsv", ".xlsx"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def guess_kind(filename: str, mime_type: str = "") -> AssetKind:
    suffix = Path(filename).suffix.lower()
    if mime_type.startswith("image/") or suffix in IMAGE_EXTENSIONS:
        return AssetKind.image
    if suffix in SPREADSHEET_EXTENSIONS:
        return AssetKind.spreadsheet
    if suffix in DOCUMENT_EXTENSIONS:
        return AssetKind.document if suffix not in {".txt", ".md"} else AssetKind.text
    return AssetKind.unknown


async def parse_upload(file: UploadFile) -> UploadedAsset:
    settings = get_settings()
    raw = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"{file.filename} exceeds {settings.max_upload_mb} MB upload limit",
        )

    filename = file.filename or "uploaded-file"
    mime_type = file.content_type or ""
    kind = guess_kind(filename, mime_type)
    suffix = Path(filename).suffix.lower()

    metadata = {"bytes": len(raw)}
    extracted_text = ""

    if kind == AssetKind.image:
        metadata.update(_image_metadata(raw, mime_type))
    elif suffix in {".csv", ".tsv"}:
        extracted_text = _parse_delimited(raw, delimiter="\t" if suffix == ".tsv" else ",")
    elif suffix == ".xlsx":
        extracted_text = _parse_xlsx(raw)
    elif suffix == ".pdf":
        extracted_text = _parse_pdf(raw)
    elif suffix == ".docx":
        extracted_text = _parse_docx(raw)
    elif suffix in {".txt", ".md"} or kind == AssetKind.unknown:
        extracted_text = _decode_text(raw)

    return UploadedAsset(
        filename=filename,
        mime_type=mime_type,
        kind=kind,
        extracted_text=compact_whitespace(extracted_text),
        metadata=metadata,
    )


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return ""


def _parse_delimited(raw: bytes, delimiter: str) -> str:
    text = _decode_text(raw)
    rows = csv.reader(StringIO(text), delimiter=delimiter)
    lines: list[str] = []
    for index, row in enumerate(rows):
        if index >= 80:
            break
        values = [compact_whitespace(cell) for cell in row if compact_whitespace(cell)]
        if values:
            lines.append(" | ".join(values))
    return "\n".join(lines)


def _parse_xlsx(raw: bytes) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError:
        return ""

    workbook = load_workbook(BytesIO(raw), data_only=True, read_only=True)
    lines: list[str] = []
    for sheet in workbook.worksheets[:4]:
        lines.append(f"Sheet: {sheet.title}")
        for row_index, row in enumerate(sheet.iter_rows(values_only=True)):
            if row_index >= 60:
                break
            values = [compact_whitespace(str(cell)) for cell in row if cell is not None]
            if values:
                lines.append(" | ".join(values))
    return "\n".join(lines)


def _parse_pdf(raw: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""

    reader = PdfReader(BytesIO(raw))
    pages: list[str] = []
    for page in reader.pages[:8]:
        pages.append(page.extract_text() or "")
    return "\n".join(pages)


def _parse_docx(raw: bytes) -> str:
    try:
        from docx import Document
    except ImportError:
        return ""

    document = Document(BytesIO(raw))
    parts: list[str] = []
    parts.extend(paragraph.text for paragraph in document.paragraphs)
    for table in document.tables[:6]:
        for row in table.rows[:80]:
            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if values:
                parts.append(" | ".join(values))
    return "\n".join(parts)


def _image_metadata(raw: bytes, mime_type: str) -> dict[str, object]:
    metadata: dict[str, object] = {}
    try:
        from PIL import Image

        image = Image.open(BytesIO(raw))
        metadata["width"] = image.width
        metadata["height"] = image.height
        metadata["format"] = image.format
    except Exception:
        pass

    if mime_type:
        encoded = base64.b64encode(raw).decode("ascii")
        metadata["data_url"] = f"data:{mime_type};base64,{encoded}"
    return metadata


def merge_asset_text(assets: Iterable[UploadedAsset], notes: str = "") -> str:
    sections = [notes.strip()] if notes.strip() else []
    for asset in assets:
        if asset.extracted_text:
            sections.append(f"[{asset.filename}]\n{asset.extracted_text}")
        elif asset.kind == AssetKind.image:
            size = ""
            if asset.metadata.get("width") and asset.metadata.get("height"):
                size = f" {asset.metadata['width']}x{asset.metadata['height']}"
            sections.append(f"[{asset.filename}] image{size}")
    return "\n\n".join(sections)
