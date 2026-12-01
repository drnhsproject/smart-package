#!/usr/bin/env python3
"""Tests for skills/smart-qa/scripts/check-qa.py.  python3 -I evals/test-check-qa.py"""
import importlib.util
import sys
from pathlib import Path

p = Path(__file__).resolve().parent.parent / "skills/smart-qa/scripts/check-qa.py"
s = importlib.util.spec_from_file_location("check_qa", p)
m = importlib.util.module_from_spec(s)
s.loader.exec_module(m)

GOOD = """# QA: X
## Findings
### QA-1 · HIGH · security
Where: src/a.ts:10, src/b.ts:44 · Root cause: path not contained
Reproduction: curl x · Expected / Actual: 403 / 200
Evidence: status 200
Fix steps: 1. src/a.ts:10 use resolve+contain 2. src/b.ts:44 same
Tests: tests/a.test.ts "rejects ../" plus one valid path
Scope: 2 of 3 files
Status: OPEN

## Checks not run
"""
fails = []


def expect(name, text, want):
    got = m.check(text)
    if bool(got) != want:
        fails.append(f"{name}: {got}")


expect("good", GOOD, False)
expect("no fix steps", GOOD.replace("Fix steps:", "Fix:"), True)
expect("no root cause", GOOD.replace("Root cause:", "Cause:"), True)
expect("old one-line fix", GOOD.replace("Fix steps: 1.", "Suggested fix: 1.").replace("Tests:", "T:"), True)
expect("where without line", GOOD.replace("src/a.ts:10, src/b.ts:44", "src/a.ts"), True)
expect("no findings section", "# QA\n", True)
expect("bad heading", GOOD.replace("HIGH", "SEVERE"), True)
expect("empty field", GOOD.replace("Scope: 2 of 3 files", "Scope:"), True)

print("\n".join(fails) or "OK all check-qa tests passed")
sys.exit(1 if fails else 0)
