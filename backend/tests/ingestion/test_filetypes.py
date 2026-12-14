from app.ingestion.filetypes import sniff


def test_sniffs_by_magic_bytes_not_extension():
    assert sniff(b"%PDF-1.7\n...", "lease.jpg") == "pdf"
    assert sniff(b"\x89PNG\r\n\x1a\n....", "x.pdf") == "png"
    assert sniff(b"\xff\xd8\xff\xe0....", "photo") == "jpeg"
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ", "p.webp") == "webp"


def test_text_only_with_text_extension_and_valid_utf8():
    assert sniff(b"Rent is due on the 1st.", "notes.txt") == "text"
    assert sniff(b"Rent is due", "notes.exe") is None
    assert sniff(b"\xff\xfe\x00bad", "notes.txt") is None


def test_rejects_unknown_formats():
    assert sniff(b"PK\x03\x04 docx zip", "contract.docx") is None
    assert sniff(b"<html>", "page.html") is None
