import io

import pytest
from PIL import Image

from app.ingestion.extract import ExtractionError, extract_pages, pdf_page_count
from app.ingestion.ocr import MAX_SIDE_PX, prepare_image
from tests.ingestion.pdf_fixtures import photo, scanned_pdf, text_pdf

LEASE_PAGE_1 = "RESIDENTIAL LEASE\nThis lease is made between Oak Properties LLC and the tenant."
LEASE_PAGE_2 = "7. Security Deposit\nThe tenant pays a deposit of $1,800 before moving in."


class FakeTranscriber:
    def __init__(self, text: str = "## Scanned page\nTranscribed clause text from the image."):
        self.text, self.calls = text, 0

    async def __call__(self, image: bytes) -> str:
        self.calls += 1
        return self.text


async def test_text_pdf_uses_text_layer_page_by_page():
    ocr = FakeTranscriber()
    pages = await extract_pages(text_pdf([LEASE_PAGE_1, LEASE_PAGE_2]), "pdf", ocr)
    assert [p.page for p in pages] == [1, 2]
    assert "Oak Properties LLC" in pages[0].text
    assert "$1,800" in pages[1].text
    assert ocr.calls == 0 and not any(p.from_ocr for p in pages)


async def test_scanned_pdf_pages_are_transcribed():
    ocr = FakeTranscriber()
    pages = await extract_pages(scanned_pdf(pages=2), "pdf", ocr)
    assert ocr.calls == 2
    assert all(p.from_ocr for p in pages) and [p.page for p in pages] == [1, 2]


async def test_photo_is_transcribed_as_one_page():
    ocr = FakeTranscriber()
    pages = await extract_pages(photo(), "jpeg", ocr)
    assert len(pages) == 1 and pages[0].from_ocr and ocr.calls == 1


async def test_plain_text():
    pages = await extract_pages(b"Rent is $1,200 per month.", "text", FakeTranscriber())
    assert pages[0].text == "Rent is $1,200 per month."


async def test_unreadable_scan_raises_user_facing_error():
    with pytest.raises(ExtractionError, match="No readable text"):
        await extract_pages(scanned_pdf(), "pdf", FakeTranscriber(text=""))


def test_page_count_and_damaged_pdf():
    assert pdf_page_count(text_pdf(["a" * 50, "b" * 50, "c" * 50])) == 3
    with pytest.raises(ExtractionError, match="damaged"):
        pdf_page_count(b"%PDF-1.4\nthis is not really a pdf")


def test_prepare_image_downscales_and_reencodes_photos():
    out = prepare_image(photo(4000, 3000, "PNG"))
    with Image.open(io.BytesIO(out)) as img:
        assert img.format == "JPEG"
        assert max(img.size) == MAX_SIDE_PX
