#!/usr/bin/env python3
"""Check the findings of a smart-qa report. Standard library only.

  python3 -I check-qa.py <report.md>

Every `### <ID> · <SEVERITY> · <kind>` block under `## Findings` needs Where (with a file:line),
Root cause, Reproduction, Evidence, Fix steps, Tests, Scope and Status. Exit 0 ok, 1 problems, 2 usage.
"""
import re
import sys

FIELDS = ("Where", "Root cause", "Reproduction", "Evidence", "Fix steps", "Tests", "Scope", "Status")
HEAD = re.compile(r"^### (\S+) · (CRITICAL|HIGH|MEDIUM|LOW) · (bug|security|regression)\s*$")


def check(text):
    m = re.search(r"^## Findings\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return ["no `## Findings` section"]
    blocks = re.split(r"(?m)^(?=### )", m.group(1))
    problems = []
    for b in filter(str.strip, blocks):
        first = b.splitlines()[0]
        h = HEAD.match(first)
        if not h:
            problems.append(f"bad finding heading: {first!r}")
            continue
        for f in FIELDS:
            if not re.search(rf"(?m)(^|· ){re.escape(f)}:[ \t]*\S", b):
                problems.append(f"{h[1]}: missing `{f}:`")
        if re.search(r"(?m)^Where:", b) and not re.search(r"(?m)^Where:.*\S+:\d+", b):
            problems.append(f"{h[1]}: `Where:` has no file:line")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check-qa.py <report.md>")
    p = check(open(sys.argv[1], encoding="utf-8").read())
    print("\n".join(p) if p else "OK")
    sys.exit(1 if p else 0)
