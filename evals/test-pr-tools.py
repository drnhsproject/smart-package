#!/usr/bin/env python3
"""Tests for skills/smart-pr/scripts/pr-tools.py and the smart-pr skill text. Standard library only.

  python3 -I evals/test-pr-tools.py

Every repository is a throwaway one with a local bare remote. Exit 0: all pass. Exit 1: at least one failure.
"""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "smart-pr"
SCRIPT = SKILL / "scripts" / "pr-tools.py"
FAILS = []
ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
           GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def run(*args):
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name} {detail}")


def git(repo, *args, env=None):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env or ENV)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout


def write(repo, rel, text):
    p = Path(repo) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def commit(repo, rel, text, message, when=None):
    write(repo, rel, text)
    git(repo, "add", "-f", rel)
    env = dict(ENV, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when) if when else None
    git(repo, "commit", "-q", "-m", message, env=env)


def make_repo(d, branch="feature/APP-FEAT-001-x", ahead=True):
    """A clone-like repo on `branch`, with `origin` a local bare repo whose default branch is `main`."""
    repo, bare = Path(d) / "repo", Path(d) / "bare.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True, env=ENV)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, env=ENV)
    commit(repo, "a.txt", "a\n", "base")
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "-q", "origin", "main")
    git(repo, "remote", "set-head", "origin", "main")
    if branch:
        git(repo, "switch", "-q", "-c", branch)
    if ahead:
        commit(repo, "b.txt", "b\n", "feat: b")
    return repo


def fingerprint(repo):
    """HEAD, index, refs, config and every file outside .git, to prove nothing changed."""
    h = hashlib.sha256()
    for p in sorted(Path(repo).rglob("*")):
        rel = p.relative_to(repo).as_posix()
        if rel.startswith(".git/") and not (rel in (".git/HEAD", ".git/index", ".git/config", ".git/packed-refs")
                                            or rel.startswith(".git/refs/")):
            continue
        if p.is_file():
            h.update(rel.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def stopped(name, repo, needle, *args):
    before = fingerprint(repo)
    rc, out = run("check", "--root", repo, *args)
    check(f"{name} stops", rc == 1 and "STOP:" in out and needle in out and "\nOK" not in out, f"rc={rc} {out!r}")
    check(f"{name} changes nothing", fingerprint(repo) == before)
    return out


def test_check_ok():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        write(repo, ".git/info/exclude", "ignored.txt\n")
        write(repo, "ignored.txt", "x\n")
        before = fingerprint(repo)
        rc, out = run("check", "--root", repo)
        want = ["remote: origin", "branch: feature/APP-FEAT-001-x", "base: main", "commits ahead: 1", "platform: unknown"]
        check("a clean feature branch passes", rc == 0 and out.rstrip().endswith("OK") and all(w in out for w in want),
              f"rc={rc} {out!r}")
        check("a passing check changes nothing", fingerprint(repo) == before)
        rc, out = run("check", "--root", repo, "--base", "origin/main")
        check("--base accepts the remote prefix", rc == 0 and "base: main" in out, out)


def test_check_stops():
    for name in ("main", "master", "develop", "staging", "production", "release/1.2"):
        with tempfile.TemporaryDirectory() as d:
            repo = make_repo(d, branch=None)
            if name != "main":
                git(repo, "branch", "-q", "-m", name)
            stopped(f"protected {name}", repo, "protected")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "push", "-q", "origin", "HEAD:refs/heads/trunk")
        git(repo, "switch", "-q", "-c", "trunk")
        stopped("the base branch", repo, "is the base branch", "--base", "trunk")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "switch", "-q", "--detach")
        stopped("a detached head", repo, "detached")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d, ahead=False)
        stopped("nothing ahead", repo, "no commits ahead")
    for name, change in (("modified", lambda r: write(r, "a.txt", "changed\n")),
                         ("staged", lambda r: (write(r, "s.txt", "s\n"), git(r, "add", "s.txt"))),
                         ("new", lambda r: write(r, "dir/new file.txt", "n\n"))):
        with tempfile.TemporaryDirectory() as d:
            repo = make_repo(d)
            git(repo, "config", "status.showUntrackedFiles", "no")
            change(repo)
            listed = {"modified": "a.txt", "staged": "s.txt", "new": "dir/new file.txt"}[name]
            out = stopped(f"a {name} file", repo, "uncommitted")
            check(f"a {name} file is listed", listed in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "remote", "set-head", "origin", "-d")
        stopped("no base recorded", repo, "--base")
        stopped("an unknown base", repo, "not found", "--base", "nope")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "remote", "rename", "origin", "one")
        git(repo, "remote", "add", "two", str(Path(d) / "bare.git"))
        stopped("several remotes without origin", repo, "remote")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "remote", "remove", "origin")
        stopped("no remote", repo, "no remote")
    with tempfile.TemporaryDirectory() as d:
        rc, out = run("check", "--root", d)
        check("not a git repository stops", rc == 1 and "not a git repository" in out, f"rc={rc} {out!r}")


def test_push_url():
    token = "tok" + "en123456"
    for url, platform, shown in (("git@github.com:o/r.git", "github", "git@github.com:o/r.git"),
                                 ("ssh://git@gitlab.com/o/r.git", "gitlab", "ssh://git@gitlab.com/o/r.git"),
                                 (f"https://user:{token}@github.com/o/r.git", "github", "https://***@github.com/o/r.git"),
                                 (f"https://{token}@example.org/o/r.git?private_token={token}", "unknown",
                                  "https://***@example.org/o/r.git?***"),
                                 ("https://github.com.evil.example/o/r.git", "unknown",
                                  "https://github.com.evil.example/o/r.git")):
        with tempfile.TemporaryDirectory() as d:
            repo = make_repo(d)
            git(repo, "remote", "set-url", "origin", url)
            rc, out = run("check", "--root", repo)
            check(f"platform of {shown}", rc == 0 and f"platform: {platform}" in out and f"push url: {shown}" in out, out)
            check(f"{shown} hides the token", token not in out, out)


def test_protected_list_matches_smart_implement():
    text = (ROOT / "skills" / "smart-implement" / "SKILL.md").read_text()
    m = re.search(r"\*\*Repo guard\*\*.*?protected branch \((.*?)\)", text, re.S)
    named = re.findall(r"`([^`]+)`", m.group(1)) if m else []
    src = SCRIPT.read_text() if SCRIPT.is_file() else ""
    mine = re.search(r"^PROTECTED = \((.*?)\)", src, re.M)
    pre = re.search(r'^PROTECTED_PREFIX = "(.*?)"', src, re.M)
    have = re.findall(r'"([^"]+)"', mine.group(1)) + [pre.group(1) + "*"] if mine and pre else []
    check("the protected branches equal smart-implement's", named and sorted(named) == sorted(have), f"{named} {have}")


def plan(repo, name, status="DONE", ticket="APP-FEAT-001", log=()):
    text = (f"# Plan: demo {name}\nStatus: {status} · Revision: 1 · Ticket: {ticket} · Run reference: demo + 2026-01-01\n"
            "\n## Execution log\n" + "".join(f"{ln}\n" for ln in log))
    write(repo, f".agents/plans/{name}.md", text)
    return f".agents/plans/{name}.md"


def verdict(word, at="2026-01-01 10:00"):
    return f"{at} QA: {word} · 1 findings (0 CRITICAL/HIGH) · [[.agents/qa/r.md]]"


def finding(n, sev, state, summary="the report page leaks other users rows", where="src/report.py:12"):
    return f"2026-01-01 10:00 QA-{n} {sev} {state} — {summary} · {where} · [[.agents/qa/r.md]]"


def qa(repo, *args):
    rc, out = run("qa", "--root", repo, *args)
    m = re.search(r"^QA status: (.+)$", out, re.M)
    return rc, (m.group(1) if m else None), out


def qa_case(name, want, plans, branch="feature/APP-FEAT-001-x"):
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d, branch=branch)
        for i, kw in enumerate(plans):
            plan(repo, f"p{i}", **kw)
        rc, status, out = qa(repo)
        check(name, rc == 0 and status == want, f"want {want} got rc={rc} {status} {out!r}")
        return out


def test_qa_status():
    passed = {"log": [verdict("PASS")]}
    follow = {"log": [verdict("PASS WITH FOLLOW-UPS"), finding(1, "LOW", "OPEN")]}
    failed = {"log": [verdict("FAIL"), finding(1, "HIGH", "OPEN")]}
    qa_case("one passing plan", "PASS", [passed])
    qa_case("a failing plan", "FAIL", [failed])
    qa_case("no plan at all", "NOT FOUND", [])
    qa_case("a done plan without a verdict", "NOT FOUND", [{"log": []}])
    qa_case("the worst part wins: follow-ups", "PASS WITH FOLLOW-UPS", [passed, follow])
    qa_case("the worst part wins: unverified", "NOT FOUND", [passed, follow, {"log": []}])
    qa_case("the worst part wins: fail", "FAIL", [passed, {"log": []}, failed])
    qa_case("work under way is counted", "NOT FOUND", [passed, {"status": "IN PROGRESS"}])
    out = qa_case("an unstarted part is not counted", "PASS", [passed, {"status": "DRAFT"}])
    check("the unstarted part is named", "not started: .agents/plans/p1.md (DRAFT)" in out, out)
    qa_case("only unstarted parts", "NOT FOUND", [{"status": "APPROVED"}])
    qa_case("a later recheck wins", "PASS", [{"log": [verdict("FAIL"), finding(1, "HIGH", "OPEN"),
                                                       finding(1, "HIGH", "FIXED-VERIFIED"), verdict("PASS")]}])
    qa_case("a pass with an open HIGH is a fail", "FAIL", [{"log": [verdict("PASS"), finding(1, "HIGH", "OPEN")]}])
    qa_case("a pass with an open LOW has follow-ups", "PASS WITH FOLLOW-UPS",
            [{"log": [verdict("PASS"), finding(1, "LOW", "OPEN")]}])
    qa_case("a verdict only mentioned in a log line is no verdict", "NOT FOUND",
            [{"log": ["2026-01-01 10:00 T1 done — the test asserts the line `QA: PASS` is read"]}])
    qa_case("another ticket's pass is not borrowed", "NOT FOUND", [{"ticket": "APP-FEAT-002", "log": [verdict("PASS")]}])


