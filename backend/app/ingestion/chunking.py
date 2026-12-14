"""Section-aware chunking of document blocks.

- Blocks (paragraphs / tables) are packed into chunks up to TARGET_CHARS.
- A chunk never crosses a heading boundary, so every chunk has one section label.
- Neighbouring chunks in a section share a small overlap so a sentence split across the
  boundary is still retrievable from either side.
- Oversized blocks (huge tables, run-on paragraphs) are split by rows / sentences.
"""

import re
from dataclasses import dataclass

TARGET_CHARS = 2000  # ~500 tokens: contract clauses are short; smaller chunks cite precisely
OVERLAP_CHARS = 300
MIN_CHUNK_CHARS = 200

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"“])")


@dataclass
class Block:
    text: str
    page: int
    section: str | None


@dataclass
class Chunk:
    index: int
    section: str | None
    page_start: int
    page_end: int
    text: str

    @property
    def token_count(self) -> int:
        return estimate_tokens(self.text)


def estimate_tokens(text: str) -> int:
    """~4 chars per token for English. Only used for metadata/budgeting, not hard limits."""
    return max(1, len(text) // 4)


def split_oversized(text: str, limit: int = TARGET_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    is_table = text.startswith("|")
    units = text.split("\n") if is_table else _SENTENCE_RE.split(text)
    joiner = "\n" if is_table else " "
    pieces, current = [], ""
    for unit in units:
        while len(unit) > limit:  # a single giant unit: hard-wrap it
            pieces.append(unit[:limit])
            unit = unit[limit:]
        candidate = f"{current}{joiner}{unit}" if current else unit
        if len(candidate) > limit and current:
            pieces.append(current)
            current = unit
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _tail_overlap(texts: list[str]) -> list[str]:
    """Trailing blocks totalling at most OVERLAP_CHARS (whole blocks only)."""
    kept: list[str] = []
    total = 0
    for text in reversed(texts):
        if total + len(text) > OVERLAP_CHARS:
            break
        kept.insert(0, text)
        total += len(text)
    return kept


def chunk_blocks(blocks: list[Block]) -> list[Chunk]:
    chunks: list[Chunk] = []
    texts: list[str] = []
    pages: list[int] = []
    section: str | None = None
    fresh = 0  # blocks added since the last flush (overlap blocks don't count)

    def flush(keep_overlap: bool) -> None:
        nonlocal texts, pages, fresh
        if fresh and texts:
            body = "\n\n".join(texts)
            if len(body) >= MIN_CHUNK_CHARS or not chunks or chunks[-1].section != section:
                chunks.append(Chunk(len(chunks), section, min(pages), max(pages), body))
            else:  # tiny tail: fold only the new blocks into the previous chunk
                prev = chunks[-1]
                prev.text += "\n\n" + "\n\n".join(texts[-fresh:])
                prev.page_end = max(prev.page_end, max(pages))
        if keep_overlap:
            overlap = _tail_overlap(texts)
            texts, pages = overlap, pages[len(pages) - len(overlap) :] if overlap else []
        else:
            texts, pages = [], []
        fresh = 0

    for block in blocks:
        if block.section != section:
            flush(keep_overlap=False)
            section = block.section
        for piece in split_oversized(block.text):
            if texts and sum(len(t) for t in texts) + len(piece) > TARGET_CHARS:
                flush(keep_overlap=True)
            texts.append(piece)
            pages.append(block.page)
            fresh += 1
    flush(keep_overlap=False)
    return chunks
