#!/usr/bin/env python3
"""Tests for skills/smart-qa/scripts/check-qa.py.  python3 -I evals/test-check-qa.py"""
import importlib.util
import sys
import time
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

# AC-9: a field whose value is on the following lines
LISTED = GOOD.replace("Fix steps: 1. src/a.ts:10 use resolve+contain 2. src/b.ts:44 same",
                      "Fix steps:\n1. src/a.ts:10 use resolve+contain\n2. src/b.ts:44 same")
expect("fix steps as a list below the label", LISTED, False)
expect("where as a list below the label",
       GOOD.replace("Where: src/a.ts:10, src/b.ts:44 · Root cause: path not contained",
                    "Where:\n- src/a.ts:10\n- src/b.ts:44\nRoot cause: path not contained"), False)
expect("where list without a line number",
       GOOD.replace("Where: src/a.ts:10, src/b.ts:44 · Root cause: path not contained",
                    "Where:\n- src/a.ts\nRoot cause: path not contained"), True)
# AC-10: no findings
for word in ("", "None.", "none", "No findings.", "- None."):
    expect(f"no findings: {word!r}", f"# QA\n## Findings\n{word}\n\n## Checks not run\n", False)
expect("prose that is not a none sentence", "# QA\n## Findings\nsee below\n## Checks not run\n", True)
expect("none sentence and then a broken finding", "## Findings\nNone.\n### QA-1 broken\n", True)
# AC-11: an empty field directly followed by the next one
for label, text in (("empty fix steps", GOOD.replace("Fix steps: 1. src/a.ts:10 use resolve+contain 2. src/b.ts:44 same", "Fix steps:")),
                    ("empty root cause on the shared line", GOOD.replace("Root cause: path not contained", "Root cause:"))):
    got = m.check(text)
    name = "Fix steps" if "fix" in label else "Root cause"
    if got != [f"QA-1: missing `{name}:`"]:
        fails.append(f"{label}: {got}")
# a label printed inside a fenced evidence block is evidence, not a field
expect("labels inside a fence",
       GOOD.replace("Evidence: status 200", "Evidence:\n```\nStatus: 200\nScope:\n### not a finding\n## not a section\n```"), False)
expect("a field that exists only inside a fence",
       GOOD.replace("Scope: 2 of 3 files", "```\nScope: 2 of 3 files\n```"), True)

expect("inline triple backticks at the start of a line are not a fence",
       GOOD.replace("Evidence: status 200", "Evidence:\n```a b``` printed"), False)

# R-3: content that is not a value does not fill a field
for label, old, new in (
        ("status before a separator", "Status: OPEN", "Status:\n---"),
        ("tests before another label", 'Tests: tests/a.test.ts "rejects ../" plus one valid path', "Tests:\nNotes: none"),
        ("tests before a bold label", 'Tests: tests/a.test.ts "rejects ../" plus one valid path', "Tests:\n**Impact:** high"),
        ("fix steps before a heading", "Fix steps: 1. src/a.ts:10 use resolve+contain 2. src/b.ts:44 same", "Fix steps:\n#### Notes"),
        ("empty fence", "Evidence: status 200", "Evidence:\n```\n```"),
        ("punctuation only", "Scope: 2 of 3 files", "Scope: -"),
        ("a time is not a location", "Where: src/a.ts:10, src/b.ts:44 · Root cause: path not contained",
         "Where: a.py\nseen at 10:30\nRoot cause: path not contained")):
    expect(f"R-3 {label}", GOOD.replace(old, new), True)
expect("R-3 output labels inside evidence are a value", GOOD.replace("Evidence: status 200", "Evidence:\nError: boom"), False)
expect("R-3 a Makefile location", GOOD.replace("src/a.ts:10, src/b.ts:44", "Makefile:3"), False)
expect("R-3 a backticked location", GOOD.replace("src/a.ts:10, src/b.ts:44", "`src/a.ts:10`"), False)
# R-11, changed by QA-5 (user decision): a note belongs in Summary, not beside the none sentence
for word in ("None. The LOW follow-up stays listed.", "None new. R1 FIXED-VERIFIED."):
    expect(f"R-11 {word}", f"## Findings\n{word}\n\n## Checks not run\n", True)
expect("R-11 none of is not none", "## Findings\nNone of the checks ran.\n", True)

# N-1: ordinary Markdown shapes on the following lines are values
FIX = "Fix steps: 1. src/a.ts:10 use resolve+contain 2. src/b.ts:44 same"
TST = 'Tests: tests/a.test.ts "rejects ../" plus one valid path'
WHERE = "src/a.ts:10, src/b.ts:44"
for label, old, new in (
        ("Step 1:", FIX, "Fix steps:\nStep 1: a.py:1 use the safe api"),
        ("bold number", FIX, "Fix steps:\n**1.** a.py:1 contain the path"),
        ("File: and Name:", TST, "Tests:\nFile: tests/a.py\nName: rejects traversal"),
        ("Files:", "Scope: 2 of 3 files", "Scope:\nFiles: a.py (1 of 3)"),
        ("bold status", "Status: OPEN", "Status:\n**OPEN**"),
        ("a shell comment", "Reproduction: curl x", "Reproduction:\n# start server\ncurl x"),
        ("bold location", "Where: " + WHERE, "Where:\n**a.py:1**")):
    expect(f"N-1 {label}", GOOD.replace(old, new), False)
