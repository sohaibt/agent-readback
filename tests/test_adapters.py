import hashlib
import json
import sqlite3

import pytest

from agent_readback.adapters import read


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
