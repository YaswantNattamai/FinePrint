from app.ingestion.chunking import TARGET_CHARS, Block, chunk_blocks, split_oversized


def para(n: int, size: int = 600) -> str:
    return f"Paragraph {n}. " + ("word " * (size // 5))


def test_chunks_respect_target_size_and_cover_all_text():
    blocks = [Block(para(i), page=1 + i // 3, section="7. Deposit") for i in range(12)]
    chunks = chunk_blocks(blocks)
    assert len(chunks) > 1
    assert all(len(c.text) <= TARGET_CHARS + 400 for c in chunks)  # + overlap allowance
    joined = "\n".join(c.text for c in chunks)
    assert all(f"Paragraph {i}." in joined for i in range(12))
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_consecutive_chunks_overlap_within_a_section():
    blocks = [Block(para(i, 200), page=1, section="7. Deposit") for i in range(30)]
    chunks = chunk_blocks(blocks)
    assert chunks[1].text.startswith(chunks[0].text.split("\n\n")[-1])


def test_chunks_never_cross_sections():
    blocks = [
        Block("7. Deposit", 1, "7. Deposit"),
        Block(para(1), 1, "7. Deposit"),
        Block("8. Pets", 2, "8. Pets"),
        Block(para(2), 2, "8. Pets"),
    ]
    chunks = chunk_blocks(blocks)
    assert [c.section for c in chunks] == ["7. Deposit", "8. Pets"]
    assert "Paragraph 2" not in chunks[0].text


def test_page_range_spans_blocks():
    blocks = [Block(para(i, 500), page=10 + i, section="S") for i in range(3)]
    (chunk,) = chunk_blocks(blocks)
    assert (chunk.page_start, chunk.page_end) == (10, 12)


def test_split_oversized_text_by_sentences_and_tables_by_rows():
    text = " ".join(f"Sentence number {i} is here." for i in range(400))
    assert all(len(p) <= TARGET_CHARS for p in split_oversized(text))
    table = "\n".join(f"| row {i} | {'x' * 80} |" for i in range(100))
    pieces = split_oversized(table)
    assert len(pieces) > 1 and all(p.startswith("| row") for p in pieces)
