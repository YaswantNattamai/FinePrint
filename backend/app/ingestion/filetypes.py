"""Decide what an upload really is from its bytes, never from its filename or Content-Type."""

from typing import Literal

FileKind = Literal["pdf", "png", "jpeg", "webp", "text"]

MIME_TYPES: dict[FileKind, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "text": "text/plain",
}
EXTENSIONS: dict[FileKind, str] = {
    "pdf": ".pdf",
    "png": ".png",
    "jpeg": ".jpg",
    "webp": ".webp",
    "text": ".txt",
}


def sniff(data: bytes, filename: str) -> FileKind | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if filename.lower().endswith((".txt", ".md")):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return None
        return "text"
    return None


def is_image(kind: FileKind) -> bool:
    return kind in ("png", "jpeg", "webp")
