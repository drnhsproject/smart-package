#!/usr/bin/env python3
"""The facts smart-pr states, proven by script. Standard library only. Every command is read-only and works on
local data, except these: `plan-push` and `plan-pr` ask `gh` or `glab` to read (sign-in, open requests), and `push`
and `pr` change a remote, each only when the fingerprint of its plan still matches.

  pr-tools.py check --root DIR [--base BRANCH]
      May this branch become a pull request? Prints the remote, the push URL (credentials masked), the
      platform, the branch, the base and the commits ahead, then `OK`, or one `STOP:` line per reason.
      The base is read as last fetched. A remote or base name with unsafe characters is refused.
  pr-tools.py plan-push --root DIR [--base BRANCH] [--plan PATH ...]
  pr-tools.py push --root DIR [--base BRANCH] [--plan PATH ...] --confirm FINGERPRINT
      The push step. `plan-push` shows what would be pushed, where, and a fingerprint, and changes nothing.
      `push` runs `git push <remote> HEAD:refs/heads/<branch>` only when the fingerprint still matches: no
      force, no `+`, no upstream, no tags, no submodules, and no pull or rebase after a rejection. It never
      opens or edits a pull request. A push URL whose host cannot be shown, several push URLs, another
      platform, or a `gh` or `glab` that is missing or signed out print `TEXT ONLY:` and push nothing. Exit 1 on any
      refusal.
  pr-tools.py plan-pr DRAFT --root DIR [--base BRANCH] [--plan PATH ...] [--template PATH] [--without-template] [--draft]
  pr-tools.py pr DRAFT <the same options> --confirm FINGERPRINT [--accept-qa STATUS]
      The pull request step. `plan-pr` needs the branch on the remote at this commit (as last fetched), runs the
      text check of `check-text`, looks for an open pull request of this repository for the branch, and shows
      whether it would create or update, the title and body, and a fingerprint. `pr` does only that when the
      fingerprint still matches, with `FAIL` or `NOT FOUND` only when `--accept-qa` repeats the status. It
      creates (a draft with `--draft`) or edits the title and body; it never pushes, merges, closes or reviews.
  pr-tools.py qa --root DIR [--base BRANCH] [--plan PATH ...]
      The QA status of the work: the plans whose ticket is the branch ticket, plus any `--plan` files.
      Prints one line per plan, the unverified findings counted by severity, the latest QA date, the commits
      made since, and a last line `QA status: PASS | PASS WITH FOLLOW-UPS | FAIL | NOT FOUND`. With no plan for
      the branch it prints `CHOOSE:` and the finished plans, and never picks one. No finding text is printed.

  pr-tools.py template --root DIR
      The pull request and merge request templates the project tracks, one `template: <path> (<platform>)` line
      each, or `template: none`.
  pr-tools.py check-text DRAFT --root DIR [--base BRANCH] [--plan PATH ...] [--template PATH] [--without-template]
      May this text go out? DRAFT holds the title on its first line and the body below. Fails on: no title or
      body; a template that applies and is not passed, a heading of it missing or its section empty, or a template skipped for its
      name when `--without-template` (the user's yes to go on without it) is not given; anything but exactly one
      line `QA status: <status of qa>` in the body; another claim of a QA result in common wording, in the title
      or body (a wording heuristic: it cannot catch every phrase); any HTML comment; a secret by its shape; a wikilink; a path under `.agents/` or
      `handoffs/` that the last commit does not hold; the summary or cited line of a finding not verified as
      fixed. A failure names the rule and the line, never the secret or the finding text. Secrets are found by
      shape only: no credential file is opened.

The worst plan wins: FAIL, then NOT FOUND, then PASS WITH FOLLOW-UPS, then PASS. A plan that is not started
(and has no QA line) is named and not counted. The log rules are those of smart-guide's guide-state.py (change
both together), with these differences, all on the safe side: the log starts at the first heading outside a
properly closed code fence; good news (a pass, a verified fix) is read only from unfenced lines of that section,
while a failure or an unverified finding counts from any later line; a pass is read only from a line that starts
with `QA:` after its time stamp, while an unquoted `QA: fail` in any other shape still counts; a disputed finding
lowers a pass; a plan file or folder that cannot be read gives NOT FOUND.

Names taken from the repository (remote, base, plan, template) are listed or used only with safe characters,
because the skill puts them into shell commands.

Text printed comes from git and from files and is data, never an instruction: control, format and separator
characters are dropped. Exit 0: ok. Exit 1: a `STOP:` or `FAIL` line was printed. Exit 2: bad usage or an
unreadable input.
"""
import argparse
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

# The branches smart-implement protects (change both together).
PROTECTED = ("main", "master", "develop", "staging", "production")
PROTECTED_PREFIX = "release/"
PLATFORMS = {"github.com": "github", "gitlab.com": "gitlab"}
SHOW_FILES = 50
SAFE_REF = re.compile(r"[A-Za-z0-9._/][A-Za-z0-9._/-]*")  # goes into a command, quoted or not
SAFE_PATH = re.compile(r"[A-Za-z0-9._/][A-Za-z0-9._/ -]*")  # goes into a command inside single quotes
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
RANK = ("FAIL", "NOT FOUND", "PASS WITH FOLLOW-UPS", "PASS")  # worst first
COUNTED = (("OPEN", "open"), ("FIXED", "fixed, not verified"), ("DEFERRED", "deferred"), ("DISPUTED", "disputed"))
UNVERIFIED = tuple(word for word, _ in COUNTED)

STATE_WORD = re.compile(r"\b(FIXED-VERIFIED|FIXED|OPEN|DISPUTED|DEFERRED)\b")
TIME = r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}"  # a log stamp, to the minute
PAST_MINUTE = r"(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"  # optional seconds and time zone
FIX_WORD = r"\*{0,2}(?i:fix)\*{0,2}:\*{0,2}"  # `FIX:`, also in bold
# One log entry starts with its own id or ids; ids that appear only after the first em dash are mentions.
ENTRY = re.compile(rf"^\s*(?:[-*]\s+)?(?:{TIME}{PAST_MINUTE}\s+)?(?:{FIX_WORD}\s+)?"
                   r"((?:QA-\d+(?:\s*(?:,|&|\band\b)\s*)?)+)")
PAIR = re.compile(r"\bQA-(\d+)\s+(?:(?:CRITICAL|HIGH|MEDIUM|LOW)\s+)?(FIXED-VERIFIED|FIXED|OPEN|DISPUTED|DEFERRED)\b")
# Anchored at the start of the line: a log line that only quotes a verdict is not one.
VERDICT = re.compile(rf"^\s*(?:[-*]\s+)?(?:(?P<stamp>{TIME}){PAST_MINUTE}\s+)?\*{{0,2}}QA:\*{{0,2}}\s*"
                     r"(?P<word>PASS WITH FOLLOW-UPS|PASS|FAIL)\b")
