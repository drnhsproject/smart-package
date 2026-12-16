#!/usr/bin/env python3
"""Check the findings of a smart-qa report. Standard library only.

  python3 -I check-qa.py <report.md>

Every `### <ID> · <SEVERITY> · <kind>` block under `## Findings` needs Where (with a file:line),
Root cause, Reproduction, Evidence, Fix steps, Tests, Scope and Status. A value may start on the label's line or
on the lines below it. Labels inside a fenced block are evidence, not fields. A section that is empty or holds only
"None." or "No findings." has no findings; a note goes in `## Summary`. Exit 0 ok, 1 problems, 2 usage.
"""
import re
import sys

FIELDS = ("Where", "Root cause", "Reproduction", "Evidence", "Fix steps", "Tests", "Scope", "Status")
HEAD = re.compile(r"^### (\S+) · (CRITICAL|HIGH|MEDIUM|LOW) · (bug|security|regression)\s*$")
# `Expected / Actual` is not required, but it ends the value of the field before it on the same line.
LABEL = re.compile(rf"(?m)(?:^|· )({'|'.join(map(re.escape, FIELDS))}|Expected / Actual):")
# Only the bare sentence says "no findings": guessing what a note after it means was wrong both ways.
NO_FINDINGS = re.compile(r"(?:[-*]\s*)?(?:none|no findings)\.?", re.I)
NONE_START = re.compile(r"(?:[-*]\s*)?(?:none|no findings)\b", re.I)
RULE_LINE = re.compile(r"(?m)^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$")
# A rule or a `##` (or deeper) heading ends a value; a single `#` is often a comment in printed commands.
CUT = re.compile(r"(?m)^[ \t]*(?:-{3,}|\*{3,}|_{3,}|#{2,}(?:[ \t].*)?)[ \t]*$")
# Only these known labels mean that an empty field is followed by something else. Any other `Word:` is a value.
OTHER_LABEL = re.compile(r"(?:[-*+][ \t]+)?\*{0,2}(?:Notes?|Impact|Severity|Comments?|References?)\*{0,2}:")
FREE_TEXT = ("Reproduction", "Evidence")  # printed output may start with any of those words
LOCATION = re.compile(r"(?<!\S)([^\s:]+):\d+")  # a name with a line number, read from the start of a word
BARE_NAME = re.compile(r"[A-Z][A-Za-z_-]*")  # Makefile, Gemfile, LICENSE: no `.` or `/`
# A backtick fence cannot hold a backtick after the opener: ```inline``` text is not a fence.
FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})(.*)$")
RULE_ID = re.compile(r"[A-Z0-9]{2,6}-\d{3}")
RULE_VERDICTS = ("MET", "VIOLATED", "N/A", "NOT TESTED", "NOT TESTED (quick)")
TABLE_SEP = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")


def mask_fences(text):
    """Blank the fence lines and replace each non-blank line inside with a neutral word, so an empty block stays
    empty. Returns (text, a fence was left open)."""
    out, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
            out.append("")
        elif fence is None:
            out.append(line)
        elif m and m.group(1).startswith(fence) and not m.group(2).strip():
            fence = None
            out.append("")
        else:
            out.append("fenced" if line.strip() else "")
    return "\n".join(out), fence is not None


def value_of(label, raw):
    """The text that counts as the value of `label`, or "" when nothing there does."""
    cut = CUT.search(raw)
    raw = raw[:cut.start()] if cut else raw
    first_line, _, below = raw.partition("\n")
    if label not in FREE_TEXT and not first_line.strip(" \t·") and OTHER_LABEL.match(below.lstrip()):
        return ""  # nothing after the label, and the next text is another label
    value = raw.strip(" \t\r\n·")
    return value if re.search(r"[^\W_]", value) else ""


def has_location(text):
    """True when the text names a file with a line number; a time of day such as `10:30` does not count."""
    for name in LOCATION.findall(text.replace("`", "").replace("*", "")):
        name = name.lstrip("([,;")
        if "." in name or "/" in name or BARE_NAME.fullmatch(name):
            return True
    return False


def values(block):
    """{label: text up to the next label}; a label that appears twice keeps its non-empty text."""
    found, marks = {}, list(LABEL.finditer(block))
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(block)
        found[mark.group(1)] = found.get(mark.group(1)) or value_of(mark.group(1), block[mark.end():end])
    return found


def check_rules(text):
    """Validate optional `## Rules check` table: `| Rule | Verdict | Evidence |`."""
    m = re.search(r"^## Rules check\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return []
    lines = [ln.strip() for ln in m.group(1).splitlines() if ln.strip() and not RULE_LINE.match(ln)]
    if len(lines) < 3 or not lines[0].startswith("|") or not TABLE_SEP.match(lines[1]):
        return ["`## Rules check` must hold a Markdown table with at least one row"]
    problems, seen = [], set()
    for row in lines[2:]:
        if not (row.startswith("|") and row.endswith("|")):
            problems.append(f"Rules check: bad table row: {row!r}")
            continue
        cells = [c.strip() for c in row[1:-1].split("|", 2)]
        if len(cells) < 3:
            problems.append(f"Rules check: row needs 3 columns: {row!r}")
            continue
        rid = cells[0].strip("`*")
        verdict = cells[1].strip("`*")
        evidence = cells[2]
        if not RULE_ID.fullmatch(rid):
            problems.append(f"Rules check: bad rule id `{rid}`")
        elif rid in seen:
            problems.append(f"Rules check: duplicate rule id `{rid}`")
        else:
            seen.add(rid)
        if verdict not in RULE_VERDICTS:
            problems.append(f"Rules check {rid}: bad verdict `{verdict}`")
        if not re.search(r"[^\W_]", evidence):
            problems.append(f"Rules check {rid}: missing evidence")
        elif verdict in ("MET", "VIOLATED") and not has_location(evidence):
            problems.append(f"Rules check {rid}: `{verdict}` has no file:line evidence")
    return problems


def check(text):
    text, unclosed = mask_fences(text)
    if unclosed:
        return ["a fenced block is never closed"]
    m = re.search(r"^## Findings\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return ["no `## Findings` section"]
    section = m.group(1).strip()
    bare = RULE_LINE.sub("", section).strip()
    if not bare or NO_FINDINGS.fullmatch(bare):
        return check_rules(text)
    if NONE_START.match(section) and not re.search(r"(?m)^###", section):
        return ["`## Findings` holds text after the none sentence; notes belong in `## Summary`"]
    problems = []
    for b in filter(str.strip, re.split(r"(?m)^(?=### )", section)):
        first = b.splitlines()[0]
        h = HEAD.match(first)
        if not h:
            problems.append(f"bad finding heading: {first!r}")
            continue
        found = values(b)
        problems += [f"{h[1]}: missing `{f}:`" for f in FIELDS if not found.get(f)]
        if found.get("Where") and not has_location(found["Where"]):
            problems.append(f"{h[1]}: `Where:` has no file:line")
    return problems + check_rules(text)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check-qa.py <report.md>")
    p = check(open(sys.argv[1], encoding="utf-8").read())
    print("\n".join(p) if p else "OK")
    sys.exit(1 if p else 0)
