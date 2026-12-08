from tools.retrieval import retrieve


def test_handbook_evidence():
    chunks = retrieve("How many days of paid annual leave do employees receive?")
    assert chunks[0].source == "employee-handbook.md"
    assert chunks[0].chunk_id.startswith("employee-handbook.md#")
    assert "18 days" in chunks[0].text
    assert chunks[0].relevance > 0


def test_missing_or_irrelevant_documents(tmp_path):
    assert retrieve("paid annual leave", tmp_path / "missing") == []
    (tmp_path / "unrelated.txt").write_text("Tomatoes grow well in sunshine.", encoding="utf-8")
    (tmp_path / "readme.csv").write_text("paid annual leave", encoding="utf-8")
    assert retrieve("paid annual leave", tmp_path) == []


def test_supported_document_types_and_chunking(tmp_path):
    (tmp_path / "manual.txt").write_text("alpha " * 120 + "specific evidence here", encoding="utf-8")
    (tmp_path / "guide.md").write_text("# Guide\n\nspecific reference", encoding="utf-8")
    chunks = retrieve("specific evidence", tmp_path, limit=2)
    assert [chunk.chunk_id for chunk in chunks] == ["manual.txt#2", "guide.md#2"]