def test_qa_counts():
    out = qa_case("counts", "FAIL", [{"log": [verdict("FAIL"), finding(1, "HIGH", "OPEN"), finding(2, "LOW", "OPEN"),
                                               finding(3, "MEDIUM", "FIXED"), finding(4, "LOW", "DEFERRED"),
                                               finding(5, "HIGH", "FIXED-VERIFIED")]}])
    for want in ("open: CRITICAL 0 · HIGH 1 · MEDIUM 0 · LOW 1", "fixed, not verified: CRITICAL 0 · HIGH 0 · MEDIUM 1 · LOW 0",
                 "deferred: CRITICAL 0 · HIGH 0 · MEDIUM 0 · LOW 1", "QA date: 2026-01-01 10:00"):
        check(f"counts line {want}", want in out, out)
    check("no finding detail is printed", "leaks" not in out and "report.py" not in out, out)


def test_qa_later_commits():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d, ahead=False)
        commit(repo, "b.txt", "b\n", "before QA", when="2026-01-01T09:00:00")
        commit(repo, "c.txt", "c\n", "after QA", when="2026-01-01T11:00:00")
        plan(repo, "p", log=[verdict("PASS")])
        rc, status, out = qa(repo)
        check("later commits do not void the verdict", rc == 0 and status == "PASS", out)
        check("later commits are counted", "commits after QA: 1" in out, out)


def test_qa_choose():
    for branch in ("feature/no-ticket", "feature/APP-FEAT-009-x"):
        with tempfile.TemporaryDirectory() as d:
            repo = make_repo(d, branch=branch)
            rel = plan(repo, "p", log=[verdict("PASS")])
            plan(repo, "draft", status="DRAFT")
            rc, status, out = qa(repo)
            check(f"{branch} asks and borrows nothing", rc == 0 and status == "NOT FOUND" and "CHOOSE:" in out
                  and rel in out and "draft.md" not in out, out)
            rc, status, out = qa(repo, "--plan", rel)
            check(f"{branch} takes the chosen plan", rc == 0 and status == "PASS" and "CHOOSE:" not in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        outside = write(d, "outside.md", "# Plan: x\nStatus: DONE · Ticket: none\n")
        write(repo, "notes.md", "# Notes\n")
        for bad in (outside, "notes.md", "no.md"):
            rc, out = run("qa", "--root", repo, "--plan", bad)
            check(f"--plan {Path(bad).name} is refused", rc == 2 and "QA status" not in out, f"rc={rc} {out!r}")


def load(path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_qa_parity_with_guide():
    guide = load(ROOT / "skills" / "smart-guide" / "scripts" / "guide-state.py")
    mine = load(SCRIPT)
    logs = [
        [], [verdict("PASS")], [verdict("FAIL"), finding(1, "HIGH", "OPEN"), finding(2, "LOW", "OPEN")],
        [finding(1, "HIGH", "OPEN"), "2026-01-02 10:00 FIX: QA-1 FIXED (round 1) — done, unlike QA-3 · [[r]]"],
        ["- 2026-01-01 10:00:05+07:00 QA: PASS WITH FOLLOW-UPS · [[r]]", "2026-01-02 QA-1 and QA-2 FIXED-VERIFIED"],
        ["2026-01-01 10:00 QA-1,QA-2 FIXED-VERIFIED — both", "2026-01-01 10:00 **FIX:** QA-4 DEFERRED — later"],
        ["2026-01-01 10:00 FIX: QA-1 (was OPEN) FIXED, QA-2 MEDIUM DISPUTED — x"], [verdict("FAIL"), verdict("PASS")],
    ]
    for log in logs:
        g_state, g_sev, g_verdict, _, _ = guide.qa_info(log)
        info = mine.qa_info(log)
        check(f"parity {log}", (info["state"], info["severity"], info["verdict"]) == (g_state, g_sev, g_verdict),
              f"{info} vs {(g_state, g_sev, g_verdict)}")


GOOD = """feat: add the report page

## What changed
The report page now lists rows by owner.

## Why
Users asked for it.

## How it was checked
Not verified.

QA status: FAIL
Open findings: 1 HIGH.
"""
# Secret shapes are put together here, so that no secret-looking text is stored in this file.
SECRETS = {
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "GitHub token": "ghp_" + "A1b2" * 9,
    "GitHub fine-grained token": "github_pat_" + "A1b2" * 8,
    "GitLab token": "glpat-" + "A1b2" * 6,
    "AWS key": "AKIA" + "ABCD1234" * 2,
    "API key": "sk-" + "A1b2" * 8,
    "Slack token": "xoxb-" + "1234567890ab",
    "web token": "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjM0NSJ9" + ".c2lnbmF0dXJl",
    "bearer token": "Authorization: Bearer " + "A1b2" * 8,
    "password": "DB_PASS" + "WORD=" + "s3cr3t-value-9",
    "URL password": "postgres://admin:" + "hunter2x@db.example/app",
}


def text_repo(d, status_log=None):
    repo = make_repo(d)
    log = [verdict("FAIL"), finding(1, "HIGH", "OPEN"),
           finding(2, "LOW", "FIXED-VERIFIED", "the header was missing on exports", "src/export.py:3")]
    plan(repo, "p", log=log if status_log is None else status_log)
    write(repo, ".git/info/exclude", ".agents/\nhandoffs/\n")
    return repo


def check_text(repo, d, text, *args):
    draft = write(d, "draft.md", text)
    before = fingerprint(repo)
    rc, out = run("check-text", draft, "--root", repo, *args)
    check("check-text writes nothing", fingerprint(repo) == before)
    return rc, out


def failing(repo, d, name, text, rule, *args):
    rc, out = check_text(repo, d, text, *args)
    check(f"{name} fails", rc == 1 and f"FAIL {rule}" in out and "\nOK" not in out, f"rc={rc} {out!r}")
    return out


def test_text_clean():
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d)
        commit(repo, "handoffs/shared.md", "# shared\n", "docs: a tracked note")
        clean_text = GOOD + ("Fixed `src/export.py:3` (the header was missing on exports).\nSee handoffs/shared.md.\n"
                             "Run `if [[ -f x ]]; then`. The token: refreshed daily. src/report.py:120 moved.\n")
        rc, out = check_text(repo, d, clean_text)
        check("a clean draft passes", rc == 0 and out.startswith("OK"), f"rc={rc} {out!r}")


def test_text_rules():
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d)
        failing(repo, d, "no title", "\n\nQA status: FAIL\n", "title")
        failing(repo, d, "no body", "feat: x\n", "body")
        failing(repo, d, "no status line", GOOD.replace("QA status: FAIL\n", ""), "qa-status")
        failing(repo, d, "a better status", GOOD.replace("QA status: FAIL", "QA status: PASS"), "qa-status")
        failing(repo, d, "two status lines", GOOD + "QA status: PASS\n", "qa-status")
        failing(repo, d, "a status claimed in the title", GOOD.replace("report page", "report page (QA status: PASS)", 1), "qa-status")
        failing(repo, d, "a hidden status", GOOD.replace("QA status: FAIL", "<!--\nQA status: FAIL\n-->"), "comment")
        for kind, secret in SECRETS.items():
            out = failing(repo, d, f"a {kind}", GOOD + f"Use {secret}\n", "secret")
            check(f"a {kind} is not printed", secret not in out and secret[-12:] not in out, out)
        failing(repo, d, "a secret in the title", GOOD.replace("report page", SECRETS["AWS key"], 1), "secret")
        failing(repo, d, "a wikilink", GOOD + "See [[.agents/qa/r.md]].\n", "wikilink")
        for note in (".agents/qa/2026/r-qa.md", "./handoffs/mine.md", "[plan](.agents/plans/p.md)"):
            failing(repo, d, f"an unpushed note {note}", GOOD + f"Details: {note}\n", "local-note")
        for name, leak in (("a summary", "The report page   leaks other users rows."), ("a location", "See src/report.py:12."),
                           ("a short location", "See `report.py:12`")):
            out = failing(repo, d, f"{name} of an open finding", GOOD + leak + "\n", "finding")
            check(f"{name} is not echoed", "leaks" not in out and "report.py" not in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d, status_log=[])
        rc, out = check_text(repo, d, GOOD.replace("QA status: FAIL", "QA status: NOT FOUND"))
        check("no verdict needs NOT FOUND", rc == 0, out)
        rc, out = run("check-text", Path(d) / "no.md", "--root", repo)
        check("a missing draft exits 2", rc == 2, f"rc={rc} {out!r}")


