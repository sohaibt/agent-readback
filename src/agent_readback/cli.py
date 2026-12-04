"""agent-readback CLI: check a spec file, or show a receipts log.

Exit codes: 0 all verified, 1 any mismatch/partial/timeout, 2 unknown or bad input.
"""
import argparse
import json
import sys
from collections import Counter

from .core import run_check

FAIL = {"mismatch", "partial", "timeout"}


def exit_code(outcomes):
    outcomes = set(outcomes)
    if not outcomes:  # nothing checked is not a pass
        return 2
    if outcomes & FAIL:
        return 1
    return 0 if outcomes <= {"verified"} else 2


def load_spec(path):
    with open(path, encoding="utf-8") as fh:
        spec = json.load(fh)
    checks = spec.get("checks", [spec]) if isinstance(spec, dict) else spec
    if not isinstance(checks, list) or not checks:
        raise ValueError("spec must be a check object, a list, or {\"checks\": [...]}")
    for i, c in enumerate(checks):
        if not (isinstance(c, dict) and isinstance(c.get("target"), dict)
                and isinstance(c.get("intended"), dict)):
            raise ValueError(f"check {i}: needs 'target' and 'intended' objects")
        for opt in ("deadline", "interval"):
            v = c.get(opt, 0)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
                raise ValueError(f"check {i}: {opt!r} must be a number of seconds >= 0")
    return checks


def describe(target):
    kind = target.get("type", "?")
    if kind == "sqlite":
        return f"sqlite {target.get('db')}:{target.get('table')} {json.dumps(target.get('key'))}"
    return f"{kind} {target.get('path') or target.get('url') or ''}".strip()


def cmd_check(args):
    try:
        checks = load_spec(args.spec)
    except (OSError, ValueError) as e:
        print(f"agent-readback: bad spec {args.spec}: {e}", file=sys.stderr)
        return 2
    outcomes = []
    for c in checks:
        r = run_check(c["target"], c["intended"], deadline=c.get("deadline", 0),
                      interval=c.get("interval", 0.25), log=args.log)
        outcomes.append(r["outcome"])
        extra = f" ({len(r['diff'])} diff)" if r["diff"] else ""
        extra += f" error: {r['error']}" if r.get("error") else ""
        print(f"{r['outcome']:<9} {describe(r['target'])}{extra}")
    return exit_code(outcomes)


def cmd_show(args):
    try:
        lines = open(args.receipts, encoding="utf-8").read().splitlines()
    except OSError as e:
        print(f"agent-readback: {e}", file=sys.stderr)
        return 2
    rows, outcomes = [], []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            rows.append((r["finished_at"], r["outcome"], str(len(r.get("diff", []))),
                         describe(r["target"])))
            outcomes.append(r["outcome"])
        except (ValueError, KeyError, TypeError, AttributeError):
            print(f"agent-readback: invalid receipt on line {n}", file=sys.stderr)
            outcomes.append("unknown")
    header = ("FINISHED", "OUTCOME", "DIFF", "TARGET")
    widths = [max(len(x) for x in col) for col in zip(header, *rows)]
    for row in [header, *rows]:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip())
    counts = Counter(outcomes)
    print("\n" + ", ".join(f"{counts[o]} {o}" for o in sorted(counts)))
    return exit_code(outcomes)


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent-readback",
                                description="Verify what an AI agent actually changed.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="run the checks in a JSON spec file")
    c.add_argument("spec")
    c.add_argument("--log", default="receipts.jsonl",
                   help="JSONL file to append receipts to (default: receipts.jsonl)")
    c.set_defaults(func=cmd_check)
    s = sub.add_parser("show", help="summarise a receipts JSONL file")
    s.add_argument("receipts")
    s.set_defaults(func=cmd_show)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
