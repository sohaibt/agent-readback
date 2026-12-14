# agent-readback

[![PyPI](https://img.shields.io/pypi/v/agent-readback)](https://pypi.org/project/agent-readback/)

Your agent said "done". Was it?

`agent-readback` is a small Python library and CLI. After an AI agent changes something, it reads the target again and writes a receipt saying whether the change really happened. It works with local files, SQLite rows and HTTP JSON endpoints.

Every check ends with one of five outcomes:

| Outcome    | Meaning |
|------------|---------|
| `verified` | Every intended value was read back. |
| `mismatch` | None of the intended values match. |
| `partial`  | Some match, some don't. |
| `unknown`  | The target could not be read (error, bad target), or there was nothing to check. |
| `timeout`  | The deadline passed before a matching read. A match read *after* the deadline is still `timeout`. |

## Install

```bash
pip install agent-readback
```

Python 3.9+, no dependencies.

## Usage

### Python

```python
from agent_readback import expect, readback

# One check, right after the agent acts
receipt = expect(
    {"type": "sqlite", "db": "app.db", "table": "users", "key": {"id": 5}},
    {"plan": "pro"},
    deadline=5, interval=0.5,          # retry for eventually consistent targets
    log="receipts.jsonl",              # append the (redacted) receipt
).check()
print(receipt["outcome"])

# Wrap a tool so it is always verified after it returns
@readback(
    target=lambda result, path, text: {"type": "file", "path": path},
    intended=lambda result, path, text: {"content": text},
    log="receipts.jsonl",
)
def write_note(path, text):
    ...

write_note("notes/today.md", "ship it")
write_note.last_receipt["outcome"]     # the tool's own return value is unchanged
```

For HTTP targets you can pass `fetcher=callable(url, headers) -> parsed JSON` (for tests, auth or a custom client). The default uses `urllib` with a 10 s timeout.

### Targets and intended values

| Target | Fields | Intended keys |
|--------|--------|---------------|
| `{"type": "file", "path": ...}` | | `exists`, `content`, `sha256`, `json` (an object of dotted paths, e.g. `{"a.b": 1, "items.0": "x"}`) |
| `{"type": "sqlite", "db": ..., "table": ..., "key": {"id": 5}}` | opened read-only, never created | column names, plus `exists` |
| `{"type": "http", "url": ..., "headers": {...}}` | GET, JSON body | dotted paths into the body |

A missing key and a JSON `null` both read back as `None`.

### CLI

```bash
agent-readback check spec.json [--log receipts.jsonl]
agent-readback show receipts.jsonl
```

A spec is one check object, a list of checks, or `{"checks": [...]}`. Each check has `target`, `intended`, and optionally `deadline` and `interval` (seconds). See [examples/spec.json](examples/spec.json). Relative paths are resolved from the current directory.

Exit codes, for CI: `0` all verified, `1` any mismatch, partial or timeout, `2` unknown only, or bad input.

### Receipts

Each receipt is one JSON line:

```json
{"schema": "agent-readback/receipt", "version": 1, "outcome": "partial",
 "target": {...}, "intended": {...}, "observed": {...},
 "diff": [{"key": "plan", "intended": "pro", "observed": "free"}],
 "started_at": "...Z", "finished_at": "...Z", "attempts": 3,
 "last_outcome": "...", "error": "...", "content_hash": "<sha256>"}
```

Before a receipt is written, values under secret-like keys (`password`, `token`, `api_key`, `Authorization`, ...) become `[REDACTED]`, and emails, phone numbers and common token formats in strings become `[EMAIL]`, `[PHONE]` or `[SECRET]`. The outcome is worked out before redaction. `content_hash` is the sha256 of the receipt's canonical JSON without the hash, so you can tell when a receipt was edited later.

## How it is different

- **It checks the target, not the claim.** Receipt and signing tools record what the agent *said* it did. agent-readback reads the file, row or record again.
- **Honest outcomes.** `partial`, `unknown` and `timeout` are first-class. A timeout is never counted as success.
- **Local and framework-neutral.** Standard library only. Nothing leaves your machine except the HTTP GET you ask for.
- Traces (Langfuse, Braintrust) show what was attempted; agent-readback shows what is true now.

## License

MIT
