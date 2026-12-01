#!/usr/bin/env python3
"""Count the smart-fix rounds of one piece of work. Standard library only. Read-only.

  python3 -I fix-rounds.py <plan | report>

Prints `rounds: <n>`, `next: <number for the next round>` and `limit: reached|open` (the limit is 2 rounds).
A round is one smart-fix run with at least one FIXED finding.
  plan    the `FIX:` lines of `## Execution log`. Lines with the same `(round <k>)` marker and report are one
          round; older lines without a marker are one round per time stamp and report.
  report  for a report that has no plan: its `## Remediation` sections that hold a FIXED row.
Exit 0: ok. Exit 2: bad usage, unreadable file, or neither a plan nor a report.

This file is copied identically into smart-fix and smart-qa: change both copies together. smart-guide's
guide-state.py applies the same rule to plan logs: change it too.
"""
import re
import sys
from pathlib import Path

LIMIT = 2
# The space after the stamp belongs to the stamp group: two open `\s*` in a row backtrack badly on blank lines.
TIME = r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}"  # a log stamp, to the minute
PAST_MINUTE = r"(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"  # optional seconds and time zone
FIX_WORD = r"\*{0,2}(?i:fix)\*{0,2}:\*{0,2}"  # `FIX:`, also in bold
FIX_LINE = re.compile(rf"^\s*(?:[-*]\s+)?(?:(?P<stamp>{TIME}){PAST_MINUTE}\s*)?{FIX_WORD}\s+(?P<rest>.*)$")
MARKER = re.compile(r"\(round (\d+)\)")


def section_lines(text, heading):
    """The lines of every `## <heading>...` section, one list per section."""
    out = []
    for m in re.finditer(rf"^## {heading}\b.*$", text, re.M):
        rest = text[m.end():]
        nxt = re.search(r"^## ", rest, re.M)
        out.append((rest[:nxt.start()] if nxt else rest).splitlines())
    return out


def plan_rounds(text):
    """(number of rounds, highest round marker) from the plan's Execution log."""
    rounds, top = set(), 0
    for lines in section_lines(text, "Execution log"):
        for line in lines:
            m = FIX_LINE.match(line)
            if not m:
                continue
            head = m["rest"].split("—", 1)[0]  # words after the dash are the summary, not the result
            if not re.search(r"\bFIXED\b(?!-)", head):
                continue
            mark = MARKER.search(head)
            report = re.search(r"\[\[([^\]]+)\]\]", line)
            key = ("round", int(mark[1])) if mark else ("stamp", (m["stamp"] or "").replace("T", " "))
            rounds.add(key + (report[1] if report else None,))
            top = max(top, int(mark[1]) if mark else 0)
    return len(rounds), top


def report_rounds(text):
    count = sum(any(re.match(r"^\|[^|]*\|\s*FIXED\b(?!-)[^|]*\|", ln) for ln in lines)
                for lines in section_lines(text, "Remediation"))
    return count, 0


def main(argv):
    if len(argv) != 1:
        print("usage: fix-rounds.py <plan | report>", file=sys.stderr)
        return 2
    try:
        text = Path(argv[0]).read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        print(f"cannot read {argv[0]}: {e.strerror}", file=sys.stderr)
        return 2
    title = re.search(r"^#\s+(Plan|QA|Review):", text, re.M)
    if not title:
        print(f"{argv[0]}: not a plan, QA report or review report", file=sys.stderr)
        return 2
    count, top = plan_rounds(text) if title[1] == "Plan" else report_rounds(text)
    print(f"rounds: {count}\nnext: {max(count, top) + 1}\nlimit: {'reached' if count >= LIMIT else 'open'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