def test_templates():
    template = "## What changed\n\n<!--\n## Not a heading\n-->\n```\n## nor this\n```\n## How to test ##\n"
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        rc, out = run("template", "--root", repo)
        check("no template", rc == 0 and out.strip() == "template: none", out)
        write(repo, ".github/pull_request_template.md", template)
        rc, out = run("template", "--root", repo)
        check("an untracked template is not used", out.strip() == "template: none", out)
        commit(repo, ".github/pull_request_template.md", template, "docs: template")
        commit(repo, ".gitlab/merge_request_templates/Default.md", "## Summary\n", "docs: mr template")
        commit(repo, "docs/PULL_REQUEST_TEMPLATE/fix.md", "## Fix\n", "docs: another")
        outside = write(d, "outside.md", "## Outside\n")
        os.symlink(outside, repo / "pull_request_template.md")
        git(repo, "add", "pull_request_template.md")
        git(repo, "commit", "-q", "-m", "link")
        rc, out = run("template", "--root", repo)
        got = sorted(ln for ln in out.splitlines() if ln.startswith("template:"))
        check("tracked templates inside the project are listed", got == [
            "template: .github/pull_request_template.md (github)", "template: .gitlab/merge_request_templates/Default.md (gitlab)",
            "template: docs/PULL_REQUEST_TEMPLATE/fix.md (github)"], out)
        git(repo, "remote", "set-url", "origin", "git@github.com:o/r.git")
        full = "feat: x\n\n## What changed\na\n\n## How to test\nb\n\nQA status: NOT FOUND\n"
        path = ".github/pull_request_template.md"
        rc, out = check_text(repo, d, full, "--template", path)
        check("a filled template passes", rc == 0, out)
        failing(repo, d, "a dropped heading", full.replace("## How to test\n", ""), "template", "--template", path)
        failing(repo, d, "a template that is ignored", full, "template")
        rc, out = check_text(repo, d, full, "--template", ".gitlab/merge_request_templates/Default.md")
        check("another platform's template is refused", rc == 1 and "FAIL template" in out, out)
        rc, out = run("check-text", Path(d) / "draft.md", "--root", repo, "--template", outside)
        check("a template outside the project is refused", rc == 1 and "FAIL template" in out, out)


def skill_text():
    p = SKILL / "SKILL.md"
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def test_skill_names_only_package_skills():
    text = skill_text()
    named = set(re.findall(r"(?<![\w./<*-])/([a-z][a-z0-9-]*)(?![\w./<*-])", text))
    mine = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
    check("the skill exists and names itself", "smart-pr" in named, str(named))
    check("every slash command named is a skill of this package", not named - mine, str(sorted(named - mine)))
    refs = set(re.findall(r"\.\./([a-z0-9-]+)/SKILL\.md", text))
    check("every sibling skill path is in this package", not refs - mine, str(refs))


def test_skill_frontmatter_and_reply_style():
    text = skill_text()
    head = re.match(r"---\n(.*?)\n---\n", text, re.S)
    check("frontmatter names the skill", bool(head) and re.search(r"^name: smart-pr$", head[1], re.M)
          and re.search(r"^description: \S", head[1], re.M))
    block = re.compile(r"<!-- reply-style:start -->(.*?)<!-- reply-style:end -->", re.S)
    want = block.search((ROOT / "skills" / "smart-plan" / "SKILL.md").read_text(encoding="utf-8"))[1]
    check("the reply-style block equals smart-plan's", block.findall(text) == [want])


def test_skill_commands_exist():
    text = skill_text()
    used = set(re.findall(r"pr-tools\.py ([a-z-]+)", text))
    every = {"check", "qa", "template", "check-text", "plan-push", "push", "plan-pr", "pr"}
    check("the skill uses every script command", used == every, str(used))


def test_triggers():
    path = ROOT / "evals" / "triggers-smart-pr.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    check("trigger queries hold both outcomes", {r.get("trigger") for r in rows} == {True, False} and
          all(isinstance(r.get("query"), str) and r["query"] for r in rows), str(len(rows)))


def test_template_with_byte_order_mark():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        commit(repo, ".github/pull_request_template.md", "﻿## Needed\n", "docs: template")
        failing(repo, d, "the first heading after a byte order mark", "feat: x\n\nbody\n\nQA status: NOT FOUND\n",
                "template", "--template", ".github/pull_request_template.md")


def test_long_lines_do_not_stall():
    n = 200_000
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        for name, filler in (("a long word", "a" * n), ("dots", "." * n + "x"), ("a dotted word", "a." * (n // 2)),
                             ("brackets", "[[" * (n // 2)), ("note punctuation", ".agents/" + "." * n + "x"),
                             ("token starts", "eyJ-" * (n // 4)), ("urls", "://a:" * (n // 5))):
            plan(repo, "p", log=[f"2026-01-01 10:00 QA-1 HIGH OPEN — {filler}"])
            draft = write(d, "draft.md", f"feat: x\n\n{filler}\n\nQA status: FAIL\n")
            try:
                r = subprocess.run([sys.executable, "-I", str(SCRIPT), "check-text", str(draft), "--root", str(repo)],
                                   capture_output=True, text=True, env=ENV, timeout=10)
                check(f"{name} is judged", r.returncode in (0, 1) and "Traceback" not in r.stderr, r.stderr[-200:])
            except subprocess.TimeoutExpired:
                check(f"{name} does not stall", False)


# The review findings of 2026-12-01, one regression test each (R-1 to R-16).
def test_r1_unsafe_names_are_refused():
    evil = "x;touch${IFS}PWNED"
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "push", "-q", "origin", f"main:refs/heads/{evil}")
        git(repo, "fetch", "-q", "origin")
        git(repo, "remote", "set-head", "origin", evil)
        out = stopped("an unsafe base", repo, "unsafe")
        check("an unsafe base is not offered as base", "\nbase: " not in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "config", "remote.a;b.url", "git@github.com:o/r.git")
        git(repo, "config", "--remove-section", "remote.origin")
        stopped("an unsafe remote name", repo, "unsafe")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d, branch="feature/no-ticket")
        bad = plan(repo, "x';touch PWNED;'", log=[verdict("PASS")])
        spaced = plan(repo, "two words", log=[verdict("PASS")])
        rc, _, out = qa(repo)
        check("an unsafe plan name is not offered", "PWNED" not in out and spaced in out and "unsafe name" in out, out)
        rc, out = run("qa", "--root", repo, "--plan", bad)
        check("an unsafe --plan is refused", rc == 2 and "QA status" not in out, f"rc={rc} {out!r}")
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        commit(repo, ".github/PULL_REQUEST_TEMPLATE/a';touch PWNED;'.md", "## A\n", "docs: evil")
        commit(repo, ".github/PULL_REQUEST_TEMPLATE/Bug report.md", "## B\n", "docs: spaced")
        rc, out = run("template", "--root", repo)
        check("an unsafe template name is not listed", "PWNED" not in out and "Bug report.md" in out
              and "unsafe name" in out, out)
    text = skill_text()
    check("the skill quotes the refs", "'refs/remotes/<remote>/<base>..HEAD'" in text
          and "'refs/remotes/<remote>/<base>...HEAD'" in text)
    check("the quoting rule covers values read from the repository", "from the repository or from script output" in text)


def test_r2_no_second_claim():
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d)
        for claim in ("**QA status**: PASS", "QA status : PASS", "ＱＡ status: PASS", "QA​ status: PASS",
                      "QA status&#58; PASS", "`<!--`\nQA status: PASS", "```\n<!--\n```\nQA status: PASS",
                      "QA <b>status</b>: PASS", "QA: PASS", "QA - passed.", "QA verdict is PASS", "__QA__ **passed**",
                      "QA status:\nPASS"):
            rc, out = check_text(repo, d, GOOD + claim + "\n")
            check(f"claim {claim!r} fails", rc == 1 and "FAIL" in out and "\nOK" not in out, out)
        failing(repo, d, "a claim in the title", GOOD.replace("report page", "report page (QA: PASS)", 1), "qa-status")
        failing(repo, d, "a hidden claim", GOOD.replace("QA status: FAIL", "`<!--`\nQA status: PASS\n-->\nQA status: FAIL"),
                "comment")
        failing(repo, d, "any HTML comment", GOOD + "<!-- note -->\n", "comment")
        rc, out = check_text(repo, d, GOOD + "## QA\n\nPassing the base is optional. QA date: 2026-01-01.\n")
        check("ordinary QA wording passes", rc == 0, out)


def test_r3_linked_templates_are_ignored():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        write(repo, ".git/info/exclude", ".env\n")
        write(repo, ".env", "# private words\n")
        (repo / ".github").mkdir()
        os.symlink("../.env", repo / ".github" / "pull_request_template.md")
        commit(repo, "real/PULL_REQUEST_TEMPLATE/x.md", "## X\n", "docs: x")
        (repo / "docs").mkdir()
        os.symlink("../real/PULL_REQUEST_TEMPLATE", repo / "docs" / "PULL_REQUEST_TEMPLATE")
        git(repo, "add", ".github/pull_request_template.md", "docs/PULL_REQUEST_TEMPLATE")
        git(repo, "commit", "-q", "-m", "links")
        rc, out = run("template", "--root", repo)
        check("a link inside the project is not a template", out.strip() == "template: none", out)
        rc, out = check_text(repo, d, "feat: x\n\nbody\n\nQA status: NOT FOUND\n", "--template",
                             ".github/pull_request_template.md")
        check("a linked file is never printed", rc == 1 and "private words" not in out, out)


def test_r4_a_later_fail_in_any_shape_counts():
    for later in ("2026-01-02 QA: FAIL", "2026-01-02 10:00 recheck QA: FAIL", "[2026-01-02 10:00] QA: FAIL",
                  "2026-01-02 10:00 QA: Fail", "2026-01-02T10:00 — QA: FAIL"):
        qa_case(f"later {later!r}", "FAIL", [{"log": [verdict("PASS"), later]}])
    qa_case("a quoted fail is no verdict", "PASS", [{"log": [verdict("PASS"), "2026-01-02 10:00 note: the `QA: FAIL` line"]}])
    qa_case("a later pass wins over it", "PASS", [{"log": ["2026-01-01 QA: FAIL", verdict("PASS", "2026-01-02 10:00")]}])


def test_r5_fenced_example_is_not_the_log():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        write(repo, ".agents/plans/p.md", "# Plan: x\nStatus: DONE · Ticket: APP-FEAT-001\n\n## Context\n```\n## Execution log\n"
              f"{verdict('PASS')}\n```\n\n## Execution log\n2026-01-01 10:00 approved\n")
        rc, status, out = qa(repo)
        check("a fenced example log is skipped", status == "NOT FOUND", out)


def test_r6_chosen_plan_cannot_replace_the_branch_plans():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        plan(repo, "mine", log=[verdict("FAIL")])
        other = plan(repo, "other", ticket="APP-FEAT-002", log=[verdict("PASS")])
        rc, status, out = qa(repo, "--plan", other)
        check("the branch plan still counts", status == "FAIL" and "mine.md" in out, out)
        check("another ticket is marked", "ticket APP-FEAT-002 differs" in out, out)


def test_r7_fix_lines_are_not_summaries():
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d, status_log=[verdict("FAIL"), finding(1, "HIGH", "OPEN"),
                                        "2026-01-02 10:00 FIX: QA-1 FIXED (round 1) — src/report_page.py · test added"])
        rc, out = check_text(repo, d, GOOD.replace("1 HIGH", "1 HIGH fixed") + "Changed src/report_page.py.\n")
        check("a changed file may be named", rc == 0, out)


def test_r8_credential_files_stay_out_of_diffs():
    m = re.search(r"`(-- \. ':\(exclude[^`]*)`", skill_text())
    specs = re.findall(r"'([^']+)'", m[1]) if m else []
    secrets = [".env", "a/.ENV.local", "k/server.pem", "k/server.KEY", "c/store.p12", "c/store.pfx", "c/app.jks",
               "c/app.keystore", "home/id_rsa", "home/id_ed25519", "x/Credentials.json", "x/gcp-credentials.json",
               ".npmrc", "w/.netrc", ".pypirc", "p/key.ppk"]
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d, ahead=False)
        for rel in [*secrets, "src/app.py"]:
            commit(repo, rel, "x\n", f"add {rel}")
        got = git(repo, "diff", "--name-only", "main...HEAD", "--", ".", *specs).split()
        check("only ordinary files are diffed", bool(specs) and got == ["src/app.py"], f"{got}")


def test_r9_more_secret_shapes():
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d)
        for kind, secret in (("URL password", "redis://:" + "hunter2pass@db:6379/0"), ("payment key", "sk_" + "live_" + "A1b2" * 6),
                             ("npm token", "npm_" + "A1b2" * 9), ("basic header", "Authorization: Basic " + "dXNlcjpwYXNzd29yZA==")):
            failing(repo, d, f"a {kind}", GOOD + f"Use {secret}\n", "secret")


def test_r10_passwords_with_odd_characters_are_masked():
    mine = load(SCRIPT)
    for secret in ("ab/cdSECRET", "ab?cdSECRET", "ab#cdSECRET", "ab@cdSECRET"):
        for scheme in ("https", "ssh"):
            shown = mine.mask(f"{scheme}://user:{secret}@github.com/o/r.git")
            want = f"{scheme}://***@github.com/o/r.git" if secret == "ab@cdSECRET" else f"{scheme}://***"
            check(f"{scheme} {secret} is masked", shown == want, shown)
    check("a fragment is masked", "SECRET" not in mine.mask("https://github.com/o/r.git#SECRET"))


def test_r11_ignored_submodule_changes_are_seen():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        sub = Path(d) / "sub"
        subprocess.run(["git", "init", "-q", "-b", "main", str(sub)], check=True, env=ENV)
        commit(sub, "s.txt", "s\n", "sub")
        git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "lib")
        git(repo, "config", "-f", ".gitmodules", "submodule.lib.ignore", "all")
        git(repo, "add", ".gitmodules", "lib")
        git(repo, "commit", "-q", "-m", "add lib")
        write(repo, "lib/s.txt", "changed\n")
        stopped("a changed ignored submodule", repo, "uncommitted")