for place in ("Gemfile:3", "LICENSE:3", "Rakefile:2", "Jenkinsfile:4", "`a.py`:1", "(Dockerfile:2)"):
    expect(f"N-1 location {place}", GOOD.replace(WHERE, place), False)
expect("N-1 a bare word with a time is still not a location", GOOD.replace(WHERE, "later at 10:30"), True)
for label, new in (("indented notes", "Tests:\n  Notes: none"), ("bulleted notes", "Tests:\n- Notes: none")):
    expect(f"R-3 residual {label}", GOOD.replace(TST, new), True)
# N-2: a note after `None` cannot carry a finding
for note in ("None new. QA-3 HIGH still OPEN", "None. Except QA-2 HIGH SQL injection a.py:1 is OPEN",
             "- none.py:3 has SQL injection", "None.\n**QA-2** · HIGH · security\nWhere: a.py:1\nStatus: OPEN"):
    expect(f"N-2 {note!r}", f"## Findings\n{note}\n\n## Checks not run\n", True)
# N-3: many blank lines are read in linear time
started = time.time()
expect("N-3 blank lines", GOOD.replace("Evidence: status 200", "Evidence: x" + "\n" * 20000 + "y"), False)
if time.time() - started > 2:
    fails.append(f"N-3 blank lines took {time.time() - started:.1f}s")

# QA-3: a note after `None` cannot name an open finding
for note in ("None. QA-1 HIGH is open.", "None. See below.\n| QA-1 | HIGH | open |",
             "No findings. QA-2 CRITICAL SQL injection still unfixed.", "None. R-3 stays Open."):
    expect(f"QA-3 {note!r}", f"## Findings\n{note}\n\n## Checks not run\n", True)
# QA-5: only the bare sentence says "no findings"; the checker no longer guesses what a note means
for note in ("None. The LOW follow-up stays listed.", "None. QA-1 HIGH FIXED-VERIFIED.",
             "None new. QA-3 FIXED-VERIFIED, no open items.", "None. QA-1 is\nstill open.",
             "None. QA-2 SQL injection still unfixed.", "None.\n- QA-2 Medium: crash still happens"):
    got = m.check(f"## Findings\n{note}\n\n## Checks not run\n")
    if got != ["`## Findings` holds text after the none sentence; notes belong in `## Summary`"]:
        fails.append(f"QA-5 {note!r}: {got}")
for word in ("None.", "No findings.", "none", "- None.", ""):
    expect(f"QA-5 bare {word!r}", f"## Summary\nThe LOW follow-up stays listed.\n\n## Findings\n{word}\n\n## Checks not run\n", False)
expect("QA-5 a rule line after the none sentence is not a note", "## Findings\nNone.\n\n---\n\n## Checks not run\n", False)
got = m.check("## Findings\nsee below\n## Checks not run\n")
if got != ["bad finding heading: 'see below'"]:
    fails.append(f"QA-5 other prose keeps its message: {got}")

# SMARTPLAN-FEAT-QA-001-T2: optional ## Rules check table
RULES_OK = (
    GOOD
    + "\n## Rules check\n"
    + "| Rule | Verdict | Evidence |\n"
    + "|---|---|---|\n"
    + "| AR-001 | MET | `src/Payment/Module.cs:12` separate module registered |\n"
    + "| BC-003 | VIOLATED | src/Sales/Order.cs:40 mutates invoice directly |\n"
    + "| AR-002 | N/A | no new module added |\n"
    + "| BC-004 | NOT TESTED | no session cookie |\n"
)
expect("rules check valid", RULES_OK, False)
expect("rules check pipe in evidence",
       RULES_OK.replace("no session cookie", "skipped | no session"), False)
expect("rules check MET without location",
       RULES_OK.replace("`src/Payment/Module.cs:12` separate module registered", "separate module registered"), True)
expect("rules check VIOLATED without location",
       RULES_OK.replace("src/Sales/Order.cs:40 mutates invoice directly", "mutates invoice directly"), True)
expect("rules check invalid verdict",
       RULES_OK.replace("| AR-001 | MET |", "| AR-001 | PASS |"), True)
expect("rules check invalid rule id",
       RULES_OK.replace("| AR-001 |", "| RULE-1 |"), True)
expect("rules check duplicate rule id",
       RULES_OK + "| AR-001 | N/A | duplicate row |\n", True)
expect("rules check empty evidence",
       RULES_OK.replace("| AR-002 | N/A | no new module added |", "| AR-002 | N/A |  |"), True)
expect("rules check empty table",
       GOOD + "\n## Rules check\n| Rule | Verdict | Evidence |\n|---|---|---|\n", True)
expect("rules check prose only",
       GOOD + "\n## Rules check\nAll rules look fine.\n", True)
expect("rules check NOT TESTED (quick)",
       RULES_OK.replace("| BC-004 | NOT TESTED |", "| BC-004 | NOT TESTED (quick) |"), False)
expect("rules check validated even when Findings is None",
       "## Findings\nNone.\n\n## Rules check\n| Rule | Verdict | Evidence |\n|---|---|---|\n| AR-001 | MET | no location |\n", True)

print("\n".join(fails) or "OK all check-qa tests passed")
sys.exit(1 if fails else 0)
