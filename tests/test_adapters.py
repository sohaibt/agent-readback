import hashlib
import io
import json
import sqlite3
from pathlib import Path
from unittest import mock

import pytest

from agent_readback.adapters import default_fetcher, read
from agent_readback.core import run_check


# ---- file ----

def test_file_exists_and_content(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("hello")
    intended, observed = read({"type": "file", "path": str(p)},
                              {"exists": True, "content": "hello"})
    assert intended == {"exists": True, "content": "hello"}
    assert observed == {"exists": True, "content": "hello"}


def test_file_sha256(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(b"\x00\x01")
    _, observed = read({"type": "file", "path": str(p)},
                       {"sha256": hashlib.sha256(b"\x00\x01").hexdigest()})
    assert observed["sha256"] == hashlib.sha256(b"\x00\x01").hexdigest()


def test_file_missing_reports_not_exists(tmp_path):
    _, observed = read({"type": "file", "path": str(tmp_path / "nope")},
                       {"exists": True, "content": "x"})
    assert observed == {"exists": False, "content": None}


def test_file_json_keys_are_flattened(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"a": {"b": 2}, "items": [10, 20]}))
    intended, observed = read({"type": "file", "path": str(p)},
                              {"json": {"a.b": 2, "items.1": 20, "zz": 1}})
    assert intended == {"json.a.b": 2, "json.items.1": 20, "json.zz": 1}
    assert observed == {"json.a.b": 2, "json.items.1": 20, "json.zz": None}


def test_file_bad_json_raises(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{not json")
    with pytest.raises(ValueError):
        read({"type": "file", "path": str(p)}, {"json": {"a": 1}})


# ---- sqlite ----

@pytest.fixture
def db(tmp_path):
    path = tmp_path / "app.db"
    con = sqlite3.connect(path)
    con.execute("create table users (id integer primary key, email text, plan text)")
    con.execute("insert into users values (5, 'a@b.co', 'pro')")
    con.commit()
    con.close()
    return str(path)


def test_sqlite_row_by_key(db):
    _, observed = read({"type": "sqlite", "db": db, "table": "users", "key": {"id": 5}},
                       {"plan": "pro", "exists": True})
    assert observed["plan"] == "pro" and observed["exists"] is True


def test_sqlite_missing_row(db):
    _, observed = read({"type": "sqlite", "db": db, "table": "users", "key": {"id": 6}},
                       {"plan": "pro", "exists": False})
    assert observed == {"plan": None, "exists": False}


def test_sqlite_does_not_create_missing_db(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(sqlite3.Error):
        read({"type": "sqlite", "db": str(path), "table": "t", "key": {"id": 1}}, {"a": 1})
    assert not path.exists()


def test_sqlite_rejects_bad_identifiers(db):
    with pytest.raises(ValueError):
        read({"type": "sqlite", "db": db, "table": "users; drop table users",
              "key": {"id": 5}}, {"plan": "pro"})
    with pytest.raises(ValueError):
        read({"type": "sqlite", "db": db, "table": "users", "key": {"id or 1=1": 5}},
             {"plan": "pro"})


# ---- http ----

def test_http_uses_injected_fetcher():
    calls = []

    def fetcher(url, headers):
        calls.append((url, headers))
        return {"data": {"status": "sent", "tags": ["a"]}}

    _, observed = read({"type": "http", "url": "https://x/api/1", "headers": {"X": "1"}},
                       {"data.status": "sent", "data.tags.0": "a"}, fetcher=fetcher)
    assert observed == {"data.status": "sent", "data.tags.0": "a"}
    assert calls == [("https://x/api/1", {"X": "1"})]


def test_http_rejects_non_http_scheme():
    with pytest.raises(ValueError):
        read({"type": "http", "url": "file:///etc/passwd"}, {"a": 1})


def test_unknown_target_type():
    with pytest.raises(ValueError):
        read({"type": "gmail"}, {"a": 1})


def test_exists_only_does_not_read_bytes(tmp_path, monkeypatch):
    p = tmp_path / "a.txt"
    p.write_text("hello")

    def boom(self):
        raise AssertionError("Path.read_bytes should not run for exists-only checks")

    monkeypatch.setattr(Path, "read_bytes", boom)
    _, observed = read({"type": "file", "path": str(p)}, {"exists": True})
    assert observed == {"exists": True}


def test_streaming_sha256_skips_read_bytes(tmp_path, monkeypatch):
    p = tmp_path / "big.bin"
    data = b"abcdefgh" * (20 * 1024)  # 160 KiB
    p.write_bytes(data)
    want = hashlib.sha256(data).hexdigest()

    def boom(self):
        raise AssertionError("Path.read_bytes should not run for sha256-only checks")

    monkeypatch.setattr(Path, "read_bytes", boom)
    _, observed = read({"type": "file", "path": str(p)}, {"sha256": want})
    assert observed["sha256"] == want


class _FakeResponse:
    def __init__(self, body):
        self._buf = io.BytesIO(body)

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_oversized_http_response_raises_cleanly():
    body = b"x" * (5 * 1024 * 1024 + 1)
    with mock.patch("urllib.request.urlopen", return_value=_FakeResponse(body)):
        with pytest.raises(ValueError, match="5 MiB"):
            default_fetcher("https://example.test/big", {})
        receipt = run_check({"type": "http", "url": "https://example.test/big"}, {"ok": True})
    assert receipt["outcome"] == "unknown"
    assert "xxxxx" not in (receipt.get("error") or "")
    assert body[:20].decode() not in (receipt.get("error") or "")


def test_non_json_http_response_raises_cleanly():
    secret = b"token=super-secret-value"
    with mock.patch("urllib.request.urlopen", return_value=_FakeResponse(secret)):
        with pytest.raises(ValueError, match="not valid JSON"):
            default_fetcher("https://example.test/plain", {})
        receipt = run_check({"type": "http", "url": "https://example.test/plain"}, {"ok": True})
    assert receipt["outcome"] == "unknown"
    assert "super-secret-value" not in (receipt.get("error") or "")
    assert "token=" not in (receipt.get("error") or "")
