#!/usr/bin/env python3
"""Tests for skills/smart-fix/scripts/fix-rounds.py (and its copy in smart-qa).

  python3 -I evals/test-fix-rounds.py

Exit 0: all pass. Exit 1: at least one failure.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "skills"
SCRIPT = SKILLS / "smart-fix" / "scripts" / "fix-rounds.py"
COPY = SKILLS / "smart-qa" / "scripts" / "fix-rounds.py"
FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name} {detail}")


def run(*args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def want(name, text, rounds, nxt, limit, eol="\n", bom=False):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "doc.md"
        p.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.replace("\n", eol).encode())
        rc, out, err = run(p)
        expected = f"rounds: {rounds}\nnext: {nxt}\nlimit: {limit}"
        check(name, rc == 0 and out == expected, f"rc={rc} out={out!r} err={err!r}")


def plan(*log):
    return "# Plan: demo\nStatus: DONE · Ticket: APP-FEAT-001\n\n## Context\nx\n\n## Execution log\n" + "\n".join(log) + "\n"


def fix(stamp, qa, state="FIXED", marker=None, report="r1"):
    mark = f" (round {marker})" if marker else ""
    return f"2026-11-25 {stamp} FIX: {qa} {state}{mark} — a.py · test · not verified until /smart-qa · [[.agents/qa/{report}.md]]"


def report(*sections):
    return "# QA: demo\nPlan: none · Verdict: FAIL\n\n## Findings\n\n" + "".join(sections)


def section(n, *results):
    rows = "".join(f"| QA-{i} | {r} | a.py | t | e |\n" for i, r in enumerate(results, 1))
    return (f"## Remediation — 2026-11-25 1{n}:00 · round {n}\n| ID | Result | Files | Regression test | Evidence |\n"
            f"|---|---|---|---|---|\n{rows}\n### Review of this round\n| ID | Severity | Pass |\n|---|---|---|\n| R-1 | HIGH | bugs |\n\n")


def main():
    want("no fix lines", plan("2026-11-25 10:00 QA: FAIL · 1 findings"), 0, 1, "open")
    want("no execution log", "# Plan: demo\n\n## Context\nx\n", 0, 1, "open")
    want("AC-2 one round with three findings", plan(fix("11:00", "QA-1", marker=1), fix("11:00", "QA-2", marker=1),
                                                    fix("11:05", "QA-3", marker=1)), 1, 2, "open")
    want("AC-1 two rounds against two reports", plan(fix("11:00", "QA-1", marker=1),
         "2026-11-25 12:00 QA-2 HIGH OPEN — new", fix("13:00", "QA-2", marker=2, report="r2")), 2, 3, "reached")
    want("a repeated marker on another report still counts", plan(fix("11:00", "QA-1", marker=1),
         fix("13:00", "QA-2", marker=1, report="r2")), 2, 3, "reached")
    want("unmarked lines group by time stamp", plan(fix("19:07", "QA-3"), fix("19:07", "QA-1"), fix("19:07", "QA-2")), 1, 2, "open")
    want("two unmarked stamps", plan(fix("16:40", "QA-1"), fix("19:07", "QA-3")), 2, 3, "reached")
    want("old line then a marked round", plan(fix("16:40", "QA-1"), fix("19:07", "QA-3", marker=2)), 2, 3, "reached")
    want("review finding ids count too", plan(fix("18:45", "R3"), fix("18:45", "R1")), 1, 2, "open")
    want("FIXED-VERIFIED adds nothing", plan(fix("11:00", "QA-1", marker=1), "2026-11-25 12:00 QA-1 FIXED-VERIFIED — ok",
                                            "2026-11-25 12:30 FIX: QA-1 FIXED-VERIFIED — not a fix round"), 1, 2, "open")
    want("all DISPUTED or DEFERRED adds nothing", plan(fix("11:00", "QA-1", "DISPUTED"), fix("12:00", "QA-2", "DEFERRED")), 0, 1, "open")
    want("FIXED only in the summary is not a fix", plan("2026-11-25 11:00 FIX: QA-1 DEFERRED — QA-2 was FIXED earlier"), 0, 1, "open")
    want("a mention outside the log is ignored", "# Plan: demo\n\n## Tasks\n" + fix("11:00", "QA-1") + "\n\n## Execution log\n", 0, 1, "open")
    want("list marker and CRLF and BOM", plan("- " + fix("11:00", "QA-1", marker=1), fix("13:00", "QA-2", marker=2)),
         2, 3, "reached", eol="\r\n", bom=True)
    want("report with one fixed round", report(section(1, "FIXED", "DEFERRED")), 1, 2, "open")
    want("report round with nothing fixed", report(section(1, "FIXED"), section(2, "DISPUTED", "DEFERRED")), 1, 2, "open")
    want("report with two fixed rounds", report(section(1, "FIXED"), section(2, "FIXED")), 2, 3, "reached")
    want("review report", "# Review: demo\n\n" + section(1, "FIXED"), 1, 2, "open")
    want("R-6 a result cell with a note", report(section(1, "FIXED (guard in the instruction)"), section(2, "FIXED, with test")),
         2, 3, "reached")
    want("R-6 FIXED-VERIFIED cell adds nothing", report(section(1, "FIXED-VERIFIED")), 0, 1, "open")
    want("R-8 two execution log sections", plan(fix("11:00", "QA-1", marker=1)) + "\n## Execution log — resumed\n"
         + fix("13:00", "QA-2", marker=2) + "\n", 2, 3, "reached")
    for label, a, b in (
            ("QA-2 seconds", "2026-11-25 11:00:05 FIX:", "2026-11-25 13:00:07 FIX:"),
            ("QA-2 bold", "2026-11-25 11:00 **FIX:**", "2026-11-25 13:00 **FIX**:"),
            ("QA-2 time zone", "2026-11-25T11:00+07:00 FIX:", "2026-11-25T13:00:00.5Z FIX:")):
        want(label, plan(f"{a} QA-1 FIXED (round 1) — x", f"{b} QA-2 FIXED (round 2) — y"), 2, 3, "reached")
        want(label + " FIXED-VERIFIED still adds nothing", plan(f"{a} QA-1 FIXED-VERIFIED — x"), 0, 1, "open")
    want("QA-2 unmarked lines seconds apart are one run",
         plan("2026-11-25 11:00:05 FIX: QA-1 FIXED — x", "2026-11-25T11:00:41 FIX: QA-2 FIXED — y"), 1, 2, "open")
    with tempfile.TemporaryDirectory() as d:
        slow = Path(d) / "slow.md"
        slow.write_text(plan(" " * 40000 + "x"))
        try:
            subprocess.run([sys.executable, "-I", str(SCRIPT), str(slow)], capture_output=True, timeout=5)
        except subprocess.TimeoutExpired:
            check("R-12 a long blank line does not stall", False)
    with tempfile.TemporaryDirectory() as d:
        other = Path(d) / "notes.md"
        other.write_text("# Notes\n")
        for name, args in (("missing file", [Path(d) / "no.md"]), ("not a plan or report", [other]),
                           ("a directory", [d]), ("no argument", [])):
            rc, out, _ = run(*args)
            check(f"{name} exits 2", rc == 2 and not out, f"rc={rc} out={out!r}")
    check("both copies are identical", COPY.is_file() and SCRIPT.read_bytes() == COPY.read_bytes())
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all fix-rounds tests passed")


if __name__ == "__main__":
    main()