def test_r12_odd_and_unreadable_plans_count():
    passed = {"log": [verdict("PASS")]}
    qa_case("a status with extra text counts", "NOT FOUND", [passed, {"status": "IN PROGRESS (T2)"}])
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        plan(repo, "p0", **passed)
        locked = repo / plan(repo, "p1")
        locked.chmod(0)
        try:
            rc, status, out = qa(repo)
        finally:
            locked.chmod(0o644)
        check("an unreadable plan gives NOT FOUND", status == "NOT FOUND" and "unreadable: .agents/plans/p1.md" in out, out)


def test_r13_disputed_is_counted():
    out = qa_case("a disputed finding lowers a pass", "PASS WITH FOLLOW-UPS",
                  [{"log": [verdict("PASS"), finding(1, "HIGH", "DISPUTED")]}])
    check("disputed is counted", "disputed: CRITICAL 0 · HIGH 1" in out, out)


def test_r14_base_is_a_branch_name():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        git(repo, "push", "-q", "origin", "HEAD:refs/heads/trunk")
        git(repo, "switch", "-q", "-c", "trunk")
        for base in ("trunk~1", "trunk^", "main@{0}"):
            stopped(f"--base {base}", repo, "base", f"--base={base}")


def test_r15_r16_repeats_do_not_stall():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        plan(repo, "p", log=["2026-01-01 10:00 QA-1 HIGH OPEN " + "(" * 200_000])
        draft = write(d, "draft.md", "feat: x\n\n" + ".agents/plans/p.md " * 3000 + "\n\nQA status: FAIL\n")
        try:
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), "check-text", str(draft), "--root", str(repo)],
                               capture_output=True, text=True, env=ENV, timeout=10)
            check("repeated notes and parentheses are judged", r.returncode in (0, 1) and "Traceback" not in r.stderr,
                  r.stderr[-200:])
        except subprocess.TimeoutExpired:
            check("repeated notes and parentheses do not stall", False)


def test_r5_a_nested_example_stays_fenced():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        write(repo, ".agents/plans/p.md", "# Plan: x\nStatus: DONE · Ticket: APP-FEAT-001\n\n## Context\n```markdown\n```json\n"
              f"## Execution log\n{verdict('PASS')}\n```\n\n## Execution log\n2026-01-01 10:00 approved\n")
        rc, status, out = qa(repo)
        check("a nested example log is skipped", status == "NOT FOUND", out)


def test_r17_fences_never_hide_bad_news():
    late_fail = ["2026-01-02 10:00 QA: FAIL", finding(1, "HIGH", "OPEN")]
    for name, between in (("inline backticks", ["```npm test``` rerun by hand"]), ("an unclosed fence", ["```", "pasted output"]),
                          ("an unclosed fence and a heading", ["```", "## test output"])):
        out = qa_case(f"a fail after {name}", "FAIL", [{"log": [verdict("PASS"), *between, *late_fail]}])
        check(f"the finding after {name} is counted", "open: CRITICAL 0 · HIGH 1" in out, out)
    out = qa_case("a fail inside a closed fence in the log", "FAIL",
                  [{"log": [verdict("PASS"), "```", *late_fail, "```"]}])
    qa_case("a pass inside a fence in the log is no verdict", "NOT FOUND", [{"log": ["```", verdict("PASS"), "```"]}])
    qa_case("a fenced verification cannot close a finding", "FAIL",
            [{"log": [verdict("FAIL"), finding(1, "HIGH", "OPEN"), "```", finding(1, "HIGH", "FIXED-VERIFIED"),
                      verdict("PASS", "2026-01-02 10:00"), "```"]}])
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        write(repo, ".agents/plans/p.md", "# Plan: x\nStatus: DONE · Ticket: APP-FEAT-001\n\n## Context\n```\n\n## Execution log\n"
              f"{verdict('FAIL')}\n")
        rc, status, out = qa(repo)
        check("an unclosed fence before the log hides nothing", status == "FAIL", out)


def test_r18_headings_and_prose_about_the_status():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        commit(repo, ".github/pull_request_template.md", "## QA status\n", "docs: template")
        text = "feat: x\n\nAdds the QA status line to the report.\n\n## QA status\n\nQA status: NOT FOUND\n"
        rc, out = check_text(repo, d, text, "--template", ".github/pull_request_template.md")
        check("a template heading naming the status passes", rc == 0, out)


def test_r2_more_wordings():
    with tempfile.TemporaryDirectory() as d:
        repo = text_repo(d)
        for claim in ("QA: all checks passed", "QA outcome: PASS", "QA is passing", "[QA](https://x.invalid): PASS",
                      "Q.A. status: PASS", "QA run: PASS", "QA ✅", "QA tests are green: QA green"):
            failing(repo, d, f"claim {claim!r}", GOOD + claim + "\n", "qa-status")


def test_r12_an_unreadable_folder_counts():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        plan(repo, "p0", log=[verdict("PASS")])
        plan(repo, "sub/p1", log=[verdict("FAIL")])
        sub = repo / ".agents/plans/sub"
        sub.chmod(0)
        try:
            rc, status, out = qa(repo)
        finally:
            sub.chmod(0o755)
        check("an unreadable folder gives NOT FOUND", status == "NOT FOUND" and "unreadable: .agents/plans/sub" in out, out)


def test_r19_a_wrong_host_is_never_shown():
    mine = load(SCRIPT)
    for url in ("https://host.example/team/repo@v2.git", "https://evil.example/@github.com/o/r.git",
                "https://evil.example?x=@github.com/o/r.git"):
        shown = mine.mask(url)
        check(f"no invented host for {url}", shown == "https://***", shown)


