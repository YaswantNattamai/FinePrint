"""Page text -> paragraph blocks with a section heading each.

PDF text layers come as lines with no paragraph markup, so paragraphs are rebuilt from layout
hints, and headings are recognised by the shapes contracts actually use:
"4.2 Exclusions", "Section 5 - Termination", "ARTICLE IV", "TERMINATION OF TENANCY",
or Markdown "## Heading" from OCR output.
"""

import re

from app.ingestion.chunking import Block
from app.ingestion.extract import PageText

MAX_HEADING_CHARS = 90
MAX_HEADING_WORDS = 12

_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+(.+)$")
_KEYWORD_HEADING = re.compile(
    r"^(section|article|clause|part|schedule|appendix|exhibit|annex)\s+[\w.\-]+", re.IGNORECASE
)
# "4.", "4.2", "12.3.1", "IV." followed by a capitalised title
_NUMBERED_HEADING = re.compile(r"^(\d+(\.\d+)*\.?|[IVXLC]+\.)\s+[A-Z(“\"]")
_LIST_ITEM = re.compile(r"^(•|[-*•▪●]|\(?[a-z0-9]{1,3}\)|[a-z]\.)\s+")
_SENTENCE_END = (".", ":", ";", "!", "?")
_PAGE_FOOTER = re.compile(r"^(page\s+)?\d+(\s+of\s+\d+)?$", re.IGNORECASE)


def heading_text(line: str) -> str | None:
    """Return the heading text if `line` is a heading, else None."""
    s = line.strip()
    if md := _MARKDOWN_HEADING.match(s):
        return md.group(1).strip(" *#")
    s = s.strip("*").strip()
    if not 3 <= len(s) <= MAX_HEADING_CHARS or len(s.split()) > MAX_HEADING_WORDS:
        return None
    if s.endswith((",", ";")):
        return None
    if _KEYWORD_HEADING.match(s):
        return s
    if _NUMBERED_HEADING.match(s) and not s.endswith("."):
        return s
    letters = [c for c in s if c.isalpha()]
    if len(letters) >= 4 and all(c.isupper() for c in letters) and not s.endswith("."):
        return s  # "TERMINATION", "WHAT IS NOT COVERED"
    return None


def _paragraphs(lines: list[str]) -> list[str]:
    """Join wrapped lines into paragraphs using blank lines, list markers and short lines."""
    paragraphs: list[str] = []
    current: list[str] = []
    widest = max((len(line) for line in lines), default=0)

    def flush() -> None:
        if current:
            paragraphs.append(" ".join(current).strip())
            current.clear()

    for raw in lines:
        line = raw.strip()
        if not line:
            flush()
            continue
        if line.startswith("|"):  # Markdown table row from OCR: keep rows on their own lines
            if current and not current[-1].startswith("|"):
                flush()
            current.append(line + "\n")
            continue
        if current and (_LIST_ITEM.match(line) or current[-1].startswith("|")):
            flush()
        if current and current[-1].endswith("-") and not current[-1].endswith(" -"):
            current[-1] = current[-1][:-1] + line  # re-join a hyphenated word
            continue
        current.append(line)
        # A short line that ends a sentence usually ends the paragraph.
        if line.endswith(_SENTENCE_END) and len(line) < 0.7 * widest:
            flush()
    flush()
    return [p.replace("\n ", "\n").strip() for p in paragraphs if p.strip()]


def pages_to_blocks(pages: list[PageText]) -> list[Block]:
    blocks: list[Block] = []
    section: str | None = None
    for page in pages:
        lines: list[str] = []
        for line in page.text.splitlines():
            if _PAGE_FOOTER.match(line.strip()):
                continue
            if heading := heading_text(line):
                # Headings become their own block and start a new section.
                for paragraph in _paragraphs(lines):
                    blocks.append(Block(text=paragraph, page=page.page, section=section))
                lines = []
                section = heading
                blocks.append(Block(text=heading, page=page.page, section=section))
                continue
            lines.append(line)
        for paragraph in _paragraphs(lines):
            blocks.append(Block(text=paragraph, page=page.page, section=section))
    return blocks
