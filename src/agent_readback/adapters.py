"""Built-in adapters. Each returns (flat_intended, observed) for one target."""
import hashlib
import json
import re
import sqlite3
import urllib.request
from pathlib import Path

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_HASH_CHUNK = 64 * 1024
_HTTP_MAX = 5 * 1024 * 1024


def pluck(obj, path):
    """Follow a dotted path (dict keys, list indices); None when missing."""
    for part in path.split("."):
        if isinstance(obj, dict):
            obj = obj.get(part)
        elif isinstance(obj, list) and part.lstrip("-").isdigit() and -len(obj) <= int(part) < len(obj):
            obj = obj[int(part)]
        else:
            return None
    return obj


def read_file(target, intended, fetcher=None):
    path = Path(target["path"])
    flat = {k: v for k, v in intended.items() if k != "json"}
    flat.update({f"json.{k}": v for k, v in (intended.get("json") or {}).items()})
    exists = path.is_file()
    json_keys = [k for k in flat if k.startswith("json.")]
    need_bytes = exists and ("content" in flat or json_keys)
    data = path.read_bytes() if need_bytes else None
    observed = {}
    if "exists" in flat:
        observed["exists"] = exists
    if "content" in flat:
        observed["content"] = data.decode("utf-8", "replace") if exists else None
    if "sha256" in flat:
        if not exists:
            observed["sha256"] = None
        elif data is not None:
            observed["sha256"] = hashlib.sha256(data).hexdigest()
        else:
            digest = hashlib.sha256()
            with path.open("rb") as fh:
                while True:
                    chunk = fh.read(_HASH_CHUNK)
                    if not chunk:
                        break
                    digest.update(chunk)
            observed["sha256"] = digest.hexdigest()
    if json_keys:
        doc = json.loads(data) if exists else None  # JSONDecodeError is a ValueError
        for k in json_keys:
            observed[k] = pluck(doc, k[5:])
    return flat, observed


def _ident(name):
    if not isinstance(name, str) or not _IDENT.match(name):
        raise ValueError(f"invalid SQL identifier: {name!r}")
    return f'"{name}"'


def read_sqlite(target, intended, fetcher=None):
    key = target["key"]
    if not isinstance(key, dict) or not key:
        raise ValueError("sqlite target needs a non-empty 'key' object")
    table = _ident(target["table"])
    where = " AND ".join(f"{_ident(c)} = ?" for c in key)
    # read-only URI: a verifier must never create or change the database
    uri = Path(target["db"]).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        con.row_factory = sqlite3.Row
        row = con.execute(f"SELECT * FROM {table} WHERE {where} LIMIT 1",
                          list(key.values())).fetchone()
    finally:
        con.close()
    row = dict(row) if row is not None else None
    observed = {}
    for k in intended:
        observed[k] = (row is not None) if k == "exists" else (row or {}).get(k)
    return dict(intended), observed


def default_fetcher(url, headers):
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        chunks, total = [], 0
        while True:
            chunk = resp.read(_HASH_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > _HTTP_MAX:
                raise ValueError("HTTP response exceeds 5 MiB limit")
            chunks.append(chunk)
    try:
        return json.loads(b"".join(chunks))
    except json.JSONDecodeError:
        raise ValueError("HTTP response is not valid JSON")


def read_http(target, intended, fetcher=None):
    url = target["url"]
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise ValueError(f"http target needs an http(s) url, got {url!r}")
    doc = (fetcher or default_fetcher)(url, target.get("headers") or {})
    return dict(intended), {k: pluck(doc, k) for k in intended}


ADAPTERS = {"file": read_file, "sqlite": read_sqlite, "http": read_http}


def read(target, intended, fetcher=None):
    kind = target.get("type") if isinstance(target, dict) else None
    if kind not in ADAPTERS:
        raise ValueError(f"unknown target type {kind!r}; expected one of {sorted(ADAPTERS)}")
    return ADAPTERS[kind](target, intended, fetcher)