def test_r20_a_skipped_template_is_not_dropped_silently():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        commit(repo, ".github/PULL_REQUEST_TEMPLATE/Bug (v2).md", "## Bug\n", "docs: template")
        text = "feat: x\n\nbody\n\nQA status: NOT FOUND\n"
        failing(repo, d, "a template skipped for its name", text, "template")
        rc, out = check_text(repo, d, text, "--without-template")
        check("the user may go on without it", rc == 0, out)
    text = skill_text()
    check("the skill asks about a skipped template", "`skipped:`" in text and "--without-template" in text)


def test_r21_loose_fail_needs_whole_words():
    for later in ("2026-01-02 10:00 note smart-qa: failure-path cases reviewed, none open",
                  "2026-01-02 10:00 note QA: failover tested"):
        qa_case(f"no fail in {later!r}", "PASS", [{"log": [verdict("PASS"), later]}])


def test_many_fences_do_not_stall():
    mine = load(SCRIPT)
    n = 100_000
    for name, lines in (("paired fences", ["```"] * n), ("long openers", ["`````x"] * (n // 2) + ["```"] * (n // 2)),
                        ("unclosed openers", ["```x"] * n)):
        start = time.process_time()
        mine.fenced(lines)
        check(f"{name} are read quickly", time.process_time() - start < 3, f"{time.process_time() - start:.1f}s")


def test_a_file_named_like_a_document_folder_is_no_error():
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        plan(repo, "p0", log=[verdict("PASS")])
        write(repo, "specs", "not a folder\n")
        rc, status, out = qa(repo)
        check("a file named specs changes nothing", status == "PASS" and "unreadable" not in out, out)


def test_qa1_qa2_underlined_headings_and_empty_sections():
    for eol in ("\n", "\r\n"):
        template = eol.join(["Summary", "=======", "", "Checks", "------", "", "## Tests", ""])
        with tempfile.TemporaryDirectory() as d:
            repo = make_repo(d)
            commit(repo, ".github/pull_request_template.md", template, "docs: template")
            path = ".github/pull_request_template.md"
            whole = "feat: x\n\nSummary\n=======\nit adds x\n\nChecks\n------\nnone\n\n## Tests\nran\n\nQA status: NOT FOUND\n"
            rc, out = check_text(repo, d, whole, "--template", path)
            check(f"underlined headings, filled ({eol!r}), pass", rc == 0, out)
            for name, text in (("no underlined heading", "feat: x\n\n## Tests\nran\n\nQA status: NOT FOUND\n"),
                               ("one of two underlined headings", whole.replace("Checks\n------\nnone\n\n", "")),
                               ("a rule is not a heading", whole.replace("Summary\n=======", "Summary\n\n---"))):
                failing(repo, d, f"{name} ({eol!r})", text, "template", "--template", path)
    with tempfile.TemporaryDirectory() as d:
        repo = make_repo(d)
        commit(repo, ".github/pull_request_template.md", "## Tests\n\n## Why\n", "docs: template")
        path = ".github/pull_request_template.md"
        status = "\nQA status: NOT FOUND\n"
        out = failing(repo, d, "an empty first section", "feat: x\n\n## Tests\n\n## Why\nbecause\n" + status, "template", "--template", path)
        check("the empty section is named, not quoted", "`tests`" in out and "because" not in out, out)
        failing(repo, d, "an empty last section", "feat: x\n\nQA status: NOT FOUND\n\n## Tests\nran\n\n## Why\n", "template",
                "--template", path)
        failing(repo, d, "all sections empty", "feat: x\n\n## Tests\n\n## Why\n" + status, "template", "--template", path)
        for name, text in (("one line each", "feat: x\n\n## Tests\nran\n\n## Why\nbecause\n" + status),
                           ("a sub-section with text", "feat: x\n\n## Tests\n\n### Unit\nran\n\n## Why\nbecause\n" + status),
                           ("a code block", "feat: x\n\n## Tests\n```\nran\n```\n\n## Why\nN/A\n" + status),
                           ("the status line as the text", "feat: x\n\n## Tests\nran\n\n## Why\n" + status.strip() + "\n")):
            rc, out = check_text(repo, d, text, "--template", path)
            check(f"{name} passes", rc == 0, out)
        failing(repo, d, "an empty sub-section only", "feat: x\n\n## Tests\n### Unit\n\n## Why\nbecause\n" + status, "template",
                "--template", path)


def test_qa1_edges_of_the_heading_reader():
    mine = load(SCRIPT)
    cases = (("front matter is no heading", "---\nname: x\nlabels: y\n---\n## A\nbody\n", ["a"]),
             ("a table is no heading", "head | head\n--- | ---\ncell | cell\n\n|a|b|\n|---|---|\n## B\nx\n", ["b"]),
             ("a list item over a rule is no heading", "- item\n---\n## C\nx\n", ["c"]),
             ("a text line over equals is level one", "Title\n=====\n## D\nx\n", ["title", "d"]),
             ("a rule after a blank line is no heading", "text\n\n---\n## E\nx\n", ["e"]),
             ("underlines in code and comments are text", "```\nTitle\n=====\n```\n<!--\nNote\n----\n-->\n## F\nx\n", ["f"]))
    for name, text, want in cases:
        check(name, mine.headings(text) == want, f"{mine.headings(text)}")
    start = time.process_time()
    mine.outline("# a\n" + "## b\n" * 100_000 + "x\n" * 100_000 + "t\n=\n" * 50_000)
    check("a long outline is read quickly", time.process_time() - start < 3, f"{time.process_time() - start:.1f}s")


# Part 2: the push step and the pull request step, against a local bare repository and a stand-in `gh`.
GH_STUB = """#!{py}
import json, os, sys
state, args = os.environ["GH_STATE"], sys.argv[1:]
with open(os.path.join(state, "calls.log"), "a") as log:
    log.write(" ".join(args) + "\\n")
with open(os.path.join(state, "env.log"), "a") as seen:
    seen.write("GH_HOST=%s GH_REPO=%s\\n" % (os.environ.get("GH_HOST"), os.environ.get("GH_REPO")))
def prs():
    with open(os.path.join(state, "prs.json")) as f:
        return json.load(f)
def save(items):
    with open(os.path.join(state, "prs.json"), "w") as f:
        json.dump(items, f)
def opt(name):
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
if args[:2] == ["auth", "status"]:
    ok = os.environ.get("GH_AUTH", "1") == "1" and opt("--hostname") in os.environ.get("GH_HOSTS", "github.com").split(",")
    sys.exit(0 if ok else 1)
if args[:2] == ["pr", "list"]:
    print(json.dumps([p for p in prs() if p["headRefName"] == opt("--head")][:int(opt("--limit") or 30)]))
    sys.exit(0)
if args[:2] == ["pr", "create"]:
    if os.environ.get("GH_FAIL") == "1":
        print("boom", file=sys.stderr)
        sys.exit(1)
    body, n = sys.stdin.read(), len(prs()) + 1
    item = {{"number": n, "url": "https://github.com/o/r/pull/%d" % n, "title": opt("--title"), "body": body,
             "baseRefName": opt("--base"), "isDraft": "--draft" in args, "isCrossRepository": False, "headRefName": opt("--head")}}
    save(prs() + [item])
    print(item["url"])
    sys.exit(0)
if args[:2] == ["pr", "edit"]:
    body, items = sys.stdin.read(), prs()
    for item in items:
        if str(item["number"]) == args[2]:
            item["title"], item["body"] = opt("--title"), body
    save(items)
    print("https://github.com/o/r/pull/" + args[2])
    sys.exit(0)
sys.exit(2)
"""
SSH_STUB = """#!/bin/sh
for a in "$@"; do last="$a"; done
case "$last" in
  git-receive-pack*) exec git receive-pack "$BARE" ;;
  git-upload-pack*) exec git upload-pack "$BARE" ;;
esac
exit 1
"""
BRANCH = "feature/APP-FEAT-001-x"


def world(d, url="git@github.com:o/r.git", branch=BRANCH, gh=True, **extra):
    """(repo, bare, env, state folder): `origin` leads through a stub ssh to a local bare repository."""
    repo = make_repo(d, branch=branch)
    git(repo, "remote", "set-url", "origin", url)
    bin_dir, state = Path(d) / "bin", Path(d) / "gh-state"
    bin_dir.mkdir()
    state.mkdir()
    (state / "prs.json").write_text("[]")
    (bin_dir / "ssh").write_text(SSH_STUB)
    (bin_dir / "ssh").chmod(0o755)
    keep = [p for p in os.environ["PATH"].split(os.pathsep)
            if not (Path(p) / "gh").exists() and not (Path(p) / "glab").exists()]  # no real gh or glab
    if gh:
        (bin_dir / "gh").write_text(GH_STUB.format(py=sys.executable))
        (bin_dir / "gh").chmod(0o755)
    env = dict(ENV, PATH=os.pathsep.join([str(bin_dir), *keep]), GH_STATE=str(state), BARE=str(Path(d) / "bare.git"),
               GIT_SSH_COMMAND=str(bin_dir / "ssh"), **extra)
    return repo, Path(d) / "bare.git", env, state


def run_in(env, *args):
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env, timeout=120)
    return r.returncode, r.stdout + r.stderr


def calls(state):
    log = Path(state) / "calls.log"
    return log.read_text().splitlines() if log.exists() else []


def tip(repo, ref):
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", ref], capture_output=True, text=True, env=ENV)
    return r.stdout.strip() or None


def print_of(out, key):
    """The last `key: value` line: a body shown in the output cannot fake it."""
    found = re.findall(rf"^{key}: (.+)$", out, re.M)
    return found[-1] if found else None


def test_push_step_pushes_only_the_branch():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = world(d)
        repo_before, bare_before = fingerprint(repo), fingerprint(bare)
        rc, out = run_in(env, "plan-push", "--root", repo)
        want = ["step: push", "platform: github", "repo: o/r", f"branch: {BRANCH}", "remote branch: new", "commits to push: 1", "READY"]
        check("plan-push is ready", rc == 0 and all(w in out for w in want), f"rc={rc} {out!r}")
        check("plan-push changes nothing", fingerprint(repo) == repo_before and fingerprint(bare) == bare_before)
        check("plan-push asks gh only for its sign-in", all(c.startswith("auth status") for c in calls(state)), str(calls(state)))
        fp = print_of(out, "fingerprint")
        rc, out = run_in(env, "push", "--root", repo, "--confirm", fp)
        check("push succeeds", rc == 0 and "pushed:" in out, f"rc={rc} {out!r}")
        check("the branch reached the bare repository", tip(bare, f"refs/heads/{BRANCH}") == tip(repo, "HEAD"))
        check("the remote-tracking ref moved with it", tip(repo, f"refs/remotes/origin/{BRANCH}") == tip(repo, "HEAD"))
        check("push opened nothing", all(c.startswith("auth status") for c in calls(state)), str(calls(state)))
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("a second plan has nothing to push", rc == 1 and "NOTHING TO PUSH" in out, f"rc={rc} {out!r}")


def test_push_refusals():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = world(d)
        rc, out = run_in(env, "plan-push", "--root", repo)
        fp = print_of(out, "fingerprint")
        bare_before = fingerprint(bare)
        rc, _ = run_in(env, "push", "--root", repo)
        check("push without a fingerprint is refused", rc != 0 and fingerprint(bare) == bare_before)
        rc, out = run_in(env, "push", "--root", repo, "--confirm", "0" * 64)
        check("a wrong fingerprint is refused", rc == 1 and fingerprint(bare) == bare_before, out)
        commit(repo, "c.txt", "c\n", "feat: c")
        rc, out = run_in(env, "push", "--root", repo, "--confirm", fp)
        check("a fingerprint of an older commit is refused", rc == 1 and "plan-push again" in out and fingerprint(bare) == bare_before, out)
    with tempfile.TemporaryDirectory() as d:  # the remote gained a different commit on this branch meanwhile
        repo, bare, env, state = world(d)
        rc, out = run_in(env, "plan-push", "--root", repo)
        fp = print_of(out, "fingerprint")
        other = Path(d) / "other"
        subprocess.run(["git", "clone", "-q", str(bare), str(other)], check=True, env=ENV)
        commit(other, "z.txt", "z\n", "other work")
        git(other, "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}")
        theirs = tip(bare, f"refs/heads/{BRANCH}")
        rc, out = run_in(env, "push", "--root", repo, "--confirm", fp)
        check("a rejected push is reported and never forced", rc == 1 and "STOP" in out and tip(bare, f"refs/heads/{BRANCH}") == theirs, f"rc={rc} {out!r}")
    with tempfile.TemporaryDirectory() as d:  # behind or diverged as last fetched
        repo, bare, env, state = world(d)
        commit(repo, "c2.txt", "c2\n", "feat: c2")
        rc, out = run_in(env, "plan-push", "--root", repo)
        run_in(env, "push", "--root", repo, "--confirm", print_of(out, "fingerprint"))
        git(repo, "reset", "-q", "--hard", "HEAD~1")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("a branch behind the remote is not pushed", rc == 1 and "STOP" in out and "behind" in out, f"rc={rc} {out!r}")


def test_text_only_cases_push_nothing():
    cases = (("an ambiguous URL", dict(url="https://evil.example/@github.com/o/r.git"), {}),
             ("a path with an at sign", dict(url="https://host.example/team/repo@v2.git"), {}),
             ("another platform", dict(url="git@bitbucket.org:o/r.git"), {}),
             ("an unknown host", dict(url="git@git.example.org:o/r.git"), {}),
             ("a signed-out gh", {}, dict(GH_AUTH="0")), ("no gh", dict(gh=False), {}))
    for name, kw, extra in cases:
        with tempfile.TemporaryDirectory() as d:
            repo, bare, env, state = world(d, **kw, **extra)
            bare_before = fingerprint(bare)
            rc, out = run_in(env, "plan-push", "--root", repo)
            check(f"{name}: text only", rc == 1 and "TEXT ONLY:" in out and "READY" not in out, f"rc={rc} {out!r}")
            rc, out = run_in(env, "push", "--root", repo, "--confirm", "0" * 64)
            check(f"{name}: nothing pushed", rc == 1 and fingerprint(bare) == bare_before and tip(bare, f"refs/heads/{BRANCH}") is None, out)
    with tempfile.TemporaryDirectory() as d:  # two push URLs
        repo, bare, env, state = world(d)
        git(repo, "remote", "set-url", "--push", "origin", "https://github.com/o/r.git")
        git(repo, "remote", "set-url", "--add", "--push", "origin", "https://gitlab.com/o/r.git")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("two push URLs: text only", rc == 1 and "TEXT ONLY:" in out, out)


def test_destinations_are_shown_masked_and_enterprise_hosts_work():
    token = "tok" + "en123456"
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = world(d, url=f"https://user:{token}@github.com/o/r.git")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("a token in the URL is masked", rc == 0 and token not in out and "https://***@github.com/o/r.git" in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = world(d, url="git@ghe.example.org:team/app.git", GH_HOSTS="github.com,ghe.example.org")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("a host that gh accepts is GitHub", rc == 0 and "host: ghe.example.org" in out and "repo: team/app" in out, out)


DRAFT_OK = "feat: add x\n\n## What changed\nx\n\nQA status: NOT FOUND\n"


def pushed_world(d, prefill=None, **kw):
    """A world whose branch is already on the remote (the push step ran), plus a draft file."""
    repo, bare, env, state = world(d, **kw)
    if prefill:
        prefill(repo)
    rc, out = run_in(env, "plan-push", "--root", repo)
    rc, out = run_in(env, "push", "--root", repo, "--confirm", print_of(out, "fingerprint"))
    assert rc == 0, out
    return repo, bare, env, state, write(d, "draft.md", DRAFT_OK)


def pr_args(repo, draft, *more):
    return ["--root", repo, *more] if draft is None else [draft, "--root", repo, *more]


def verbs(state):
    return {" ".join(c.split()[:2]) for c in calls(state)}


def test_pr_step_needs_the_branch_on_the_remote():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = world(d)
        draft = write(d, "draft.md", DRAFT_OK)
        bare_before = fingerprint(bare)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("a branch that is not pushed stops with push first", rc == 1 and "push first" in out and "READY" not in out, out)
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", "0" * 64))
        check("the pull request step never pushes", rc == 1 and fingerprint(bare) == bare_before and "pr create" not in verbs(state), out)


def test_pr_step_creates_then_updates_one_pull_request():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        bare_before = fingerprint(bare)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        want = ["step: pull request", "action: create", "title: feat: add x", "x", "QA status: NOT FOUND", "READY"]
        check("plan-pr is ready", rc == 0 and all(w in out for w in want), f"rc={rc} {out!r}")
        check("plan-pr asks gh only to read", verbs(state) <= {"auth status", "pr list"}, str(calls(state)))
        fp = print_of(out, "fingerprint")
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", fp))
        check("pr stops at the QA gate", rc == 1 and "--accept-qa" in out and "pr create" not in verbs(state), out)
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", fp, "--accept-qa", "PASS"))
        check("a wrong accepted status is refused", rc == 1 and "pr create" not in verbs(state), out)
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", fp, "--accept-qa", "NOT FOUND"))
        check("pr creates the pull request", rc == 0 and "pull request: https://github.com/o/r/pull/1" in out, f"rc={rc} {out!r}")
        made = json.loads((state / "prs.json").read_text())
        check("one pull request with the checked text", len(made) == 1 and made[0]["title"] == "feat: add x"
              and made[0]["baseRefName"] == "main" and made[0]["headRefName"] == BRANCH and "QA status: NOT FOUND" in made[0]["body"], str(made))
        check("pr pushed nothing", fingerprint(bare) == bare_before)
        write(d, "draft.md", DRAFT_OK.replace("feat: add x", "feat: add x, reworded"))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("the next plan updates", rc == 0 and "action: update #1" in out and "current title (data from the server): feat: add x" in out, out)
        fp = print_of(out, "fingerprint")
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", fp, "--accept-qa", "NOT FOUND"))
        made = json.loads((state / "prs.json").read_text())
        check("pr updates without a second creation", rc == 0 and len(made) == 1 and made[0]["title"] == "feat: add x, reworded"
              and sum(c.startswith("pr create") for c in calls(state)) == 1, f"rc={rc} {out!r} {made}")
        check("only these gh commands ever ran", verbs(state) <= {"auth status", "pr list", "pr create", "pr edit"}, str(verbs(state)))


def test_pr_step_refusals():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        fp = print_of(out, "fingerprint")
        write(d, "draft.md", DRAFT_OK.replace("x\n\nQA", "changed\n\nQA"))
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", fp, "--accept-qa", "NOT FOUND"))
        check("a changed draft is refused", rc == 1 and "plan-pr again" in out and "pr create" not in verbs(state), out)
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--confirm", "0" * 64, "--accept-qa", "NOT FOUND"))
        check("a wrong fingerprint is refused", rc == 1 and "pr create" not in verbs(state), out)
        commit(repo, "c.txt", "c\n", "feat: c")
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("a new commit needs a new push", rc == 1 and "push first" in out, out)
    with tempfile.TemporaryDirectory() as d:  # an ambiguous push URL, after a successful push
        repo, bare, env, state, draft = pushed_world(d)
        git(repo, "remote", "set-url", "--push", "origin", "https://evil.example/@github.com/o/r.git")
        for step, more in (("plan-pr", ()), ("pr", ("--confirm", "0" * 64, "--accept-qa", "NOT FOUND"))):
            rc, out = run_in(env, step, *pr_args(repo, draft, *more))
            check(f"{step}: an ambiguous push URL is text only", rc == 1 and "TEXT ONLY:" in out and "pr create" not in verbs(state), out)
    with tempfile.TemporaryDirectory() as d:  # gh fails
        repo, bare, env, state, draft = pushed_world(d)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        rc, out = run_in(dict(env, GH_FAIL="1"), "pr", *pr_args(repo, draft, "--confirm", print_of(out, "fingerprint"), "--accept-qa", "NOT FOUND"))
        check("a failing gh is reported", rc == 1 and "STOP" in out and json.loads((state / "prs.json").read_text()) == [], out)


def test_pr_step_refuses_a_text_the_check_refuses():
    def with_template(repo):
        commit(repo, ".github/pull_request_template.md", "## Tests\n", "docs: template")
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d, prefill=with_template)
        template = (".github/pull_request_template.md",)
        for name, text, extra, rule in (("an HTML comment", DRAFT_OK.replace("x\n", "x\n<!-- hint -->\n"), ("--without-template",), "comment"),
                                        ("another QA wording", DRAFT_OK + "QA: PASS\n", ("--without-template",), "qa-status"),
                                        ("a missing template heading", DRAFT_OK, ("--template", *template), "template")):
            write(d, "draft.md", text)
            rc, out = run_in(env, "plan-pr", *pr_args(repo, draft, *extra))
            check(f"plan-pr refuses {name}", rc == 1 and f"FAIL {rule}" in out and "READY" not in out, out)
        check("the text check came before any pull request lookup", "pr list" not in verbs(state), str(calls(state)))
        write(d, "draft.md", DRAFT_OK.replace("x\n", "x\n\n## Tests\nran\n"))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft, "--template", *template))
        check("a filled template passes", rc == 0 and "READY" in out, out)


