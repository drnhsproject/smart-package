#!/usr/bin/env python3
"""The copies of scope-trace.py must be byte-identical. Standard library only.

  python3 -I evals/test-scope-trace.py

Exit 0: all pass. Exit 1: at least one failure.
"""
import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "skills"
SOURCE = "smart-implement"
NAME = "scope-trace.py"
FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name} {detail}")


def differing(source, copies):
    """The copies that are missing or not byte-identical to the source."""
    want = source.read_bytes()
    return [c for c in copies if not c.is_file() or c.read_bytes() != want]


def main():
    source = SKILLS / SOURCE / "scripts" / NAME
    copies = [p for p in sorted(SKILLS.glob(f"*/scripts/{NAME}")) if p != source]
    check("smart-fix carries a copy", SKILLS / "smart-fix" / "scripts" / NAME in copies, str(copies))
    bad = differing(source, copies)
    check("every copy is identical", not bad, ", ".join(str(p) for p in bad))
    with tempfile.TemporaryDirectory() as d:
        same, changed = Path(d) / "same.py", Path(d) / "changed.py"
        same.write_bytes(source.read_bytes())
        changed.write_bytes(source.read_bytes() + b"\n")
        check("an identical copy passes", differing(source, [same]) == [])
        check("a copy changed by one byte fails", differing(source, [same, changed]) == [changed])
        check("a missing copy fails", differing(source, [Path(d) / "no.py"]) == [Path(d) / "no.py"])
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all scope-trace tests passed")


if __name__ == "__main__":
    main()
