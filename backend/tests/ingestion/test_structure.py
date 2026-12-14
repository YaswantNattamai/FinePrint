from app.ingestion.extract import PageText
from app.ingestion.structure import heading_text, pages_to_blocks


def test_contract_heading_shapes():
    assert heading_text("4.2 Exclusions") == "4.2 Exclusions"
    assert heading_text("Section 5 - Termination") == "Section 5 - Termination"
    assert heading_text("ARTICLE IV") == "ARTICLE IV"
    assert heading_text("WHAT IS NOT COVERED") == "WHAT IS NOT COVERED"
    assert heading_text("## Your deposit") == "Your deposit"
    assert heading_text("**12. Pets**") == "12. Pets"


def test_sentences_and_list_items_are_not_headings():
    assert heading_text("1. You must pay rent on the first day of each month.") is None
    assert heading_text("The Tenant shall keep the premises clean and tidy,") is None
    assert (
        heading_text("This agreement is made between the landlord and the tenant named below")
        is None
    )
    assert heading_text("OK") is None
    assert heading_text("USA.") is None


def test_pages_to_blocks_rebuilds_paragraphs_and_tracks_sections_and_pages():
    page1 = PageText(
        page=1,
        text=(
            "RESIDENTIAL LEASE\n"
            "This lease is made between Oak Properties LLC and the tenant named\n"
            "below for the premises at 12 Oak Street.\n"
            "7. Security Deposit\n"
            "The tenant pays a deposit of $1,800. The landlord returns the deposit\n"
            "within 21 days after the tenant moves out, less lawful deduc-\n"
            "tions.\n"
            "1\n"
        ),
    )
    page2 = PageText(
        page=2, text="(a) Normal wear and tear is not deducted.\n(b) Unpaid rent may be deducted.\n"
    )
    blocks = pages_to_blocks([page1, page2])

    texts = [b.text for b in blocks]
    assert texts[0] == "RESIDENTIAL LEASE"
    assert texts[1].startswith("This lease is made between") and texts[1].endswith("12 Oak Street.")
    assert "deductions." in texts[3]  # hyphenated line break re-joined
    assert "1" not in texts  # page-number footer dropped
    assert [b.section for b in blocks[2:]] == ["7. Security Deposit"] * (len(blocks) - 2)
    assert blocks[-1].page == 2 and blocks[-1].text.startswith("(b) Unpaid rent")
    assert blocks[-2].text.startswith("(a) Normal wear")


def test_markdown_tables_from_ocr_stay_intact():
    page = PageText(
        page=1, text="## Fees\n| Fee | Amount |\n| Late fee | $50 |\nPaid monthly.", from_ocr=True
    )
    blocks = pages_to_blocks([page])
    assert blocks[0].text == "Fees"
    assert blocks[1].text == "| Fee | Amount |\n| Late fee | $50 |"
    assert blocks[2].text == "Paid monthly."