def test_pr_step_looks_only_at_pull_requests_of_this_repository():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        base = {"number": 7, "url": "https://github.com/o/r/pull/7", "title": "t", "body": "b", "baseRefName": "main",
                "isDraft": False, "headRefName": BRANCH}
        (state / "prs.json").write_text(json.dumps([dict(base, isCrossRepository=True)]))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("a pull request from a fork is not ours", rc == 0 and "action: create" in out, out)
        (state / "prs.json").write_text(json.dumps([dict(base, isCrossRepository=False, baseRefName="develop")]))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("a different base is reported, not changed", rc == 0 and "action: update #7" in out and "develop" in out, out)
        (state / "prs.json").write_text(json.dumps([dict(base, isCrossRepository=False), dict(base, number=8, isCrossRepository=False)]))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("several open pull requests are not guessed between", rc == 1 and "STOP" in out and "READY" not in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft, "--draft"))
        rc, out = run_in(env, "pr", *pr_args(repo, draft, "--draft", "--confirm", print_of(out, "fingerprint"), "--accept-qa", "NOT FOUND"))
        check("--draft opens a draft request", rc == 0 and json.loads((state / "prs.json").read_text())[0]["isDraft"] is True, out)


def test_skill_names_every_option_of_the_send_commands():
    text = skill_text()
    for command in ("plan-push", "push", "plan-pr", "pr"):
        helped = subprocess.run([sys.executable, "-I", str(SCRIPT), command, "--help"], capture_output=True, text=True, env=ENV)
        options = set(re.findall(r"--[a-z][a-z-]*", helped.stdout)) - {"--help"}
        check(f"{command} has options to name", bool(options), helped.stdout[:80])
        for option in sorted(options):
            check(f"the skill names {option} of {command}", option in text)