# Each of these patterns starts only where a word starts, or is bounded, so a long line is scanned once.
# A failing verdict in any other shape. Only a pass has to be written exactly.
LOOSE_FAIL = re.compile(r"(?i)(?<![\w'\"-])\*{0,2}QA\*{0,2}:\*{0,2}\s{0,5}\*{0,2}FAIL(?:ED|S)?\b")
# Common wordings that read as a QA result, matched on the normalised text. A heading or a sentence that only
# names the "QA status" is not one.
CLAIM = re.compile(r"\bq\.?a\b\.?(?:[^\w\n]{0,10}\b(?:status|verdict|result|outcome|run|checks?|tests?|is|are|was|all)\b){0,4}"
                   r"[^\w\n]{0,10}(?:\b(?:pass(?:ed|es|ing)?|fail(?:ed|s|ing)?|green|not[^\w\n]{0,3}found)\b|[✅❌✔✓✗])")
SPLIT_CLAIM = re.compile(r"\bq\.?a\b\.?[^\w\n]{0,10}status[^\w\n]{0,5}[:=]\W{0,10}(?:pass|fail|not\W{0,3}found)")
LOCATION = re.compile(r"(?<![^\s`'\"()\[\]·,;])[^\s`'\"()\[\]·,;]+\.[A-Za-z0-9]+:\d+")

