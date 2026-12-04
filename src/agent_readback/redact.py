"""Redact secrets and personal data before a receipt is written."""
import re

SECRET_KEY = re.compile(
    r"(?i)(passw|secret|token|api[_-]?key|authorization|cookie|private[_-]?key"
    r"|access[_-]?key|session[_-]?id|credential|signature)"
)
_RULES = [
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "[SECRET]"),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"), "[SECRET]"),  # JWT
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "[SECRET]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "[SECRET]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[SECRET]"),
    (re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"), "[SECRET]"),
    # lookbehind: start only at the run's first char, else long word runs cost O(n^2)
    (re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[EMAIL]"),
    (re.compile(r"\+\d[\d\s().-]{7,}\d"), "[PHONE]"),
    (re.compile(r"(?<!\d)\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)"), "[PHONE]"),
]
MASK = "[REDACTED]"
_QUERY = re.compile(r"([?&;])([^=&#\s]+)=([^&#\s]*)")
_QUERY_SECRET = re.compile(r"(?i)^(key|sig|code)$")


def _query_param(m):
    name = m.group(2)
    if SECRET_KEY.search(name) or _QUERY_SECRET.match(name):
        return f"{m.group(1)}{name}={MASK}"
    return m.group(0)


def redact_text(s):
    s = _QUERY.sub(_query_param, s)
    for pattern, repl in _RULES:
        s = pattern.sub(repl, s)
    return s


def redact(obj):
    """Return a redacted copy of obj (str, dict, list or scalar)."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, dict):
        # diff entries name the field in "key"; mask both sides if it is secret
        secret_entry = isinstance(obj.get("key"), str) and SECRET_KEY.search(obj["key"])
        out = {}
        for k, v in obj.items():
            if (isinstance(k, str) and SECRET_KEY.search(k)) or (
                    secret_entry and k in ("intended", "observed")):
                out[k] = MASK
            else:
                out[k] = redact(v)
        return out
    return obj
