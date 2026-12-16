#!/usr/bin/env python3
"""Mechanical checks for smart-guard. Standard library only.

  guard-check.py rules [--rules DIR]
  guard-check.py check ARTIFACT [--from FILE] [--rules DIR] [--trace]

A rule is a heading in any `.md` file under DIR (default `.agents/rules`):

  ## <ID> — <title>          ID: 2 to 6 uppercase letters or digits, a hyphen, 3 digits (BC-003)
  Severity: CRITICAL|HIGH|MEDIUM|LOW     optional, default HIGH
  Applies: spec, plan                    optional
  Authority: human                       optional
  Forbidden: phrase | phrase             optional
  Prefer: text                           optional

`rules` lists every rule and fails on a duplicate ID, a bad Severity or a bad Applies value.
`check` also fails when ARTIFACT cites an unknown ID, drops an ID that FILE cites (unless it has a line
`N/A: <ID> — <reason>`), copies a rule heading, or drops a `[NEEDS CLARIFICATION: ...]` marker of FILE
(unless it has a line `Resolved: <marker text> — decided by <name>`). With --trace, a task line
(`- [ ]`) that cites no AC-n and no rule ID fails. `CANDIDATE` lines list forbidden phrases for a person
or a model to judge; they never change the result.

It does not judge whether the artifact follows a rule.

Exit 0: OK. Exit 1: FAIL. Exit 2: bad usage or unreadable file. Exit 3: BLOCKED (no rules or no artifact).
"""
import argparse
import re
import sys
from pathlib import Path

ID = r"[A-Z0-9]{2,6}-\d{3}"
SHAPE = "## <ID> — <title>"
HEADING = re.compile(rf"^##\s+({ID})\s+—\s+(\S.*?)\s*$")
NEAR_HEADING = re.compile(rf"^##\s+{ID}(?![\w-])")
COPIED = re.compile(rf"^\s*#{{2,6}}\s+({ID})\s+—")
OPTION = re.compile(r"^(Severity|Applies|Authority|Forbidden|Prefer):\s*(.*?)\s*$")
# A whole word only: `BC-003` inside `APP-BC-003` or `BC-003-T1` is part of a ticket code, not a rule ID.
CITED = re.compile(rf"(?<![\w-])({ID})(?![\w-])")
NOT_APPLICABLE = re.compile(rf"^\s*(?:[-*]\s+)?N/A:\s*({ID})\s+—\s+\S")
NA_LINE = re.compile(r"^\s*(?:[-*]\s+)?N/A:")
MARKER = re.compile(r"\[NEEDS CLARIFICATION:((?:[^\[\]]|\[[^\[\]]*\])*)\]")
TASK = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s")
AC = re.compile(r"(?<![\w-])AC-\d+(?![\w-])")
FENCE = re.compile(r"^\s*(```|~~~)")
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
KINDS = ("spec", "plan")