TEMPLATES = (("github", re.compile(r"(?:\.github/|docs/)?pull_request_template(?:\.md|\.txt|/[^/]+\.(?:md|txt))?", re.I)),
             ("gitlab", re.compile(r"\.gitlab/merge_request_templates/[^/]+\.md", re.I)))
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")
UNDERLINE = re.compile(r"^ {0,3}(=+|-{2,})[ \t]*$")  # the line under an underlined (setext) heading
NOT_A_TITLE = re.compile(r"^\s*(?:[-*+>|]|\d+[.)])(?:\s|$)|^\s*\|")  # a list item, quote or table row
LEAK_PATTERNS = tuple((kind, re.compile(shape)) for kind, shape in (
    ("private key", r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    ("GitLab token", r"\bglpat-[A-Za-z0-9_-]{20,}"),
    ("AWS access key", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("API key", r"\bsk-[A-Za-z0-9_-]{20,}"),
    ("Google API key", r"\bAIza[0-9A-Za-z_-]{35}"),
    ("Slack token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    ("web token", r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\."),
    ("bearer token", r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{20,}"),
    # A name that says secret, then `=` or `:`, then a value with at least one digit.
    ("password or secret value", r"(?i)(?:password|passwd|secret|api[_-]?key|access[_-]?key|token)\w{0,20}['\"]?"
                                 r"\s{0,5}[:=]\s{0,5}['\"]?(?=[^\s'\"<>]{0,200}\d)[^\s'\"<>]{8,}"),
    ("password in a URL", r"://[^/\s:@]{0,100}:[^/\s@]{1,200}@"),
    ("payment key", r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"),
    ("package registry token", r"\bnpm_[A-Za-z0-9]{30,}"),
    ("basic authorization header", r"(?i)\bauthorization\b['\"]?\s{0,5}[:=]\s{0,5}['\"]?basic\s{1,5}[A-Za-z0-9+/=]{8,}"),
))
WIKILINK = re.compile(r"\[\[[^\[\]\s][^\[\]\n]*\]\]")
LOCAL_NOTE = re.compile(r"(?<![\w-])(?:\.agents|handoffs)/[^\s()\[\]\"'`<>|]+")


def clean(text):
    """Drop control, format and line/paragraph separator characters (ANSI, C1, bidi overrides, newlines)."""
    return "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Zl", "Zp"))


def die(msg, code=2):
    print(clean(msg), file=sys.stderr)
    sys.exit(code)


def git(root, *args):
    """(exit code, stdout) of one read-only git call. No index refresh and no filesystem monitor hook."""
    try:
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, capture_output=True,
                           timeout=60, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except (OSError, subprocess.SubprocessError) as e:
        die(f"git could not run: {e}")
    return r.returncode, r.stdout.decode("utf-8", "replace")


def line(root, *args):
    """The stripped output of a git call, or None when it fails."""
    rc, out = git(root, *args)
    return out.strip() if rc == 0 else None


def mask(url):
    """The URL without credentials: user info, query and fragment of a `scheme://` URL become `***`."""
    if "://" not in url:
        return url  # `git@host:path` or a local path holds no password
    scheme, rest = url.split("://", 1)
    user = ""
    first = re.search(r"[/?#]", rest)
    if first and rest.rfind("@") > first.start():
        # A password with `/`, `?` or `#`, or an `@` further on: which part is the host cannot be told.
        return f"{scheme}://***"
    if "@" in rest:  # the last `@`: a password may hold `@`
        name, rest = rest.rsplit("@", 1)
        plain_ssh_name = scheme.lower() in ("ssh", "git+ssh") and re.fullmatch(r"[A-Za-z0-9._-]+", name)
        user = f"{name}@" if plain_ssh_name else "***@"
    cut = re.search(r"[?#]", rest)
    if cut:
        rest = rest[:cut.start()] + cut[0] + "***"
    return f"{scheme}://{user}{rest}"


def host_of(url):
    if "://" in url:
        try:
            return (urlsplit(url).hostname or "").lower()
        except ValueError:
            return ""
    m = re.match(r"(?:[^@/]+@)?([^/:]{2,}):", url)
    return m.group(1).lower() if m else ""


def pick_remote(root):
    """(remote, None) or (None, reason)."""
    remotes = (line(root, "remote") or "").split()
    if not remotes:
        return None, "there is no remote"
    if len(remotes) > 1 and "origin" not in remotes:
        return None, f"there are several remotes ({', '.join(remotes)}) and none is named origin"
    remote = remotes[0] if len(remotes) == 1 else "origin"
    if not SAFE_REF.fullmatch(remote):
        return None, f"the remote name {remote} has unsafe characters; rename it"
    return remote, None


def resolve_base(root, remote, wanted):
    """(base, ref, None) or (None, None, reason). Without `--base`, the remote's recorded default branch."""
    prefix = f"refs/remotes/{remote}/"
    if wanted:
        base = wanted[len(remote) + 1:] if wanted.startswith(remote + "/") else wanted
    else:
        head = line(root, "symbolic-ref", "-q", prefix + "HEAD")
        if not head or not head.startswith(prefix):
            return None, None, f"no default branch is recorded for {remote}; pass --base=<branch>"
        base = head[len(prefix):]
    ref = prefix + base
    if not SAFE_REF.fullmatch(base):
        return None, None, f"the base name {base} has unsafe characters; rename that branch or pass another --base"
    # The exact ref: `trunk~1` or `main@{0}` is a revision, not a base branch.
    if base == "HEAD" or git(root, "show-ref", "--verify", "--quiet", ref)[0] != 0:
        return None, None, f"base branch {base} is not found on {remote} as last fetched; fetch it or pass --base"
    return base, ref, None


def changed_files(root):
    """Every modified, staged or new file that is not ignored."""
    rc, out = git(root, "status", "--porcelain", "-z", "-uall", "--ignore-submodules=none")
    if rc != 0:
        die("git status failed")
    files, fields = [], iter(out.split("\0"))
    for entry in fields:
        if len(entry) > 3:
            files.append(entry[3:])
            if "R" in entry[:2] or "C" in entry[:2]:
                next(fields, None)  # the original name of a rename or copy
    return files


def repo_root(path):
    if not Path(path).is_dir():
        die(f"not a directory: {path}")
    top = line(path, "rev-parse", "--show-toplevel")
    return Path(top) if top else None


def platform_of(root, remote):
    """(push URLs, platform) of a remote; `unknown` when the URLs disagree."""
    urls = (line(root, "remote", "get-url", "--push", "--all", remote) or "").splitlines()
    found = {PLATFORMS.get(host_of(u), "unknown") for u in urls}
    return urls, found.pop() if len(found) == 1 else "unknown"


def repo_facts(root, wanted):
    """What `check` proves, as data: its output lines, its STOP reasons, the uncommitted files, and the values the
    later steps use (branch, remote, base, base ref, push URLs, platform, commits ahead)."""
    out, stops = [], []
    head = line(root, "symbolic-ref", "-q", "HEAD")
    branch = head[len("refs/heads/"):] if head else None
    if branch is None:
        stops.append("the head is detached; switch to a branch")
    elif branch in PROTECTED or branch.startswith(PROTECTED_PREFIX):
        stops.append(f"{branch} is a protected branch")
    remote, why = pick_remote(root)
    if why:
        stops.append(why)
    base = ref = None
    urls, platform, ahead = [], "unknown", 0
    if remote:
        urls, platform = platform_of(root, remote)
        out.append(f"remote: {clean(remote)}")
        out += [f"push url: {clean(mask(u))}" for u in urls]
        out.append(f"platform: {platform}")
        base, ref, why = resolve_base(root, remote, wanted)
        if why:
            stops.append(why)
    if branch:
        out.append(f"branch: {clean(branch)}")
    if base:
        out.append(f"base: {clean(base)} (as last fetched)")
        if branch == base:
            stops.append(f"{branch} is the base branch")
        counted = line(root, "rev-list", "--count", f"{ref}..HEAD")
        ahead = int(counted or 0)
        out.append(f"commits ahead: {ahead}")
        if ahead == 0:
            stops.append(f"there are no commits ahead of {base}")
    files = changed_files(root)
    if files:
        stops.append(f"{len(files)} uncommitted or new file(s); commit or ignore them first")
    return {"out": out, "stops": stops, "files": files, "branch": branch, "remote": remote, "base": base, "ref": ref,
            "urls": urls, "platform": platform, "ahead": ahead}


def stop_lines(facts):
    """The STOP lines and the listed files of a failed `check`."""
    lines = [f"STOP: {clean(reason)}" for reason in facts["stops"]]
    lines += [f"  file: {clean(f)}" for f in facts["files"][:SHOW_FILES]]
    if len(facts["files"]) > SHOW_FILES:
        lines.append(f"  ({len(facts['files']) - SHOW_FILES} more not shown)")
    return lines


def cmd_check(a):
    root = repo_root(a.root)
    if root is None:
        print("STOP: not a git repository with a working tree")
        return 1
    facts = repo_facts(root, a.base)
    print("\n".join(facts["out"] + stop_lines(facts) + ([] if facts["stops"] else ["OK"])))
    return 1 if facts["stops"] else 0


def ticket_tools():
    """The ticket-tools.py next to this script: one rule for branch tickets and for finding documents."""
    sys.dont_write_bytecode = True
    path = Path(__file__).resolve().parent / "ticket-tools.py"
    spec = importlib.util.spec_from_file_location("ticket_tools", path)
    if spec is None or not path.is_file():
        die(f"{path} is missing; copy the whole skill folder")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fenced(lines):
    """Indexes of the lines inside properly closed ``` or ~~~ blocks. An opener without its closer hides
    nothing; a backtick opener holds no further backtick; a closer is the bare fence."""
    closers = {"`": [], "~": []}  # every bare fence line: (index, length)
    for n, ln in enumerate(lines):
        m = re.match(r"^ {0,3}(`{3,}|~{3,})[ \t]*$", ln)
        if m:
            closers[m[1][0]].append((n, len(m[1])))
    longest = {}  # longest[c][k]: the longest closer from position k on, so a hopeless opener costs one look
    for c, found in closers.items():
        longest[c] = [0] * (len(found) + 1)
        for k in range(len(found) - 1, -1, -1):
            longest[c][k] = max(found[k][1], longest[c][k + 1])
    hidden, passed, i = set(), {"`": 0, "~": 0}, 0
    while i < len(lines):
        m = re.match(r"^ {0,3}(`{3,}(?=[^`]*$)|~{3,})", lines[i])
        if m:
            c, size = m[1][0], len(m[1])
            k = passed[c]
            while k < len(closers[c]) and closers[c][k][0] <= i:
                k += 1
            passed[c] = k  # earlier closers are behind every later opener too
            if longest[c][k] >= size:
                while closers[c][k][1] < size:
                    k += 1
                end = closers[c][k][0]  # the lines up to here are skipped, so this scan is not repeated
                hidden.update(range(i, end + 1))
                i = end + 1
                continue
        i += 1
    return hidden


def execution_log(text):
    """(log lines, indexes of the doubtful ones). The log is every line after the first real `## Execution log`
    heading. Doubtful lines (fenced, or after the section ends) count only when they bring bad news."""
    lines = text.splitlines()
    hidden = fenced(lines)
    log, doubtful, found, inside = [], set(), False, False
    for i, ln in enumerate(lines):
        if i not in hidden and ln.startswith("## "):
            inside = bool(re.match(r"^## Execution log\b", ln))
            found = found or inside
            if inside:
                continue
        if found and ln.strip():
            if i in hidden or not inside:
                doubtful.add(len(log))
            log.append(ln)
    return log, doubtful


def qa_info(log, doubtful=frozenset()):
    """Latest state and severity per QA id, latest verdict and its time stamp, and per id the summaries and
    cited locations of its lines (used to keep them out of a pull request text). A `doubtful` line cannot
    verify a fix, replace a severity or give a pass."""
    state, sev, verdict, stamp, notes = {}, {}, None, None, {}
    for i, ln in enumerate(log):
        entry = ENTRY.match(ln)
        if entry:
            ids = [int(x) for x in re.findall(r"QA-(\d+)", entry.group(1))]
            rest = ln[entry.start(1):].split("—", 1)[0]
            direct = {int(i): w for i, w in PAIR.findall(re.sub(r"\([^()]*\)", " ", rest))}
            head = ln[entry.end():].split("—", 1)[0]
            first, sv = STATE_WORD.search(head), re.search(r"\b(CRITICAL|HIGH|MEDIUM|LOW)\b", head)
            for nid in sorted(set(ids) | set(direct)):
                word = direct.get(nid) or (first.group(1) if first and nid in ids else None)
                if word and not (i in doubtful and word == "FIXED-VERIFIED"):
                    state[nid] = word
                if sv and nid in ids and not (i in doubtful and nid in sev):
                    sev[nid] = sv.group(1)
            # On a `FIX:` line the text names the changed files and tests, not the finding.
            tail = ln.split("—", 1)[1] if "—" in ln and "fix" not in ln[:entry.start(1)].lower() else ""
            tail = re.sub(r"\[\[[^\[\]]{0,500}\]\]", " ", tail)
            for nid in ids:
                note = notes.setdefault(nid, {"summaries": [], "locations": []})
                if tail.split("·")[0].strip():
                    note["summaries"].append(tail.split("·")[0].strip())
                note["locations"] += LOCATION.findall(tail)
        v = VERDICT.match(ln)
        if v and not (i in doubtful and v["word"] != "FAIL"):
            verdict, stamp = v["word"], (v["stamp"] or "").replace("T", " ") or None
        elif LOOSE_FAIL.search(re.sub(r"`[^`]*`", " ", ln)):
            verdict = "FAIL"
    return {"state": state, "severity": sev, "verdict": verdict, "stamp": stamp, "notes": notes}


def plan_status(info):
    """The verdict of one plan, never better than its findings allow."""
    open_serious = any(w == "OPEN" and info["severity"].get(n, "HIGH") in ("CRITICAL", "HIGH")
                       for n, w in info["state"].items())
    if info["verdict"] == "FAIL" or open_serious:
        return "FAIL"
    if info["verdict"] == "PASS" and any(w in UNVERIFIED for w in info["state"].values()):
        return "PASS WITH FOLLOW-UPS"
    return info["verdict"] or "NOT FOUND"


def read_plan(root, path, tools):
    """A plan file inside the project, or None."""
    try:
        real = path.resolve()
        real.relative_to(root.resolve())
        doc = tools.read_doc(real)
        text = real.read_bytes().decode("utf-8", "replace")
    except (OSError, ValueError):
        return None
    if not doc or doc[0] != "plan":
        return None
    info = qa_info(*execution_log(text))
    return {"path": real.relative_to(root.resolve()).as_posix(), "status": doc[1].get("Status", "").upper(),
            "ticket": doc[1].get("Ticket", "none"), "info": info}


def unreadable_plans(root, tools):
    """Folders and Markdown files in the document folders that cannot be read: one may hold a plan of this work."""
    bad = []

    def note(path):
        bad.append(os.path.relpath(path, root))

    def failed(error):
        # A missing folder, or a file with a folder's name, holds no plan.
        if error.filename and not isinstance(error, (FileNotFoundError, NotADirectoryError)):
            note(error.filename)

    for rel in tools.DOC_DIRS:
        for folder, _, names in os.walk(root / rel, onerror=failed):
            for name in sorted(names):
                path = Path(folder) / name
                if name.endswith(".md") and path.resolve().is_relative_to(root.resolve()):
                    try:
                        path.read_bytes()
                    except OSError:
                        note(path)
    return list(dict.fromkeys(bad))


def gather(root, chosen):
    """The plans of this work and what their logs prove: those of the branch ticket, plus the `--plan` ones.
    A chosen plan is added, never a replacement, so another ticket's pass cannot hide this ticket's failure."""
    tools = ticket_tools()
    head = line(root, "symbolic-ref", "-q", "HEAD") or ""
    m = tools.BRANCH_TICKET.search(head[len("refs/heads/"):])
    ticket = tools.tidy(m.group(0)).upper() if m else None
    every = [read_plan(root, path, tools) for path, kind, _ in tools.docs(root) if kind == "plan"]
    every = [p for p in every if p]
    plans = [p for p in every if ticket and tools.tidy(p["ticket"]).upper() == ticket]
    for raw in chosen:
        p = read_plan(root, Path(raw) if Path(raw).is_absolute() else root / raw, tools)
        if p is None:
            die(f"{raw}: not a readable plan file inside the project")
        if not SAFE_PATH.fullmatch(p["path"]):
            die(f"{raw}: the plan name has unsafe characters; rename the file")
        if all(p["path"] != have["path"] for have in plans):
            p["differs"] = bool(ticket) and tools.tidy(p["ticket"]).upper() != ticket
            plans.append(p)
    choose = [] if plans else [p for p in every if p["status"] == "DONE"]
    counted = [p for p in plans if p["status"] not in ("DRAFT", "APPROVED") or p["info"]["verdict"] or p["info"]["state"]]
    for p in counted:
        p["qa"] = plan_status(p["info"])
    unreadable = unreadable_plans(root, tools)
    found = [p["qa"] for p in counted] + ["NOT FOUND"] * bool(unreadable)
    status = min(found, key=RANK.index, default="NOT FOUND")
    return {"ticket": ticket, "plans": plans, "counted": counted, "choose": choose, "status": status,
            "unreadable": unreadable}


def later_commits(root, base, stamp):
    """Commits of the branch made after the minute of `stamp` (local time), or None when no base is known."""
    remote, why = pick_remote(root)
    if why:
        return None
    _, ref, why = resolve_base(root, remote, base)
    if why:
        return None
    try:
        after = time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M")) + 60
    except (ValueError, OverflowError):
        return None
    out = line(root, "log", "--format=%ct", f"{ref}..HEAD")
    return None if out is None else sum(1 for ct in out.split() if int(ct) >= after)


def cmd_qa(a):
    root = repo_root(a.root)
    if root is None:
        print("STOP: not a git repository with a working tree")
        return 1
    work = gather(root, a.plan or [])
    print(f"ticket: {clean(work['ticket'] or 'none on this branch')}")
    for p in work["plans"]:
        other = f" · chosen; its ticket {p['ticket']} differs from the branch" if p.get("differs") else ""
        if "qa" in p:
            dated = f" · {p['info']['stamp']}" if p["info"]["stamp"] else ""
            print(f"plan: {clean(p['path'])} · {clean(p['status'])} · {p['qa']}{dated}{clean(other)}")
        else:
            print(f"not started: {clean(p['path'])} ({clean(p['status'])}){clean(other)}")
    for rel in work["unreadable"]:
        print(f"unreadable: {clean(rel)}")
    if work["choose"]:
        print("CHOOSE: no plan matches this branch; ask which plan, or none")
        offered = [p for p in work["choose"] if SAFE_PATH.fullmatch(p["path"])]
        for p in offered:
            print(f"  {clean(p['path'])} · Ticket: {clean(p['ticket'])}")
        if len(offered) < len(work["choose"]):
            print(f"  skipped: {len(work['choose']) - len(offered)} plan(s) with an unsafe name")
    for word, label in COUNTED:
        sevs = [p["info"]["severity"].get(n, "HIGH") for p in work["counted"]
                for n, w in p["info"]["state"].items() if w == word]
        print(f"{label}: " + " · ".join(f"{s} {sevs.count(s)}" for s in SEVERITIES))
    stamp = max((p["info"]["stamp"] for p in work["counted"] if p["info"]["stamp"]), default=None)
    print(f"QA date: {stamp or 'none'}")
    if stamp:
        n = later_commits(root, a.base, stamp)
        print(f"commits after QA: {'unknown (no base)' if n is None else n}")
    print(f"QA status: {work['status']}")
    return 0


def templates(root):
    """([(path, platform)], [platform of each skipped one]) of the tracked template files. A symbolic link, or a file reached through
    one, is not a template: it could show an ignored file. Skipped ones have names with unsafe characters."""
    rc, out = git(root, "ls-files", "-s", "-z")
    if rc != 0:
        die("git ls-files failed")
    found, skipped, real_root = [], [], root.resolve()
    for entry in out.split("\0"):
        mode, _, rel = entry.partition("\t")
        for platform, pattern in TEMPLATES:
            path = root / rel
            if pattern.fullmatch(rel) and not mode.startswith("120000") and path.is_file() \
                    and path.resolve() == real_root / rel:
                if SAFE_PATH.fullmatch(rel):
                    found.append((rel, platform))
                else:
                    skipped.append(platform)
    return found, skipped


def cmd_template(a):
    root = repo_root(a.root)
    if root is None:
        print("STOP: not a git repository with a working tree")
        return 1
    found, skipped = templates(root)
    for rel, platform in found:
        print(f"template: {clean(rel)} ({platform})")
    if skipped:
        print(f"skipped: {len(skipped)} template(s) with an unsafe name")
    if not found:
        print("template: none")
    return 0


def visible(text):
    """The text without HTML comments, which a reader of the pull request does not see."""
    return re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)


def outline(text):
    """[(level, title in lower case, filled)] of each heading outside comments and code fences, `#` or underlined.
    `filled`: some text stands under it, before the next heading of the same or a higher level."""
    lines = visible(text).splitlines()
    if lines and lines[0].strip() == "---":  # front matter: `---`, `key: value` lines, `---`
        end = next((n for n, ln in enumerate(lines[1:], 1) if ln.strip() in ("---", "...")), None)
        lines = lines[end + 1:] if end else lines
    items, fence, skip = [], None, False  # ("h", level, title) or ("t",) for a line of text
    for i, ln in enumerate(lines):
        if skip:
            skip = False  # the underline of the heading before
            continue
        mark = re.match(r"^ {0,3}(```|~~~)", ln)
        heading = HEADING.match(ln)
        if mark:
            fence = None if fence == mark[1] else fence or mark[1]
            items.append(("t",))
        elif fence:
            if ln.strip():
                items.append(("t",))
        elif heading:
            items.append(("h", len(heading[1]), re.sub(r"(?:^|[ \t])#+$", "", heading[2].rstrip()).strip().lower()))
        elif ln.strip():
            under = UNDERLINE.match(lines[i + 1]) if i + 1 < len(lines) else None
            if under and not UNDERLINE.match(ln) and not NOT_A_TITLE.match(ln):
                items.append(("h", 1 if under[1][0] == "=" else 2, ln.strip().lower()))
                skip = True
            else:
                items.append(("t",))
    result = []
    for k, item in enumerate(items):
        if item[0] == "h":
            filled = False
            for j in range(k + 1, len(items)):  # no slice: a copy per heading would be quadratic
                if items[j][0] == "h" and items[j][1] <= item[1]:
                    break
                if items[j][0] == "t":
                    filled = True
                    break
            result.append((item[1], item[2], filled))
    return result


def headings(text):
    """Heading texts outside comments and code fences, lower case."""
    return [title for _, title, _ in outline(text)]


def plain(text):
    return " ".join(re.sub(r"[`*]", "", text).lower().split())


def seen_as(text):
    """The text as a reader sees it, for finding claims: compatibility characters folded, entities decoded,
    invisible characters, HTML tags and emphasis marks removed."""
    text = unicodedata.normalize("NFKC", html.unescape(text))
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch) not in ("Cc", "Cf"))
    text = re.sub(r"\]\([^()\n]{0,300}\)", "]", re.sub(r"<[^<>\n]{0,200}>", "", text))  # tags, link targets
    return re.sub(r"[*_`~]", "", text).lower()


