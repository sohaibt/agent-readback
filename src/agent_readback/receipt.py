"""Receipt schema: one JSON object per check, versioned and hashed."""
import hashlib
import json

SCHEMA = "agent-readback/receipt"
SCHEMA_VERSION = 1
OUTCOMES = ("verified", "mismatch", "partial", "unknown", "timeout")


def compare(intended, observed):
    """Return (diff, outcome) for intended vs observed key/value pairs."""
    if not intended:
        return [], "unknown"
    diff = [
        {"key": k, "intended": v, "observed": observed.get(k)}
        for k, v in intended.items()
        if observed.get(k) != v
    ]
    if not diff:
        return diff, "verified"
    return diff, "mismatch" if len(diff) == len(intended) else "partial"


def hash_receipt(receipt):
    """sha256 of the canonical JSON of the receipt without its own hash."""
    body = {k: v for k, v in receipt.items() if k != "content_hash"}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def make_receipt(target, intended, observed, diff, outcome, started, finished,
                 attempts, error=None, last_outcome=None):
    if outcome not in OUTCOMES:
        raise ValueError(f"unknown outcome {outcome!r}")
    r = {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "outcome": outcome,
        "target": target,
        "intended": intended,
        "observed": observed,
        "diff": diff,
        "started_at": started,
        "finished_at": finished,
        "attempts": attempts,
    }
    if error is not None:
        r["error"] = error
    if last_outcome is not None:
        r["last_outcome"] = last_outcome
    r["content_hash"] = hash_receipt(r)
    return r