def test_skill_keeps_the_two_approvals_apart():
    text = skill_text()
    for needle in ("only after the user's yes", "never starts the other", "`pr-tools.py push`", "`pr-tools.py pr`"):
        check(f"the skill says {needle}", needle in text, needle)
    check("the skill no longer claims to send nothing", "This version sends nothing" not in text)


# The review findings of part 2 (R-30 to R-36), one regression test each.
def test_r30_what_is_shown_is_what_is_sent():
    mine = load(SCRIPT)
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        hidden = {"a right-to-left override": "‮", "a zero-width space": "​", "a tag character": "\U000e0041",
                  "a soft hyphen": "­", "a NUL": "\x00", "a form feed": "\x0c", "a line separator": " "}
        for name, ch in hidden.items():
            for where, text in (("title", DRAFT_OK.replace("add x", f"add{ch}x")), ("body", DRAFT_OK.replace("\nx\n", f"\nx{ch}\n"))):
                write(d, "draft.md", text)
                rc, out = run_in(env, "check-text", draft, "--root", repo)
                check(f"{name} in the {where} fails", rc == 1 and "FAIL hidden-text" in out and ch not in out, out)
                rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
                check(f"plan-pr refuses {name} in the {where}", rc == 1 and "READY" not in out, out)
        write(d, "draft.md", DRAFT_OK.replace("add x", "add \U0001F468‍\U0001F469‍\U0001F467 می‌خواهم").replace("\nx\n", "\n\ttab\n"))
        rc, out = run_in(env, "check-text", draft, "--root", repo)
        check("an emoji joiner, a half-space and a tab are fine", rc == 0, out)
    check("a NUL cannot crash gh_run", mine.gh_run(["x\x00"])[0] is None)


def test_r31_gh_is_always_told_the_host():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        env = dict(env, GH_HOST="ghe.corp.example", GH_REPO="evil/other")
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        listed = [c for c in calls(state) if c.startswith("pr list")]
        check("the list call names the host", rc == 0 and listed and "-R github.com/o/r" in listed[-1], f"{out!r} {listed}")
        seen = (state / "env.log").read_text().splitlines()
        check("GH_HOST and GH_REPO never reach gh", seen and all(s == "GH_HOST=None GH_REPO=None" for s in seen), str(seen))


def test_r32_the_repository_is_exactly_owner_and_name():
    for url, ok in (("https://github.com/a/b/c/d.git", False), ("https://github.com/only.git", False), ("git@github.com:o/r.git", True),
                    ("ssh://git@github.com:22/o/r.git", True), ("git@github.com:/o/r.git", True), ("https://github.com/o/r/", True)):
        with tempfile.TemporaryDirectory() as d:
            repo, bare, env, state = world(d, url=url)
            rc, out = run_in(env, "plan-push", "--root", repo)
            check(f"{url} is {'accepted' if ok else 'text only'}", (rc == 0 and "repo: o/r" in out) if ok else (rc == 1 and "TEXT ONLY:" in out), out)


def test_r33_many_fork_pull_requests_do_not_hide_ours():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        base = {"number": 1, "url": "u", "title": "t", "body": "b", "baseRefName": "main", "isDraft": False, "headRefName": BRANCH}
        forks = [dict(base, number=n, isCrossRepository=True) for n in range(2, 14)]
        (state / "prs.json").write_text(json.dumps(forks + [dict(base, isCrossRepository=False)]))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("our pull request is found behind twelve forks", rc == 0 and "action: update #1" in out, out)
        (state / "prs.json").write_text(json.dumps([dict(base, number=n, isCrossRepository=True) for n in range(2, 102)]))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("a full page is not trusted", rc == 1 and "STOP" in out and "READY" not in out, out)


def test_r34_a_cut_body_says_so():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state, draft = pushed_world(d)
        old = {"number": 1, "url": "u", "title": "t", "body": "b" * 3000, "baseRefName": "main", "isDraft": False,
               "headRefName": BRANCH, "isCrossRepository": False}
        (state / "prs.json").write_text(json.dumps([old]))
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        check("the cut is marked with its size", rc == 0 and "(truncated, 1000 more characters)" in out, out[-300:])


def test_r35_push_options_and_the_skill_rules():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = world(d)
        git(repo, "config", "push.pushOption", "merge_request.merge_when_pipeline_succeeds")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("a push option in the config is refused", rc == 1 and "STOP" in out and "push.pushOption" in out and "READY" not in out, out)
    text = skill_text()
    check("Step 8 re-plans after a changed plan", "plan changed" in text and "run `plan-pr` again" in text)
    check("the skill tells the user to fetch when the remote ref is stale", "git fetch" in text and "yourself" in text)


def test_r36_honest_docstring_and_timeouts():
    mine = load(SCRIPT)
    check("the docstring does not claim to be read-only", "never contacts a remote" not in (mine.__doc__ or ""))
    saved = mine.gh_run
    try:
        for why, word in (("FileNotFoundError", "not installed"), ("TimeoutExpired", "did not answer")):
            mine.gh_run = lambda args, stdin=None, why=why: (None, "", why)
            dest, reason = mine.github_destination({"urls": ["git@github.com:o/r.git"], "platform": "github"})
            check(f"{why} is worded as '{word}'", dest is None and word in reason, reason)
    finally:
        mine.gh_run = saved
    with tempfile.TemporaryDirectory() as d:  # a create that times out may have created the pull request
        repo, bare, env, state, draft = pushed_world(d)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, draft))
        ns = type("A", (), dict(root=str(repo), base=None, plan=None, template=None, without_template=False, draft=False,
                                draft_file=str(draft), confirm=print_of(out, "fingerprint"), accept_qa="NOT FOUND"))()
        real = mine.gh_run
        mine.gh_run = lambda args, stdin=None: (None, "", "TimeoutExpired") if args[:2] == ["pr", "create"] else real(args, stdin)
        saved_env = dict(os.environ)
        os.environ.update(env)
        try:
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = mine.cmd_pr(ns)
        finally:
            mine.gh_run = real
            os.environ.clear()
            os.environ.update(saved_env)
        check("a timed-out create says the pull request may exist", code == 1 and "may exist" in buf.getvalue() and "plan-pr" in buf.getvalue(), buf.getvalue())