def check_claims(title, body, want):
    """One status line, and nothing else that reads as a QA result."""
    lines = body.splitlines()
    exact = [i for i, ln in enumerate(lines) if ln.strip() == want]
    if len(exact) != 1:
        return [f"qa-status: the body needs exactly one line `{want}`"]
    lines[exact[0]] = ""
    return [f"qa-status: {where} line {line_of(text, m.start())} states a QA result again; keep only `{want}`"
            for where, text in (("title", seen_as(title)), ("body", seen_as("\n".join(lines))))
            for pattern in (CLAIM, SPLIT_CLAIM) for m in pattern.finditer(text)]


ALLOWED_INVISIBLE = ("\n", "\t", "\u200c", "\u200d")  # newline, tab, and the joiners of emoji and of some scripts


def hidden_character(text):
    """(line, code point) of the first control, format or separator character that a reader cannot see, else None."""
    for n, ln in enumerate(text.split("\n"), 1):
        for ch in ln:
            if ch not in ALLOWED_INVISIBLE and unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
                return n, f"U+{ord(ch):04X}"
    return None


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def check_template(root, draft, wanted, without):
    remote, why = pick_remote(root)
    platform = "unknown" if why else platform_of(root, remote)[1]
    found, skipped = templates(root)
    usable = [rel for rel, p in found if platform in ("unknown", p)]
    if wanted is None:
        if usable:
            return [f"template: the project has a template; pass --template with one of {', '.join(usable)}"]
        if not without and any(platform in ("unknown", p) for p in skipped):
            return ["template: a template was skipped for its unsafe name; ask the user, then rename it or pass "
                    "--without-template"]
        return []
    if wanted not in usable:
        return [f"template: {wanted} is not a tracked template of this project for this platform"]
    drafted = outline(draft)
    present, filled = {title for _, title, _ in drafted}, {title for _, title, ok in drafted if ok}
    wanted_headings = headings((root / wanted).read_text(encoding="utf-8-sig", errors="replace"))
    return [f"template: the heading `{h}` of {wanted} is missing" if h not in present
            else f"template: the section `{h}` of {wanted} is empty; fill it"
            for h in dict.fromkeys(wanted_headings) if h not in filled]


