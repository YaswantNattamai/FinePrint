import uuid

from app.assistant.agent import format_passage
from app.assistant.deps import DocumentAgentDeps, UserDocument
from tests.conftest import USER_ID, make_passage

LEASE = UserDocument("D1", uuid.UUID(int=1), "Apartment lease", "lease", 9)
POLICY = UserDocument("D2", uuid.UUID(int=2), "Phone insurance", "insurance", None)


def deps(*documents: UserDocument) -> DocumentAgentDeps:
    return DocumentAgentDeps(
        user_id=USER_ID,
        thread_id=uuid.uuid4(),
        retriever=None,
        documents=list(documents),  # type: ignore[arg-type]
    )


def test_document_labels_map_to_ids_case_insensitively():
    d = deps(LEASE, POLICY)
    assert d.document_ids_for(["d2"]) == [POLICY.id]
    assert d.document_ids_for(["D1", "D2"]) == [LEASE.id, POLICY.id]


def test_unknown_or_missing_labels_mean_search_everything():
    d = deps(LEASE)
    assert d.document_ids_for(None) is None
    assert d.document_ids_for([]) is None
    assert d.document_ids_for(["D9"]) is None


def test_overview_lists_documents_or_asks_for_an_upload():
    assert deps(LEASE, POLICY).documents_overview().splitlines() == [
        "- [D1] Apartment lease (lease, 9 pages)",
        "- [D2] Phone insurance (insurance)",
    ]
    assert "not uploaded any documents" in deps().documents_overview()


def test_passage_format_shows_label_title_section_page():
    assert format_passage("S3", make_passage(1)).splitlines()[0] == (
        "[S3] Apartment lease – 12 Oak Street | 7. Security Deposit | p. 3"
    )
