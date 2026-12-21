#!/usr/bin/env python3
"""Deterministic DAG and file-overlap wave planner for smart-plan files.

  plan-waves.py PLAN.md [--all] [--json] [--task ID]

Standard library only.
Exit 0: planned waves printed (PARALLEL or SERIAL_ONLY).
Exit 2: missing/invalid plan, unknown --task, or dependency cycle.
"""
import argparse
import json
import posixpath
import re
import sys
from pathlib import Path, PurePosixPath

TASK = re.compile(r"^\s*- \[(?P<box>[ xX])\]\s+(?P<id>\S+)(?P<rest>.*)$")
NOT_FILES = {"com", "io", "dev", "org", "net", "app", "co", "id"}

QA_DIRS = {"test", "tests", "evals", "__tests__", "e2e", "spec"}
FE_DIRS = {"ui", "frontend", "web", "client", "components", "pages", "views"}
FE_EXTS = {".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".html"}
BE_DIRS = {"api", "backend", "server", "services", "scripts", "db", "migrations"}
BE_EXTS = {".py", ".go", ".rs", ".sh", ".sql"}

FILE_TOKEN = re.compile(
    r"`([^`]+)`"
    r"|(?<![A-Za-z0-9_./\-@])((?:[A-Za-z0-9_.\-@]+/)+[A-Za-z0-9_.\-@]+(?::\d+(?:-\d+)?)?)"
    r"|(?<![A-Za-z0-9_./\-@])([A-Za-z0-9_.\-@]+\.[A-Za-z0-9]{1,8}(?::\d+(?:-\d+)?)?)"
)


def die(msg):
    print(f"ERROR [plan-waves.py]: {msg}", file=sys.stderr)
    sys.exit(2)


def sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*(?:—.*)?$", line)
        if m and not line.startswith("###"):
            cur = m.group(1).strip()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return out


def header(text):
    h = {}
    for line in text.splitlines()[:12]:
        for key in ("Status", "Revision", "Ticket", "Part", "Series", "Follows"):
            m = re.search(rf"\b{key}:\s*([^·\n]+?)\s*(?:·|$)", line)
            if m and key not in h:
                h[key] = m.group(1).strip()
    return h


def dep_pattern(ticket):
    if ticket and ticket.lower() != "none":
        return re.compile(rf"(?<![A-Za-z0-9_-])(?:{re.escape(ticket)}-)?T\d+(?![A-Za-z0-9_-])")
    return re.compile(r"(?<![A-Za-z0-9_-])T\d+(?![A-Za-z0-9_-])")


def normalize_file(raw):
    tok = raw.strip().strip(",;()[]\"'")
    if not tok or tok.startswith("-") or any(c.isspace() for c in tok):
        return None
    if tok.startswith(("http://", "https://")):
        return None
    tok = re.sub(r":\d+(?:-\d+)?$", "", tok)
    tok = tok.replace("\\", "/")
    has_slash = "/" in tok
    ext_m = re.search(r"\.([A-Za-z0-9]{1,8})$", tok)
    if not has_slash and not ext_m:
        return None
    if not has_slash and ext_m and ext_m.group(1).lower() in NOT_FILES:
        return None
    norm = posixpath.normpath(tok)
    if norm in ("", ".", ".."):
        return None
    return norm


def _scan_files(segment):
    found = []
    seen = set()
    for m in FILE_TOKEN.finditer(segment):
        raw = m.group(1) or m.group(2) or m.group(3)
        norm = normalize_file(raw)
        if norm and norm not in seen:
            seen.add(norm)
            found.append(norm)
    return found


def extract_files(rest):
    head = rest.split("Accept:")[0]
    head = re.split(r"\s+·\s+", head)[0]
    for sep in (" — ", "—", " -- "):
        if sep in head:
            after = head.rsplit(sep, 1)[1]
            files = _scan_files(after)
            if files:
                return files
            break
    return _scan_files(head)


def classify_file(path):
    p = PurePosixPath(path)
    dirs = {part.lower() for part in p.parts[:-1]}
    name = p.name.lower()
    ext = p.suffix.lower()
    if (dirs & QA_DIRS) or re.search(r"\.(test|spec)\.[^.]+$", name):
        return "qa"
    if (dirs & FE_DIRS) or ext in FE_EXTS:
        return "frontend"
    if (dirs & BE_DIRS) or ext in BE_EXTS:
        return "backend"
    return "shared"


def extract_track(rest, files):
    m = re.search(r"·\s*Track:\s*([^\s·]+)", rest)
    if m:
        return m.group(1).strip().lower()
    if not files:
        return "shared"
    kinds = {classify_file(f) for f in files}
    if len(kinds) == 1:
        return next(iter(kinds))
    return "shared"


def extract_blocked_by(rest, ticket):
    m = re.search(r"BLOCKED_BY:\s*(.+?)(?=\s+·\s|$)", rest)
    if not m:
        return []
    has_ticket = bool(ticket) and ticket.lower() != "none"
    out, seen = [], set()
    for dep in dep_pattern(ticket).findall(m.group(1)):
        if has_ticket and re.fullmatch(r"T\d+", dep):
            dep = f"{ticket}-{dep}"
        if dep not in seen:
            seen.add(dep)
            out.append(dep)
    return out


def check_dependencies(tasks, rests, later_part):
    """A dependency that silently drops would run a dependent task in parallel."""
    known = {t["id"] for t in tasks}
    number = lambda tid: int(m.group(1)) if (m := re.search(r"T(\d+)$", tid)) else 0
    # A later part numbers on from the earlier one, so a lower number is a finished task elsewhere.
    first = min(map(number, known), default=0) if later_part else 0
    for t, rest in zip(tasks, rests):
        m = re.search(r"BLOCKED_BY:\s*(.+?)(?=\s+·\s|$)", rest)
        if m and re.search(r"(?<![A-Za-z0-9_])T\d+\s*(?:-|–|—|\.\.)\s*(?:[A-Za-z0-9]+-)*T\d+", m.group(1)):
            die(f"{t['id']}: BLOCKED_BY range is not supported, list each task id: {m.group(1).strip()}")
        unknown = [d for d in t["blocked_by"] if d not in known and number(d) >= first]
        if unknown:
            die(f"{t['id']}: BLOCKED_BY names unknown task(s): {', '.join(unknown)}")


def paths_overlap(a, b):
    """Conservative: equal, folder containing file, glob folder, or bare name of the same file."""
    def base(path):
        parts = []
        for part in path.split("/"):
            if "*" in part or "?" in part:
                break
            parts.append(part)
        return "/".join(parts)

    x, y = base(a), base(b)
    if not x or not y or x == y or x.startswith(y + "/") or y.startswith(x + "/"):
        return True
    return ("/" not in a or "/" not in b) and posixpath.basename(a) == posixpath.basename(b)


def parse_tasks(lines, ticket, later_part=False):
    tasks, rests = [], []
    for ln in lines:
        m = TASK.match(ln)
        if not m:
            continue
        rest = m["rest"]
        files = extract_files(rest)
        rests.append(rest)
        tasks.append({
            "id": m["id"],
            "done": m["box"] != " ",
            "track": extract_track(rest, files),
            "files": files,
            "blocked_by": extract_blocked_by(rest, ticket),
        })
    check_dependencies(tasks, rests, later_part)
    return tasks


def filter_for_task(tasks, target_id, include_all):
    by_id = {t["id"]: t for t in tasks}
    if target_id not in by_id:
        die(f"task `{target_id}` not found in plan")
    keep = set()
    stack = [target_id]
    while stack:
        tid = stack.pop()
        if tid in keep or tid not in by_id:
            continue
        t = by_id[tid]
        if not include_all and t["done"]:
            continue
        keep.add(tid)
        for dep in t["blocked_by"]:
            if dep in by_id and dep not in keep:
                stack.append(dep)
    return [t for t in tasks if t["id"] in keep]


def build_waves(tasks):
    active_ids = {t["id"] for t in tasks}
    remaining = list(tasks)
    placed = set()
    waves = []
    while remaining:
        wave = []
        wave_files = set()
        for t in remaining:
            deps = [b for b in t["blocked_by"] if b in active_ids]
            if not all(b in placed for b in deps):
                continue
            # A task that names no file may touch anything, so it runs alone.
            if wave and (not t["files"] or not wave_files):
                continue
            if any(paths_overlap(a, b) for a in t["files"] for b in wave_files):
                continue
            wave.append(t)
            wave_files |= set(t["files"])
        if not wave:
            stuck = ", ".join(t["id"] for t in remaining)
            die(f"dependency cycle detected among tasks: {stuck}")
        waves.append(wave)
        placed |= {t["id"] for t in wave}
        remaining = [t for t in remaining if t["id"] not in placed]
    return waves


def format_text(mode, waves):
    lines = [mode]
    for idx, wave in enumerate(waves, 1):
        parts = [f"{t['id']} ({t['track']}) [{', '.join(t['files'])}]" for t in wave]
        lines.append(f"Wave {idx}: {' | '.join(parts)}")
    return "\n".join(lines)


def format_json(mode, waves):
    payload = {
        "mode": mode,
        "waves": [
            [
                {
                    "id": t["id"],
                    "track": t["track"],
                    "files": t["files"],
                    "blocked_by": t["blocked_by"],
                }
                for t in wave
            ]
            for wave in waves
        ],
    }
    return json.dumps(payload, indent=2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", help="path to the smart-plan Markdown (.md) file")
    ap.add_argument("--all", action="store_true", help="include ticked [x] tasks as well as unticked [ ] tasks")
    ap.add_argument("--json", action="store_true", help="output wave plan as JSON")
    ap.add_argument("--task", help="filter to this task ID and its transitive unticked BLOCKED_BY dependencies")
    args = ap.parse_args()

    plan = Path(args.plan).resolve()
    try:
        is_md = plan.is_file() and plan.suffix.lower() == ".md"
    except OSError as e:
        die(f"cannot access {plan}: {e}")
    if not is_md:
        die(f"{plan} is not a Markdown (.md) file")

    try:
        text = plan.read_text(errors="ignore")
    except OSError as e:
        die(f"cannot read {plan}: {e}")
    secs = sections(text)
    if "Tasks" not in secs:
        die(f"{plan.name} has no `## Tasks` section")

    h = header(text)
    tasks = parse_tasks(secs["Tasks"], h.get("Ticket", "none"), "Part" in h or "Follows" in h)
    if not tasks:
        die(f"{plan.name} has no task lines under `## Tasks`")

    if args.task:
        selected = filter_for_task(tasks, args.task, args.all)
    elif args.all:
        selected = tasks
    else:
        selected = [t for t in tasks if not t["done"]]

    waves = build_waves(selected)
    mode = "PARALLEL" if any(len(w) >= 2 for w in waves) else "SERIAL_ONLY"

    if args.json:
        print(format_json(mode, waves))
    else:
        print(format_text(mode, waves))


if __name__ == "__main__":
    main()