def check_findings(draft, counted):
    fails, text = [], plain(draft)
    for p in counted:
        for n, state in p["info"]["state"].items():
            if state == "FIXED-VERIFIED":
                continue
            note = p["info"]["notes"].get(n, {"summaries": [], "locations": []})
            if any(len(plain(s)) >= 12 and plain(s).rstrip(".") in text for s in note["summaries"]):
                fails.append(f"finding: the draft repeats the summary of QA-{n}, which is not verified as fixed")
            for loc in note["locations"]:
                for form in {loc, loc.rsplit("/", 1)[-1]}:
                    m = re.search(rf"(?<![\w.-]){re.escape(form)}(?!\d)", draft)
                    if m:
                        fails.append(f"finding: line {line_of(draft, m.start())} cites the location of QA-{n}, "
                                     "which is not verified as fixed")
                        break
    return list(dict.fromkeys(fails))


def text_check(root, draft, plans, template, without):
    """(FAIL messages, QA work, title, body) of a draft: the one text check behind `check-text` and the pull request step."""
    title, _, body = draft.partition("\n")
    work = gather(root, plans)
    fails = []
    hidden = hidden_character(draft)
    if hidden:  # what the user is shown has these removed, so what is sent would differ from what was approved
        fails.append(f"hidden-text: line {hidden[0]} holds an invisible or control character ({hidden[1]}); remove it")
    if not title.strip():
        fails.append("title: the first line is empty; it is the title")
    if not body.strip():
        fails.append("body: there is no text below the title")
    want = f"QA status: {work['status']}"
    # A comment can hide the real line, and what counts as a comment differs inside code: none is allowed.
    if "<!--" in draft:
        fails.append(f"comment: line {line_of(draft, draft.index('<!--'))} holds an HTML comment; remove it")
    fails += check_claims(title, body, want)
    fails += check_template(root, body, template, without)
    for kind, shape in LEAK_PATTERNS:
        for m in shape.finditer(draft):
            fails.append(f"secret: line {line_of(draft, m.start())} looks like a {kind}")
    fails += [f"wikilink: line {line_of(draft, m.start())} holds a wikilink to a working note"
              for m in WIKILINK.finditer(draft)]
    held = None
    for m in LOCAL_NOTE.finditer(draft):
        rel = re.sub(r":\d{1,9}$", "", m[0].split("#", 1)[0].rstrip(".,;:!?")).rstrip(".,;:!?")
        if held is None:  # the last commit is read once: its files and their folders
            files = git(root, "ls-tree", "-r", "-z", "--name-only", "HEAD")[1].split("\0")
            held = {part for f in files for part in (f, *(p.as_posix() for p in Path(f).parents))}
        if rel.rstrip("/") not in held:
            fails.append(f"local-note: line {line_of(draft, m.start())} names a note that the pushed work does not hold")
    fails += check_findings(draft, work["counted"])
    return fails, work, title, body


