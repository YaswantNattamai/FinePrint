"""Turn an uploaded file into per-page text.

- Text PDFs: pypdf's text layer, page by page (page numbers come for free).
- Scanned PDF pages (no text layer) and photos: transcribed by a vision model (see ocr.py).
- Plain text: one "page".
"""

import io
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.ingestion.filetypes import FileKind, is_image

# A page with less extractable text than this is treated as a scan.
MIN_TEXT_CHARS_PER_PAGE = 40

# (image bytes) -> transcribed Markdown
TranscribeFn = Callable[[bytes], Awaitable[str]]


class ExtractionError(Exception):
    """The file can't be read. The message is shown to the user."""


@dataclass
class PageText:
    page: int  # 1-based
    text: str
    from_ocr: bool = False


def open_pdf(data: bytes) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ExtractionError("This PDF is password-protected. Remove the password and retry.")
        _ = len(reader.pages)
    except PdfReadError as exc:
        raise ExtractionError("This PDF looks damaged and can't be read.") from exc
    return reader


def pdf_page_count(data: bytes) -> int:
    return len(open_pdf(data).pages)


def _largest_image(page) -> bytes | None:  # noqa: ANN001  (pypdf PageObject)
    try:
        images = list(page.images)
    except Exception:  # noqa: BLE001  — malformed image streams shouldn't kill the document
        return None
    if not images:
        return None
    return max(images, key=lambda img: len(img.data)).data


async def extract_pages(data: bytes, kind: FileKind, transcribe: TranscribeFn) -> list[PageText]:
    if kind == "text":
        return [PageText(page=1, text=data.decode("utf-8"))]
    if is_image(kind):
        return [PageText(page=1, text=await transcribe(data), from_ocr=True)]

    pages: list[PageText] = []
    for number, page in enumerate(open_pdf(data).pages, start=1):
        text = (page.extract_text() or "").strip()
        if len(text) >= MIN_TEXT_CHARS_PER_PAGE:
            pages.append(PageText(page=number, text=text))
            continue
        image = _largest_image(page)
        if image is not None:
            pages.append(PageText(page=number, text=await transcribe(image), from_ocr=True))
        elif text:
            pages.append(PageText(page=number, text=text))

    if not any(p.text.strip() for p in pages):
        raise ExtractionError("No readable text found. Try a clearer scan or photo.")
    return pages
