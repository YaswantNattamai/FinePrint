import pytest

from app.grounding.registry import PassageRegistry
from app.grounding.validator import (
    GroundingError,
    extract_citation_labels,
    validate_answer,
)
from tests.conftest import make_passage


@pytest.fixture
def registry() -> PassageRegistry:
    reg = PassageRegistry()
    for n in (1, 2, 3):
        reg.register(make_passage(n))
    return reg


def test_registry_labels_are_stable_and_deduplicated():
    reg = PassageRegistry()
    assert reg.register(make_passage(1)) == "S1"
    assert reg.register(make_passage(2)) == "S2"
    assert reg.register(make_passage(1)) == "S1"
    assert len(reg) == 2


def test_extracts_single_and_grouped_labels_in_order():
    answer = "Revenue rose [S2]. Margins fell [S1, S3]. Again [S2]; also [S4; S5]."
    assert extract_citation_labels(answer) == ["S2", "S1", "S3", "S4", "S5"]


def test_tolerates_spaces_inside_brackets():
    assert extract_citation_labels("Pets allowed [ S1, S2 ]. Fee [ S3 ].") == ["S1", "S2", "S3"]


def test_ignores_non_label_brackets():
    assert extract_citation_labels("See [note 1] and [S] and [s1].") == []


def test_valid_answer_produces_citations(registry):
    result = validate_answer("Services grew [S1]. iPhone fell [S3].", registry)
    assert [c.label for c in result.citations] == ["S1", "S3"]
    assert result.citations[0].chunk_id == registry.chunk_id_for("S1")
    assert result.citations[0].page == "p. 3"
    assert result.citations[0].page_number == 3
    assert not result.insufficient_evidence


def test_citation_to_unretrieved_passage_is_rejected(registry):
    with pytest.raises(GroundingError, match="S9"):
        validate_answer("Revenue was $1 trillion [S9].", registry)


def test_uncited_claims_are_rejected(registry):
    with pytest.raises(GroundingError, match="without citing"):
        validate_answer("Apple's revenue grew strongly in 2024.", registry)


def test_explicit_refusal_without_citations_is_allowed(registry):
    result = validate_answer("I couldn't find this in your documents.", registry)
    assert result.insufficient_evidence
    assert result.citations == []


def test_refusal_phrase_matching_tolerates_case_and_line_breaks(registry):
    result = validate_answer("I COULDN\u2019T FIND THIS\nIN YOUR DOCUMENTS.", registry)
    assert result.insufficient_evidence


def test_partial_answer_with_citations_and_refusal(registry):
    result = validate_answer(
        "The deposit is $1,800 [S1]. I couldn't find this in your documents for pets.",
        registry,
    )
    assert result.insufficient_evidence and len(result.citations) == 1


def test_empty_answer_is_rejected(registry):
    with pytest.raises(GroundingError):
        validate_answer("   ", registry)


def test_citation_serialises_camel_case_for_frontend(registry):
    citation = validate_answer("x [S1]", registry).citations[0]
    payload = citation.model_dump(mode="json", by_alias=True)
    assert {
        "chunkId",
        "documentId",
        "documentTitle",
        "docType",
        "pageNumber",
        "excerpt",
    } <= payload.keys()