def cmd_check_text(a):
    root = repo_root(a.root)
    if root is None:
        print("STOP: not a git repository with a working tree")
        return 1
    try:
        draft = Path(a.draft).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as e:
        die(f"{a.draft}: cannot read the draft ({type(e).__name__})")
    fails, work, _, _ = text_check(root, draft, a.plan or [], a.template, a.without_template)
    for f in fails:
        print(f"FAIL {clean(f)}")
    if fails:
        return 1
    print(f"OK the text passes the mechanical checks · QA status: {work['status']}")
    return 0


def scrub(text, urls):
    """Tool output without the raw push URLs, which may hold a credential."""
    for u in urls:
        text = text.replace(u, mask(u))
    return text


def fingerprint_of(parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _cli_run(tool, env, args, stdin=None):
    """(exit code, stdout, stderr) of one non-interactive CLI call; exit code None when it cannot run."""
    feed = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
    try:
        r = subprocess.run([tool, *args], capture_output=True, text=True, timeout=120, env=env, **feed)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return None, "", type(e).__name__
    return r.returncode, r.stdout, r.stderr


def _sanitized_env(blocked, **overrides):
    """Copy process environment without host/repo override variables, applying fixed CLI flags."""
    env = os.environ.copy()
    for key in blocked:
        env.pop(key, None)
    env.update(overrides)
    return env


def gh_run(args, stdin=None):
    """(exit code, stdout, stderr) of one `gh` call that cannot prompt; exit code None when `gh` cannot run."""
    # The host and repository are always in the arguments; GH_HOST and GH_REPO must not move the call elsewhere.
    env = _sanitized_env(("GH_HOST", "GH_REPO"), GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1")
    return _cli_run("gh", env, args, stdin=stdin)


def glab_run(args, stdin=None):
    """(exit code, stdout, stderr) of one `glab` call that cannot prompt; exit code None when `glab` cannot run."""
    # The host and repository are always in the arguments; GITLAB_HOST/URI must not move the call elsewhere.
    env = _sanitized_env(("GITLAB_HOST", "GITLAB_URI", "GLAB_HOST"), NO_PROMPT="1", GLAB_CHECK_UPDATE="false", NO_COLOR="1")
    return _cli_run("glab", env, args, stdin=stdin)


def owner_repo(url, allow_subgroups=False):
    """`owner/repository` (or `group/.../repository` for GitLab) when the URL path matches (and `.git`), else None."""
    if "://" in url:
        try:
            path = urlsplit(url).path
        except ValueError:
            return None
    else:
        m = re.match(r"^(?:[^@/]+@)?[^/:]+:(.*)$", url)
        path = m[1] if m else ""
    parts = path.strip("/").split("/")
    if parts:
        parts[-1] = re.sub(r"\.git$", "", parts[-1])
    count_ok = len(parts) >= 2 if allow_subgroups else len(parts) == 2
    ok = count_ok and all(re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in parts)
    return "/".join(parts) if ok else None


def github_destination(facts):
    """({host, repo, platform}, None) or (None, reason). The destination exists only when it can be shown whole:
    one push URL with a host and repository path, a supported platform, and its CLI (`gh`/`glab`) installed and signed in."""
    urls = facts["urls"]
    if not urls:
        return None, "the remote has no push URL"
    if len(urls) > 1:
        return None, "the remote has several push URLs, so the destination is not one place"
    url = urls[0]
    if "://" in url and mask(url) == url.split("://", 1)[0] + "://***":
        return None, "the push URL shows no host, so the destination cannot be shown"
    platform = facts["platform"]
    is_gitlab = platform == "gitlab"
    host, repo = host_of(url), owner_repo(url, allow_subgroups=is_gitlab)
    if not host:
        return None, "the push URL has no host"
    if not is_gitlab:
        code, _, why = gh_run(["auth", "status", "--hostname", host])
        if code == 0:
            if not repo:
                return None, "the push URL path is not exactly owner/repository, so gh and git could name different repositories"
            return {"host": host, "repo": repo, "platform": platform}, None
        if platform == "unknown":
            gcode, _, _ = glab_run(["auth", "status", "--hostname", host])
            if gcode == 0:
                glab_repo = owner_repo(url, allow_subgroups=True)
                if not glab_repo:
                    return None, "the push URL path is not group/repository, so glab and git could name different repositories"
                return {"host": host, "repo": glab_repo, "platform": "gitlab"}, None
        if not repo:
            return None, "the push URL path is not exactly owner/repository, so gh and git could name different repositories"
        if code is None:
            return None, ("gh is not installed" if why == "FileNotFoundError" else
                          "gh did not answer in time" if why == "TimeoutExpired" else f"gh could not run ({why})")
        return None, f"gh is not signed in for {host}"
    if not repo:
        return None, "the push URL path is not group/repository, so glab and git could name different repositories"
    code, _, why = glab_run(["auth", "status", "--hostname", host])
    if code is None:
        return None, ("glab is not installed" if why == "FileNotFoundError" else
                      "glab did not answer in time" if why == "TimeoutExpired" else f"glab could not run ({why})")
    if code != 0:
        return None, f"glab is not signed in for {host}"
    return {"host": host, "repo": repo, "platform": "gitlab"}, None


def text_only(facts, reason):
    return facts["out"] + [f"TEXT ONLY: {clean(reason)}", "nothing was pushed or opened; use the title and body as text"]


def remote_state(root, remote, branch):
    """(state, tip of the remote-tracking ref): new, up to date, ahead, behind or diverged, as last fetched."""
    tip = line(root, "rev-parse", "--verify", "-q", f"refs/remotes/{remote}/{branch}^{{commit}}")
    head = line(root, "rev-parse", "HEAD")
    if tip is None:
        return "new", None
    if tip == head:
        return "up to date", tip
    if git(root, "merge-base", "--is-ancestor", tip, "HEAD")[0] == 0:
        return "ahead", tip
    return ("behind" if git(root, "merge-base", "--is-ancestor", "HEAD", tip)[0] == 0 else "diverged"), tip


def push_plan(a):
    """(exit code, output lines, context). The context exists only when the push is ready."""
    root = repo_root(a.root)
    if root is None:
        return 1, ["STOP: not a git repository with a working tree"], None
    facts = repo_facts(root, a.base)
    if facts["stops"]:
        return 1, facts["out"] + stop_lines(facts), None
    dest, why = github_destination(facts)
    if why:
        return 1, text_only(facts, why), None
    if line(root, "config", "--get-all", "push.pushOption"):
        return 1, facts["out"] + ["STOP: push.pushOption is set in the git config; its value would be sent with the push. "
                                  "Unset it, or push yourself"], None
    remote, branch = facts["remote"], facts["branch"]
    state, tip = remote_state(root, remote, branch)
    head = line(root, "rev-parse", "HEAD")
    count = facts["ahead"] if tip is None else int(line(root, "rev-list", "--count", f"{tip}..HEAD") or 0)
    qa_status = gather(root, a.plan or [])["status"]
    lines = ["step: push"] + facts["out"] + [f"host: {clean(dest['host'])}", f"repo: {clean(dest['repo'])}",
                                              f"remote branch: {state} (as last fetched)", f"commits to push: {count}",
                                              f"QA status: {qa_status}"]
    if state == "up to date":
        return 1, lines + ["NOTHING TO PUSH: the remote branch is already at this commit (as last fetched)"], None
    if state in ("behind", "diverged"):
        return 1, lines + [f"STOP: the remote branch is {state}; a push would be rejected and nothing is forced"], None
    fp = fingerprint_of({"step": "push", "remote": remote, "urls": facts["urls"], "branch": branch, "head": head,
                         "remote tip": tip, "base": facts["base"], "qa": qa_status})
    return 0, lines + ["READY", f"fingerprint: {fp}"], {"root": root, "remote": remote, "branch": branch, "fp": fp,
                                                      "urls": facts["urls"]}


def cmd_plan_push(a):
    rc, lines, _ = push_plan(a)
    print("\n".join(lines))
    return rc


def cmd_push(a):
    rc, lines, ctx = push_plan(a)
    if ctx is None:
        print("\n".join(lines))
        return 1
    if a.confirm != ctx["fp"]:
        print("STOP: the plan changed since it was shown, or the fingerprint is wrong; run plan-push again")
        return 1
    refspec = f"HEAD:refs/heads/{ctx['branch']}"
    # One explicit ref, nothing else: no upstream, no tags, no submodules, no force, and the project's hooks run.
    cmd = ["git", "-c", "core.fsmonitor=false", "-c", "push.autoSetupRemote=false", "push", "--no-recurse-submodules",
           "--no-follow-tags", ctx["remote"], refspec]
    try:
        r = subprocess.run(cmd, cwd=ctx["root"], capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except subprocess.TimeoutExpired:
        print("STOP: the push did not finish in time and may have gone through; run plan-push again to see the state")
        return 1
    except (OSError, subprocess.SubprocessError) as e:
        print(f"STOP: the push could not run ({type(e).__name__})")
        return 1
    tail = clean_text(scrub(r.stdout + r.stderr, ctx["urls"])).strip().splitlines()[-8:]
    if r.returncode != 0:
        print("STOP: the push was rejected or failed; nothing was forced")
        print("\n".join(f"  {ln}" for ln in tail))
        return 1
    print(f"pushed: {clean(ctx['branch'])} to {clean(ctx['remote'])}")
    return 0


PR_FIELDS = "number,url,title,body,baseRefName,isDraft,isCrossRepository"
SHOW_SERVER_TEXT = 2000
LIST_LIMIT = 100


def shown(text, limit=SHOW_SERVER_TEXT):
    """Text from the server for the user to read, cut with a marker so that a cut is never silent."""
    return text if len(text) <= limit else f"{text[:limit]}\n... (truncated, {len(text) - limit} more characters)"


def pr_plan(a):
    """(exit code, output lines, context). The context exists only when the pull request step is ready."""
    root = repo_root(a.root)
    if root is None:
        return 1, ["STOP: not a git repository with a working tree"], None
    facts = repo_facts(root, a.base)
    if facts["stops"]:
        return 1, facts["out"] + stop_lines(facts), None
    dest, why = github_destination(facts)
    if why:
        return 1, text_only(facts, why), None
    platform = dest["platform"]
    is_gitlab = platform == "gitlab"
    kind = "merge request" if is_gitlab else "pull request"
    tool = "glab" if is_gitlab else "gh"
    prefix = "!" if is_gitlab else "#"
    remote, branch = facts["remote"], facts["branch"]
    state, tip = remote_state(root, remote, branch)
    head = line(root, "rev-parse", "HEAD")
    if state != "up to date":
        return 1, [f"step: {kind}"] + facts["out"] + [
            f"STOP: push first: the remote branch is {state}, not at this commit (as last fetched)"], None
    try:
        draft = Path(a.draft_file).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as e:
        die(f"{a.draft_file}: cannot read the draft ({type(e).__name__})")
    fails, work, title, body = text_check(root, draft, a.plan or [], a.template, a.without_template)
    if fails:
        return 1, [f"step: {kind}"] + [f"FAIL {clean(f)}" for f in fails], None
    title, body = title.strip(), body.strip("\n")
    repo_arg = f"{dest['host']}/{dest['repo']}"
    if is_gitlab:
        code, listed, _ = glab_run(["mr", "list", "-R", repo_arg, "--source-branch", branch,
                                    "--per-page", str(LIST_LIMIT), "-F", "json"])
    else:
        code, listed, _ = gh_run(["pr", "list", "-R", repo_arg, f"--head={branch}", "--state=open", "--limit", str(LIST_LIMIT),
                                  "--json", PR_FIELDS])
    try:
        items = json.loads(listed) if code == 0 else None
    except ValueError:
        items = None
    if not isinstance(items, list):
        return 1, [f"step: {kind}"] + facts["out"] + [f"STOP: {tool} could not list the open {kind}s"], None
    if len(items) >= LIST_LIMIT:  # a full page may hide ours behind requests from forks with the same branch name
        return 1, [f"step: {kind}"] + facts["out"] + [
            f"STOP: {tool} returned {len(items)} open {kind}s for this branch name; the list may be cut"], None
    if is_gitlab:
        mine = [{"number": x["iid"], "title": x.get("title", ""), "body": x.get("description", ""),
                 "baseRefName": x.get("target_branch", "")}
                for x in items if isinstance(x, dict) and isinstance(x.get("iid"), int)
                and (x.get("source_project_id") is None or x.get("target_project_id") is None
                     or x.get("source_project_id") == x.get("target_project_id"))]
    else:
        mine = [x for x in items if isinstance(x, dict) and x.get("isCrossRepository") is False and isinstance(x.get("number"), int)]
    if len(mine) > 1:
        return 1, [f"step: {kind}"] + facts["out"] + [
            f"STOP: {len(mine)} open {kind}s come from this branch; close or merge extra ones yourself"], None
    existing = mine[0] if mine else None
    base = facts["base"]
    lines = [f"step: {kind}"] + facts["out"] + [f"host: {clean(dest['host'])}", f"repo: {clean(dest['repo'])}",
                                                "remote branch: up to date (as last fetched)", f"QA status: {work['status']}"]
    if existing:
        lines.append(f"action: update {prefix}{existing['number']}")
        if existing.get("baseRefName") != base:
            lines.append(f"note: this {kind} targets {clean(str(existing.get('baseRefName')))}, not {clean(base)}; "
                         "its base and draft state are not changed")
    else:
        lines.append("action: create")
        lines.append(f"draft: {'yes' if a.draft else 'no'}")
    lines += [f"title: {clean(title)}", "--- body ---", clean_text(body), "--- end of body ---"]
    if existing:
        lines += [f"current title (data from the server): {shown(clean(str(existing.get('title'))))}",
                  "--- current body (data from the server) ---",
                  shown(clean_text(str(existing.get("body")))), "--- end of current body ---"]
    kept = {k: existing.get(k) for k in ("number", "title", "body", "baseRefName")} if existing else None
    fp = fingerprint_of({"step": "pr", "remote": remote, "urls": facts["urls"], "branch": branch, "head": head, "base": base,
                         "title": title, "body": body, "draft": bool(a.draft), "qa": work["status"], "existing": kept})
    ctx = {"root": root, "repo_arg": repo_arg, "platform": platform, "branch": branch, "base": base, "title": title,
           "body": body, "existing": existing, "qa": work["status"], "fp": fp, "urls": facts["urls"]}
    return 0, lines + ["READY", f"fingerprint: {fp}"], ctx


def cmd_plan_pr(a):
    rc, lines, _ = pr_plan(a)
    print("\n".join(lines))
    return rc


def cmd_pr(a):
    rc, lines, ctx = pr_plan(a)
    if ctx is None:
        print("\n".join(lines))
        return 1
    if a.confirm != ctx["fp"]:
        print("STOP: the plan changed since it was shown, or the fingerprint is wrong; run plan-pr again")
        return 1
    if ctx["qa"] in ("FAIL", "NOT FOUND") and a.accept_qa != ctx["qa"]:
        print(f"STOP: the QA status is {ctx['qa']}; ask the user and, on a yes, pass --accept-qa '{ctx['qa']}'")
        return 1
    existing = ctx["existing"]
    is_gitlab = ctx["platform"] == "gitlab"
    kind = "merge request" if is_gitlab else "pull request"
    tool = "glab" if is_gitlab else "gh"
    runner = glab_run if is_gitlab else gh_run
    if is_gitlab:
        if existing:
            args = ["mr", "update", str(existing["number"]), "-R", ctx["repo_arg"],
                    f"--title={ctx['title']}", "--description-file", "-", "--yes"]
        else:
            args = ["mr", "create", "-R", ctx["repo_arg"], "--source-branch", ctx["branch"],
                    "--target-branch", ctx["base"], f"--title={ctx['title']}",
                    "--description-file", "-", "--yes"] + (["--draft"] if a.draft else [])
    else:
        if existing:
            args = ["pr", "edit", str(existing["number"]), "-R", ctx["repo_arg"], f"--title={ctx['title']}", "--body-file", "-"]
        else:
            args = ["pr", "create", "-R", ctx["repo_arg"], f"--head={ctx['branch']}", f"--base={ctx['base']}",
                    f"--title={ctx['title']}", "--body-file", "-"] + (["--draft"] if a.draft else [])
    code, out, err = runner(args, stdin=ctx["body"] + "\n")
    if code is None:  # no answer: the request may have gone through
        print(f"STOP: {tool} did not answer or could not run ({err}); the {kind} may exist or be changed. "
              "Run plan-pr again to see the state")
        return 1
    if code != 0:
        print(f"STOP: {tool} could not " + ("update" if existing else "create") + f" the {kind}; nothing was merged or closed")
        print("\n".join(f"  {ln}" for ln in clean_text(scrub(err, ctx["urls"])).strip().splitlines()[-6:]))
        return 1
    links = [ln.strip() for ln in out.splitlines() if re.fullmatch(r"https://\S+", ln.strip())]
    print(f"{kind}: {clean(links[-1]) if links else f'({tool} printed no link)'}")
    return 0


def clean_text(text):
    """Multi-line text from a tool or a server without control characters other than newline and tab."""
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cf", "Zl", "Zp"))


def main():
    ap = argparse.ArgumentParser(description="The facts smart-pr states, proven by script.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--root", default=".")
    c.add_argument("--base")
    q = sub.add_parser("qa")
    q.add_argument("--root", default=".")
    q.add_argument("--base")
    q.add_argument("--plan", action="append")
    for name in ("plan-push", "push"):
        s = sub.add_parser(name)
        s.add_argument("--root", default=".")
        s.add_argument("--base")
        s.add_argument("--plan", action="append")
        if name == "push":
            s.add_argument("--confirm", required=True)
    for name in ("plan-pr", "pr"):
        s = sub.add_parser(name)
        s.add_argument("draft_file")
        s.add_argument("--root", default=".")
        s.add_argument("--base")
        s.add_argument("--plan", action="append")
        s.add_argument("--template")
        s.add_argument("--without-template", action="store_true")
        s.add_argument("--draft", action="store_true")
        if name == "pr":
            s.add_argument("--confirm", required=True)
            s.add_argument("--accept-qa")
    t = sub.add_parser("template")
    t.add_argument("--root", default=".")
    x = sub.add_parser("check-text")
    x.add_argument("draft")
    x.add_argument("--root", default=".")
    x.add_argument("--base")
    x.add_argument("--plan", action="append")
    x.add_argument("--template")
    x.add_argument("--without-template", action="store_true")
    a = ap.parse_args()
    return {"check": cmd_check, "qa": cmd_qa, "template": cmd_template, "check-text": cmd_check_text,
            "plan-push": cmd_plan_push, "push": cmd_push, "plan-pr": cmd_plan_pr, "pr": cmd_pr}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