def test_qa1_the_fork_limit_is_documented():
    for name, text in (("README", (ROOT / "README.md").read_text()), ("the skill", skill_text())):
        check(f"{name} says a fork workflow is not supported", re.search(r"fork workflow[^.]*not supported", text) is not None)


GLAB_STUB = """#!{py}
import json, os, sys
state, args = os.environ["GLAB_STATE"], sys.argv[1:]
with open(os.path.join(state, "calls.log"), "a") as f:
    f.write(" ".join(args) + "\\n")
with open(os.path.join(state, "env.log"), "a") as f:
    f.write(f"GITLAB_HOST={{os.environ.get('GITLAB_HOST')}} GITLAB_URI={{os.environ.get('GITLAB_URI')}}\\n")
def mrs():
    with open(os.path.join(state, "mrs.json")) as f:
        return json.load(f)
def save(items):
    with open(os.path.join(state, "mrs.json"), "w") as f:
        json.dump(items, f)
def opt(name):
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
if args[:2] == ["auth", "status"]:
    ok = os.environ.get("GLAB_AUTH", "1") == "1" and opt("--hostname") in os.environ.get("GLAB_HOSTS", "gitlab.com").split(",")
    sys.exit(0 if ok else 1)
if args[:2] == ["mr", "list"]:
    src = opt("--source-branch") or opt("-s")
    print(json.dumps([m for m in mrs() if m.get("source_branch") == src][:int(opt("--per-page") or 100)]))
    sys.exit(0)
if args[:2] == ["mr", "create"]:
    if os.environ.get("GLAB_FAIL") == "1":
        print("boom", file=sys.stderr)
        sys.exit(1)
    body, n = sys.stdin.read(), len(mrs()) + 1
    item = {{"iid": n, "web_url": "https://gitlab.com/o/r/-/merge_requests/%d" % n, "title": opt("--title") or opt("-t"),
             "description": body, "target_branch": opt("--target-branch") or opt("-b"),
             "draft": "--draft" in args, "source_branch": opt("--source-branch") or opt("-s")}}
    save(mrs() + [item])
    print(item["web_url"])
    sys.exit(0)
if args[:2] == ["mr", "update"]:
    if os.environ.get("GLAB_FAIL") == "1":
        print("boom", file=sys.stderr)
        sys.exit(1)
    body, items = sys.stdin.read(), mrs()
    for item in items:
        if str(item["iid"]) == args[2]:
            item["title"], item["description"] = opt("--title") or opt("-t"), body
    save(items)
    print("https://gitlab.com/o/r/-/merge_requests/" + args[2])
    sys.exit(0)
sys.exit(2)
"""


def gitlab_world(d, url="git@gitlab.com:o/r.git", branch=BRANCH, glab=True, **extra):
    repo = make_repo(d, branch=branch)
    git(repo, "remote", "set-url", "origin", url)
    bin_dir, state = Path(d) / "bin", Path(d) / "glab-state"
    bin_dir.mkdir()
    state.mkdir()
    (state / "mrs.json").write_text("[]")
    (bin_dir / "ssh").write_text(SSH_STUB)
    (bin_dir / "ssh").chmod(0o755)
    keep = [p for p in os.environ["PATH"].split(os.pathsep)
            if not (Path(p) / "gh").exists() and not (Path(p) / "glab").exists()]
    if glab:
        (bin_dir / "glab").write_text(GLAB_STUB.format(py=sys.executable))
        (bin_dir / "glab").chmod(0o755)
    env = dict(ENV, PATH=os.pathsep.join([str(bin_dir), *keep]), GLAB_STATE=str(state), BARE=str(Path(d) / "bare.git"),
               GIT_SSH_COMMAND=str(bin_dir / "ssh"), **extra)
    return repo, Path(d) / "bare.git", env, state


def test_t13_gitlab_plan_push_and_plan_pr():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = gitlab_world(d)
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("gitlab plan-push is ready", rc == 0 and "platform: gitlab" in out and "repo: o/r" in out and "READY" in out, out)
        check("gitlab plan-push only checks auth status", all(c.startswith("auth status") for c in calls(state)), str(calls(state)))
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}"], env=env, check=True)
        draft = Path(d) / "draft.md"
        draft.write_text("GitLab MR title\n\nBody\n\nQA status: NOT FOUND\n")
        rc, out = run_in(env, "plan-pr", str(draft), "--root", repo)
        check("gitlab plan-pr shows create", rc == 0 and "action: create" in out and "READY" in out, out)
        check("gitlab plan-pr makes read calls only", all(c.startswith(("auth status", "mr list")) for c in calls(state)), str(calls(state)))
        (state / "mrs.json").write_text(json.dumps([{"iid": 7, "web_url": "https://gitlab.com/o/r/-/merge_requests/7",
                                                     "title": "Old MR", "description": "Old body", "target_branch": "main",
                                                     "draft": False, "source_branch": BRANCH}]))
        rc, out = run_in(env, "plan-pr", str(draft), "--root", repo)
        check("gitlab plan-pr shows update with current title and body",
              rc == 0 and "action: update !7" in out and "current title (data from the server): Old MR" in out and "Old body" in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo, _, env, _ = gitlab_world(d, glab=False)
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("missing glab gives TEXT ONLY", rc == 1 and "TEXT ONLY:" in out and "glab is not installed" in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo, _, env, _ = gitlab_world(d, GLAB_AUTH="0")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("signed-out glab gives TEXT ONLY", rc == 1 and "TEXT ONLY:" in out and "not signed in" in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo, _, env, _ = gitlab_world(d, url="git@gitlab.com:g/sub/r.git")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("gitlab subgroup repo is accepted", rc == 0 and "repo: g/sub/r" in out, out)
    with tempfile.TemporaryDirectory() as d:
        repo, _, env, _ = gitlab_world(d, url="git@gitlab.example.com:g/sub/r.git", GLAB_HOSTS="gitlab.example.com")
        rc, out = run_in(env, "plan-push", "--root", repo)
        check("custom gitlab host falls back to glab", rc == 0 and "host: gitlab.example.com" in out and "repo: g/sub/r" in out, out)


def test_t14_gitlab_push_and_pr():
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = gitlab_world(d)
        rc, out = run_in(env, "plan-push", "--root", repo)
        fp = print_of(out, "fingerprint")
        rc, out = run_in(env, "push", "--root", repo, "--confirm", fp)
        check("gitlab push succeeds without opening MR", rc == 0 and "pushed:" in out, out)
        check("gitlab push did not call mr create or update", all(c.startswith("auth status") for c in calls(state)), str(calls(state)))
        check("gitlab branch reached bare repo", tip(bare, f"refs/heads/{BRANCH}") == tip(repo, "HEAD"))
        draft = Path(d) / "draft.md"
        draft.write_text("First GitLab MR\n\nBody\n\nQA status: NOT FOUND\n")
        rc, out = run_in(env, "plan-pr", str(draft), "--root", repo, "--draft")
        fp = print_of(out, "fingerprint")
        rc, out = run_in(env, "pr", str(draft), "--root", repo, "--draft", "--confirm", fp, "--accept-qa", "NOT FOUND")
        check("gitlab pr creates one MR", rc == 0 and "merge request: https://gitlab.com/o/r/-/merge_requests/1" in out, out)
        draft.write_text("Updated GitLab MR\n\nNew body\n\nQA status: NOT FOUND\n")
        rc, out = run_in(env, "plan-pr", str(draft), "--root", repo)
        fp2 = print_of(out, "fingerprint")
        rc, out = run_in(env, "pr", str(draft), "--root", repo, "--confirm", fp2, "--accept-qa", "NOT FOUND")
        check("gitlab pr updates the same MR", rc == 0 and "merge request: https://gitlab.com/o/r/-/merge_requests/1" in out, out)
        items = json.loads((state / "mrs.json").read_text())
        check("only one MR exists after update", len(items) == 1 and items[0]["title"] == "Updated GitLab MR", str(items))
        logged = calls(state)
        check("no merge, approve, close or delete call",
              not any(any(w in c.split() for w in ("merge", "approve", "close", "delete")) for c in logged), str(logged))
        seen_env = (state / "env.log").read_text().splitlines()
        check("GITLAB_HOST and GITLAB_URI never reach glab",
              seen_env and all(s == "GITLAB_HOST=None GITLAB_URI=None" for s in seen_env), str(seen_env))
    with tempfile.TemporaryDirectory() as d:
        repo, bare, env, state = gitlab_world(d)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}"], env=env, check=True)
        git(repo, "commit", "--amend", "--no-edit", "-m", "diverged")
        git(repo, "update-ref", "-d", f"refs/remotes/origin/{BRANCH}")
        rc, out = run_in(env, "plan-push", "--root", repo)
        fp = print_of(out, "fingerprint")
        rc, out = run_in(env, "push", "--root", repo, "--confirm", fp)
        check("rejected gitlab push stops and forces nothing", rc == 1 and "STOP: the push was rejected" in out, out)
        rc, out = run_in(env, "plan-pr", *pr_args(repo, write(d, "d.md", DRAFT_OK)))
        check("plan-pr still refuses when remote branch is not up to date", rc == 1 and "STOP: push first" in out, out)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
            except Exception as e:  # a broken case is a failure, and the other cases still run
                FAILS.append(f"FAIL {name} raised {type(e).__name__}: {e}")
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all pr-tools tests passed")


if __name__ == "__main__":
    main()