def read_lines(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError as e:
        print(f"ERROR [guard-check.py]: cannot read {path}: {e.strerror}", file=sys.stderr)
        sys.exit(2)


def prose(lines):
    """(line number, line) for every line outside a code fence."""
    fence = None
    for n, ln in enumerate(lines, 1):
        m = FENCE.match(ln)
        if m and fence in (None, m.group(1)):
            fence = None if fence else m.group(1)
        elif not fence:
            yield n, ln


def finish(result, code):
    print(f"RESULT: {result}")
    sys.exit(code)


def blocked(msg):
    print(f"BLOCKED: {msg}")
    finish("BLOCKED", 3)


def load_rules(folder):
    """Return (rules by ID, FAIL lines). Exits BLOCKED when there is no rule."""
    rules, problems = {}, []
    base = Path(folder)
    for path in sorted(base.rglob("*.md")) if base.is_dir() else []:
        rule = None
        for n, ln in prose(read_lines(path)):
            m = HEADING.match(ln)
            if m:
                rid = m.group(1)
                rule = {"title": m.group(2), "file": str(path), "line": n, "Severity": "HIGH",
                        "Applies": "", "Authority": "", "Forbidden": "", "Prefer": "", "open": True}
                if rid in rules:
                    problems.append(f"FAIL duplicate id: {rid} is defined in {rules[rid]['file']}:"
                                    f"{rules[rid]['line']} and {path}:{n}")
                else:
                    rules[rid] = rule
                continue
            if NEAR_HEADING.match(ln):
                print(f"WARN {path}:{n} is not read as a rule; the heading shape is `{SHAPE}`")
            if not rule or not rule["open"]:
                continue
            o = OPTION.match(ln)
            if not o:
                # option lines sit directly under the heading; a blank line before the first one is allowed
                rule["open"] = not ln.strip() and not rule.get("seen")
                continue
            key, value = o.groups()
            rule["seen"] = True
            if key == "Severity" and value not in SEVERITIES:
                problems.append(f"FAIL severity: {path}:{n} `{value}` is not one of {', '.join(SEVERITIES)}")
            if key == "Applies":
                bad = [v.strip() for v in value.split(",") if v.strip() not in KINDS]
                if bad:
                    problems.append(f"FAIL applies: {path}:{n} `{', '.join(bad)}` is not spec or plan")
            rule[key] = value
    if not rules:
        blocked(f"no rule found under {folder}; write each rule as a heading `{SHAPE}`, for example "
                "`## BC-003 — Invoices are immutable`")
    return rules, problems


def cmd_rules(a):
    rules, problems = load_rules(a.rules)
    for rid, r in sorted(rules.items()):
        extra = f" · applies: {r['Applies']}" if r["Applies"] else ""
        extra += f" · authority: {r['Authority']}" if r["Authority"] else ""
        print(f"{rid} {r['Severity']} {r['title']} ({r['file']}:{r['line']}){extra}")
    for p in problems:
        print(p)
    finish("FAIL" if problems else "OK", 1 if problems else 0)


def citations(lines, prefixes):
    """(line number, ID, line) for every cited ID whose prefix some rule defines."""
    for n, ln in prose(lines):
        for m in CITED.finditer(ln):
            if m.group(1).rsplit("-", 1)[0] in prefixes:
                yield n, m.group(1), ln


def cmd_check(a):
    rules, problems = load_rules(a.rules)
    for name in (a.artifact, a.source):
        if name is not None and not Path(name).is_file():
            blocked(f"no file at {name}")
    lines = read_lines(Path(a.artifact))
    prefixes = {rid.rsplit("-", 1)[0] for rid in rules}

    cited, unknown = set(), {}
    for n, rid, ln in citations(lines, prefixes):
        if not NA_LINE.match(ln):
            cited.add(rid)
        if rid not in rules:
            unknown.setdefault(rid, n)
    problems += [f"FAIL unknown id: line {n} cites {rid}, which no rule file defines" for rid, n in unknown.items()]
    for n, ln in prose(lines):
        m = COPIED.match(ln)
        if m and m.group(1) in rules:
            problems.append(f"FAIL copied rule: line {n} repeats the heading of {m.group(1)}; cite the ID only")

    if a.source is not None:
        source = read_lines(Path(a.source))
        waived = {m.group(1) for _, ln in prose(lines) if (m := NOT_APPLICABLE.match(ln))}
        carried = {rid for _, rid, ln in citations(source, prefixes) if not NA_LINE.match(ln)}
        problems += [f"FAIL dropped id: {rid} is cited in {a.source} but not here; cite it or write "
                     f"`N/A: {rid} — <reason>`" for rid in sorted(carried - cited - waived)]
        text = "\n".join(lines)
        for m in MARKER.finditer("\n".join(ln for _, ln in prose(source))):
            question = m.group(1).strip()
            closed = re.compile(rf"^\s*(?:[-*]\s+)?Resolved:\s*{re.escape(question)}\s+—\s+decided by\s+\S", re.M)
            if m.group(0) not in text and not closed.search(text):
                problems.append(f"FAIL open question: `{m.group(0)}` from {a.source} is gone; keep it verbatim or "
                                f"write `Resolved: {question} — decided by <name>`")

    if a.trace:
        tasks = [(n, ln) for n, ln in prose(lines) if TASK.match(ln)]
        if not tasks:
            print("NOTE: --trace found no task line (`- [ ]`)")
        for n, ln in tasks:
            if not AC.search(ln) and not any(m.group(1) in rules for m in CITED.finditer(ln)):
                problems.append(f"FAIL untraced task: line {n} cites no AC-n and no rule ID")

    for rid, r in sorted(rules.items()):
        for phrase in filter(None, (p.strip() for p in r["Forbidden"].split("|"))):
            pat = re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.I)
            for n, ln in enumerate(lines, 1):
                if pat.search(ln):
                    print(f"CANDIDATE {rid} line {n}: `{phrase}`")

    for p in problems:
        print(p)
    finish("FAIL" if problems else "OK", 1 if problems else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rules")
    r.add_argument("--rules", default=".agents/rules")
    c = sub.add_parser("check")
    c.add_argument("artifact")
    c.add_argument("--from", dest="source")
    c.add_argument("--rules", default=".agents/rules")
    c.add_argument("--trace", action="store_true")
    a = ap.parse_args()
    {"rules": cmd_rules, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
