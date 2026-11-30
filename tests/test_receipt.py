import json

from agent_readback.receipt import (
    OUTCOMES, SCHEMA_VERSION, compare, hash_receipt, make_receipt,
)


def test_outcomes_are_the_five_honest_ones():
    assert OUTCOMES == ("verified", "mismatch", "partial", "unknown", "timeout")


def test_compare_all_match_is_verified():
    diff, outcome = compare({"a": 1, "b": "x"}, {"a": 1, "b": "x", "c": 9})
    assert diff == [] and outcome == "verified"


def test_compare_none_match_is_mismatch():
    diff, outcome = compare({"a": 1}, {"a": 2})
    assert outcome == "mismatch"
    assert diff == [{"key": "a", "intended": 1, "observed": 2}]


def test_compare_some_match_is_partial():
    diff, outcome = compare({"a": 1, "b": 2}, {"a": 1, "b": 3})
    assert outcome == "partial"
    assert [d["key"] for d in diff] == ["b"]


def test_compare_missing_key_is_reported_as_none():
    diff, outcome = compare({"a": 1}, {})
    assert outcome == "mismatch" and diff[0]["observed"] is None


def test_compare_empty_intended_is_unknown():
    # nothing to check is not evidence of success
    assert compare({}, {"a": 1})[1] == "unknown"


def test_make_receipt_has_schema_and_valid_hash():
    r = make_receipt(
        target={"type": "file", "path": "x"}, intended={"exists": True},
        observed={"exists": True}, diff=[], outcome="verified",
        started="2026-12-01T00:00:00Z", finished="2026-12-01T00:00:01Z", attempts=1,
    )
    assert r["schema"] == "agent-readback/receipt" and r["version"] == SCHEMA_VERSION
    assert r["outcome"] == "verified" and r["attempts"] == 1
    assert r["content_hash"] == hash_receipt(r)
    assert len(r["content_hash"]) == 64
    json.dumps(r)  # serialisable


def test_hash_changes_when_receipt_is_edited():
    r = make_receipt({"type": "file"}, {"a": 1}, {"a": 1}, [], "verified", "s", "f", 1)
    r["outcome"] = "mismatch"
    assert hash_receipt(r) != r["content_hash"]


def test_make_receipt_rejects_unknown_outcome():
    import pytest
    with pytest.raises(ValueError):
        make_receipt({}, {}, {}, [], "ok", "s", "f", 1)
