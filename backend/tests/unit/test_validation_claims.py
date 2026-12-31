from graph.nodes.validation_node import verify_claims_and_citations


def test_verify_claims_all_grounded():
    chunks = [
        {"content": "Q4 revenue grew by 24% year-over-year reaching $4.8 million in 2025."},
    ]
    answer = "Q4 revenue grew 24% to $4.8 million in 2025 [1]."
    report = verify_claims_and_citations(answer, chunks)

    assert report["score"] == 1.0
    assert report["unsupported_claims"] == []
    assert 1 in report["verified_indices"]
    assert report["invalid_citations"] == []


def test_verify_claims_flags_unsupported_numbers_and_invalid_citations():
    chunks = [
        {"content": "The system supports a pool size of 50 candidates and returns top 5."},
    ]
    answer = "The system uses 999 candidates and returns top 5 [1] [7]."
    report = verify_claims_and_citations(answer, chunks)

    assert "999" in report["unsupported_claims"]
    assert 7 in report["invalid_citations"]
    assert report["score"] < 1.0
