"""Readback loop, receipt log, expect().check() and the @readback decorator."""
import functools
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .adapters import read
from .receipt import compare, make_receipt
from .redact import redact


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def run_check(target, intended, deadline=0, interval=0.25, fetcher=None, log=None):
    """Read the target until it matches or the deadline (seconds) passes.

    deadline=0 means one read. A read that ends after the deadline gives
    "timeout", even if it matched: late success is not evidence.
    """
    started, t0, attempts = _now(), time.monotonic(), 0
    while True:
        attempts += 1
        error = None
        try:
            flat, observed = read(target, intended, fetcher)
            diff, outcome = compare(flat, observed)
        except Exception as e:  # any read failure is an honest "unknown"
            observed, diff, outcome = {}, [], "unknown"
            error = f"{type(e).__name__}: {e}"
        remaining = deadline - (time.monotonic() - t0) if deadline else None
        if remaining is not None and remaining < 0:
            final, last = "timeout", outcome
            break
        if outcome == "verified" or remaining is None:
            final, last = outcome, None
            break
        if remaining == 0:
            final, last = "timeout", outcome
            break
        time.sleep(min(interval, remaining))
    receipt = make_receipt(
        target=redact(target), intended=redact(intended), observed=redact(observed),
        diff=redact(diff), outcome=final, started=started, finished=_now(),
        attempts=attempts, error=redact(error) if error else None, last_outcome=last,
    )
    if log:
        append(log, receipt)
    return receipt


def append(log, receipt):
    path = Path(log)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt, ensure_ascii=False, default=str) + "\n")


class Expectation:
    def __init__(self, target, intended, **opts):
        self.target, self.intended, self.opts = target, intended, opts

    def check(self, log=None):
        opts = dict(self.opts)
        if log is not None:
            opts["log"] = log
        return run_check(self.target, self.intended, **opts)


def expect(target, intended, deadline=0, interval=0.25, fetcher=None, log=None):
    """Declare what should now be true at target; call .check() to verify."""
    return Expectation(target, intended, deadline=deadline, interval=interval,
                       fetcher=fetcher, log=log)


def readback(target, intended, **opts):
    """Decorate a tool function; verify the target after it returns.

    target/intended may be dicts or callables taking (result, *args, **kwargs).
    The tool's own return value is unchanged; the receipt is on .last_receipt.
    """
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            result = fn(*args, **kwargs)
            t = target(result, *args, **kwargs) if callable(target) else target
            i = intended(result, *args, **kwargs) if callable(intended) else intended
            wrapper.last_receipt = run_check(t, i, **opts)
            return result
        wrapper.last_receipt = None
        return wrapper
    return deco
