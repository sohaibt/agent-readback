import json
import time

from agent_readback import expect, readback
from agent_readback.receipt import hash_receipt


def seq_fetcher(*docs, delay=0.0):
    """Return each doc in turn, then keep returning the last one."""
    calls = []

    def fetch(url, headers):
        calls.append(url)
        if delay:
            time.sleep(delay)
        return docs[min(len(calls), len(docs)) - 1]

    fetch.calls = calls
    return fetch


HTTP = {"type": "http", "url": "https://api.example.test/msg/1"}


def test_verified_on_first_read(tmp_path):
    p = tmp_path / "out.txt"
    p.write_text("done")
    r = expect({"type": "file", "path": str(p)}, {"content": "done"}).check()
    assert r["outcome"] == "verified" and r["attempts"] == 1
    assert r["content_hash"] == hash_receipt(r)


def test_no_deadline_means_single_read_and_honest_mismatch():
    f = seq_fetcher({"status": "draft"})
    r = expect(HTTP, {"status": "sent"}, fetcher=f).check()
    assert r["outcome"] == "mismatch" and r["attempts"] == 1
    assert r["diff"] == [{"key": "status", "intended": "sent", "observed": "draft"}]


def test_retries_until_eventually_consistent():
    f = seq_fetcher({"status": "queued"}, {"status": "queued"}, {"status": "sent"})
    r = expect(HTTP, {"status": "sent"}, deadline=2, interval=0.01, fetcher=f).check()
    assert r["outcome"] == "verified" and r["attempts"] == 3


def test_deadline_hit_is_timeout_never_verified():
    f = seq_fetcher({"status": "queued"})
    r = expect(HTTP, {"status": "sent"}, deadline=0.05, interval=0.01, fetcher=f).check()
    assert r["outcome"] == "timeout" and r["last_outcome"] == "mismatch"
    assert r["attempts"] >= 2


def test_success_read_after_deadline_is_still_timeout():
    f = seq_fetcher({"status": "sent"}, delay=0.1)
    r = expect(HTTP, {"status": "sent"}, deadline=0.05, fetcher=f).check()
    assert r["outcome"] == "timeout" and r["last_outcome"] == "verified"


def test_read_error_is_unknown_with_error_text():
    def boom(url, headers):
        raise OSError("connection refused")

    r = expect(HTTP, {"status": "sent"}, fetcher=boom).check()
    assert r["outcome"] == "unknown" and "connection refused" in r["error"]


def test_bad_target_is_unknown_not_crash():
    r = expect({"type": "gmail"}, {"a": 1}).check()
    assert r["outcome"] == "unknown" and "gmail" in r["error"]


def test_receipts_appended_redacted_to_jsonl(tmp_path):
    log = tmp_path / "sub" / "receipts.jsonl"
    f = seq_fetcher({"to": "ann@example.com", "token": "abc"})
    target = {**HTTP, "headers": {"Authorization": "Bearer abcdefghijk"}}
    e = expect(target, {"to": "ann@example.com", "token": "abc"}, fetcher=f)
    e.check(log=log)
    e.check(log=str(log))
    lines = log.read_text().splitlines()
    assert len(lines) == 2
    text = "\n".join(lines)
    assert "ann@example.com" not in text and "abcdefghijk" not in text and '"abc"' not in text
    r = json.loads(lines[0])
    assert r["outcome"] == "verified"
    assert r["content_hash"] == hash_receipt(r)


def test_decorator_checks_after_tool_returns(tmp_path):
    @readback(lambda result, path, text: {"type": "file", "path": path},
              lambda result, path, text: {"content": text})
    def write_note(path, text):
        with open(path, "w") as fh:
            fh.write(text[:3])  # buggy tool: partial write, still reports success
        return "ok"

    p = str(tmp_path / "n.txt")
    assert write_note(p, "hello") == "ok"
    assert write_note.last_receipt["outcome"] == "mismatch"


def test_decorator_with_static_target_and_log(tmp_path):
    p = tmp_path / "flag"
    log = tmp_path / "r.jsonl"

    @readback({"type": "file", "path": str(p)}, {"exists": True}, log=log)
    def touch():
        p.write_text("")

    touch()
    assert touch.last_receipt["outcome"] == "verified"
    assert len(log.read_text().splitlines()) == 1
