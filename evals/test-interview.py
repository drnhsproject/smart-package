#!/usr/bin/env python3
"""Tests for skills/smart-interview/scripts/interview.py (the authority decisions). Standard library only.

  python3 -I evals/test-interview.py

Exit 0: all pass. Exit 1: at least one failure.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "smart-interview" / "scripts" / "interview.py"
FAILS = []


def run(*args, stdin=None):
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], input=stdin,
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name} {detail}")


def main():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.json"
        run("init", f, "--cap", 1)
        run("add", f, "D1", "Who may cancel a paid order?", "--authority")
        run("add", f, "D2", "Page size?", "--rec", "20")
        run("add", f, "D3", "Colour?", "--rec", "blue")

        rc, out = run("add", f, "D9", "Who owns refunds?", "--authority", "--rec", "Payment")
        check("authority takes no recommendation", rc == 2, out)
        rc, out = run("ready", f)
        check("authority marked when ready", rc == 0 and "D1\tneeds a human decision" in out, out)
        rc, out = run("settle", f, "D1", "--answer", "support", "--source", "assumed")
        check("authority refuses assumed", rc == 2 and "human" in out, out)

        run("settle", f, "D2", "--answer", "20", "--source", "user")
        rc, out = run("ready", f)
        check("authority listed at cap", rc == 4 and "needs a human decision" in out
              and out.index("D3") < out.index("Leave open, never assume") < out.index("D1"), out)
        rc, out = run("settle", f, "D3", "--answer", "blue", "--source", "assumed")
        check("normal decision still assumable", rc == 0, out)
        rc, out = run("ready", f)
        check("only authority left at cap", rc == 4 and "Settle the rest as assumed" not in out, out)
        rc, out = run("record", f)
        check("record names the open authority question", rc == 0 and
              "[NEEDS CLARIFICATION: Who may cancel a paid order?]" in out, out)
        rc, out = run("settle", f, "D1", "--answer", "support", "--source", "user")
        check("a human answer settles it", rc == 0, out)
        rc, out = run("record", f)
        check("answered authority leaves no marker", "NEEDS CLARIFICATION" not in out, out)

    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.json"
        run("init", f, "--cap", 1)
        text = "Who owns `$(id)` and it's state?"
        rc, out = run("add", f, "A", "-", "--authority", stdin=text + "\n")
        check("question read from stdin", rc == 0, out)
        rc, out = run("add", f, "E", "-", stdin="\n")
        check("empty stdin question refused", rc == 2, out)
        run("add", f, "B", "Then?", "--needs", "A")
        run("add", f, "C", "And then?", "--needs", "B")
        run("add", f, "D", "Size?")
        rc, out = run("settle", f, "B", "--answer", "y", "--source", "assumed")
        check("dependent of an open authority refuses assumed", rc == 2 and "A" in out, out)
        run("settle", f, "D", "--answer", "1", "--source", "user")
        rc, out = run("ready", f)
        check("dependents left open at cap", rc == 4 and "Settle the rest" not in out
              and all(f"\n{i}\t" in out for i in "ABC"), out)
        rc, out = run("record", f)
        check("stdin question kept verbatim", f"[NEEDS CLARIFICATION: {text}]" in out, out)

    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.json"
        run("init", f)
        run("add", f, "A", "-", "--authority", stdin="who may\ncancel  it?\n")
        run("add", f, "B", "-", "--authority", stdin="[NEEDS CLARIFICATION: who owns [admin] state?]\n")
        rc, out = run("record", f)
        check("QA-2 question normalised", "[NEEDS CLARIFICATION: who may cancel  it?]\n" in out
              and "[NEEDS CLARIFICATION: who owns [admin] state?]\n" in out
              and "CLARIFICATION: [NEEDS" not in out, out)
        rc, out = run("add", f, "C", "-", stdin="[NEEDS CLARIFICATION: ]\n")
        check("QA-2 empty marker refused", rc == 2, out)
        run("add", f, "H", "-", "--authority", stdin="[NEEDS CLARIFICATION] who pays?\n")
        rc, out = run("record", f)
        check("QA-2 bare marker prefix stripped", "[NEEDS CLARIFICATION: who pays?]\n" in out, out)
        run("add", f, "E", "then?", "--needs", "F")
        run("add", f, "G", "after?", "--needs", "E")
        for i in ("E", "G"):
            rc, out = run("settle", f, i, "--answer", "y", "--source", "assumed")
            check(f"QA-3 assumed refused with unknown dependency ({i})", rc == 2 and "F" in out, out)
        rc, out = run("settle", f, "E", "--answer", "y", "--source", "user")
        check("QA-3 a user answer still settles", rc == 0, out)

    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all interview tests passed")


if __name__ == "__main__":
    main()
