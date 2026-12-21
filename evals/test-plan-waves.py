#!/usr/bin/env python3
"""Tests for skills/smart-orchestration/scripts/plan-waves.py.

  python3 -I evals/test-plan-waves.py

Standard library only. Exit 0: all pass. Exit 1: at least one failure.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "smart-orchestration" / "scripts" / "plan-waves.py"
FAILS = []


def run(plan, *extra):
    p = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(plan), *map(str, extra)],
        capture_output=True,
        text=True,
    )
    return p.returncode, p.stdout, p.stderr


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name}: {detail}")


def make_plan(tasks_text, ticket="none"):
    return (
        f"# Plan: sample\n"
        f"Status: APPROVED · Revision: 1 · Ticket: {ticket} · Run reference: x\n\n"
        f"## Context\nwhy\n\n"
        f"## Findings\nnone\n\n"
        f"## Tasks\n{tasks_text}\n"
        f"## Verification\n- none\n\n"
        f"## Execution log\n"
    )


def write(d, name, text):
    p = Path(d) / name
    p.write_text(text)
    return p


def test_parallel_independent_tasks():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [ ] T1 add api — `api/users.py` · Accept: works · Verify: `echo ok`\n"
            "- [ ] T2 add ui — `ui/Users.tsx` · Accept: works · Verify: `echo ok`\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p)
        lines = [ln for ln in out.strip().splitlines() if ln]
        check("independent tasks exit 0", rc == 0, f"rc={rc} err={err}")
        check("independent tasks PARALLEL", lines and lines[0] == "PARALLEL", out)
        check("independent tasks single wave", len(lines) == 2 and "Wave 1:" in lines[1], out)
        check("independent tasks both in wave 1", len(lines) == 2 and "T1" in lines[1] and "T2" in lines[1], out)


def test_blocked_by_waves():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [ ] DEMO-T1 build schema — `db/schema.sql` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] DEMO-T2 build api — `api/orders.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: DEMO-T1\n"
            "- [ ] DEMO-T3 build ui — `frontend/Orders.tsx` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: DEMO-T1\n"
        )
        p = write(d, "plan.md", make_plan(tasks, ticket="DEMO"))
        rc, out, err = run(p, "--json")
        check("blocked_by exit 0", rc == 0, f"rc={rc} err={err}")
        data = json.loads(out) if rc == 0 and out.strip() else {}
        waves = [[t["id"] for t in w] for w in data.get("waves", [])]
        check("blocked_by mode PARALLEL", data.get("mode") == "PARALLEL", out)
        check("blocked_by wave separation", waves == [["DEMO-T1"], ["DEMO-T2", "DEMO-T3"]], out)


def test_file_overlap_guard():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [ ] T1 edit router — `api/router.py`, `api/a.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T2 edit router too — `api/b.py`, `./api/router.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T3 independent ui — `ui/App.tsx` · Accept: ok · Verify: `echo ok`\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p, "--json")
        check("file overlap exit 0", rc == 0, f"rc={rc} err={err}")
        data = json.loads(out) if rc == 0 and out.strip() else {}
        waves = [[t["id"] for t in w] for w in data.get("waves", [])]
        check("file overlap serializes T1 and T2 while keeping T3 parallel", waves == [["T1", "T3"], ["T2"]], out)


def test_serial_only():
    with tempfile.TemporaryDirectory() as d:
        # Sequential via BLOCKED_BY and file overlap
        tasks = (
            "- [ ] T1 first — `src/shared.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T2 second — `src/shared.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T3 third — `src/other.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T2\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p)
        lines = [ln for ln in out.strip().splitlines() if ln]
        check("serial only exit 0", rc == 0, f"rc={rc} err={err}")
        check("serial only header", lines and lines[0] == "SERIAL_ONLY", out)
        check("serial only 3 waves", len(lines) == 4, out)


def test_track_parsing_and_inference():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [ ] T1 explicit track — `docs/readme.md` · Track: Frontend · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T2 qa inferred — `evals/test-foo.py`, `tests/bar.spec.ts` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T3 frontend inferred — `components/Card.tsx`, `ui/style.css` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T4 backend inferred — `services/auth.go`, `scripts/run.sh` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T5 mixed inferred — `ui/Page.tsx`, `api/page.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T6 unclear inferred — `README.md` · Accept: ok · Verify: `echo ok`\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p, "--json")
        check("track exit 0", rc == 0, f"rc={rc} err={err}")
        data = json.loads(out) if rc == 0 and out.strip() else {}
        tracks = {t["id"]: t["track"] for w in data.get("waves", []) for t in w}
        expected = {
            "T1": "frontend",
            "T2": "qa",
            "T3": "frontend",
            "T4": "backend",
            "T5": "shared",
            "T6": "shared",
        }
        check("tracks match expected", tracks == expected, f"got={tracks}")


def test_resume_and_all():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [x] T1 done foundation — `db/init.sql` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T2 api layer — `api/a.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T1\n"
            "- [ ] T3 ui layer — `ui/a.tsx` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T1\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p, "--json")
        check("resume exit 0", rc == 0, f"rc={rc} err={err}")
        data = json.loads(out) if rc == 0 and out.strip() else {}
        waves = [[t["id"] for t in w] for w in data.get("waves", [])]
        check("resume skips T1 and puts T2+T3 in wave 1", waves == [["T2", "T3"]], out)

        rc_all, out_all, err_all = run(p, "--all", "--json")
        check("--all exit 0", rc_all == 0, f"rc={rc_all} err={err_all}")
        data_all = json.loads(out_all) if rc_all == 0 and out_all.strip() else {}
        waves_all = [[t["id"] for t in w] for w in data_all.get("waves", [])]
        check("--all includes T1 in wave 1 then T2+T3", waves_all == [["T1"], ["T2", "T3"]], out_all)


def test_task_filter():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [x] T1 done dep — `db/a.sql` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T2 unticked dep — `api/a.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T1\n"
            "- [ ] T3 target task — `api/b.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T2\n"
            "- [ ] T4 unrelated — `ui/c.tsx` · Accept: ok · Verify: `echo ok`\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p, "--task=T3", "--json")
        check("--task exit 0", rc == 0, f"rc={rc} err={err}")
        data = json.loads(out) if rc == 0 and out.strip() else {}
        waves = [[t["id"] for t in w] for w in data.get("waves", [])]
        check("--task=T3 includes only T2 and T3", waves == [["T2"], ["T3"]], out)
        check("--task=T3 is SERIAL_ONLY", data.get("mode") == "SERIAL_ONLY", out)

        rc_bad, _, err_bad = run(p, "--task=T99")
        check("unknown --task exits 2", rc_bad == 2 and bool(err_bad.strip()), f"rc={rc_bad} err={err_bad}")


def test_json_structure():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [ ] T1 first — `api/a.py` · Track: backend · Accept: ok · Verify: `echo ok`\n"
            "- [ ] T2 second — `api/b.py` · Track: backend · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T1\n"
        )
        p = write(d, "plan.md", make_plan(tasks))
        rc, out, err = run(p, "--json")
        check("json exit 0", rc == 0, f"rc={rc} err={err}")
        data = json.loads(out) if rc == 0 and out.strip() else {}
        check("json has mode and waves", set(data.keys()) == {"mode", "waves"}, out)
        t2 = data.get("waves", [[], [{}]])[1][0] if len(data.get("waves", [])) == 2 else {}
        check(
            "json task fields match schema",
            t2 == {"id": "T2", "track": "backend", "files": ["api/b.py"], "blocked_by": ["T1"]},
            f"got={t2}",
        )


def test_errors_exit_2():
    with tempfile.TemporaryDirectory() as d:
        # Missing file
        rc, _, err = run(Path(d) / "missing.md")
        check("missing file exits 2", rc == 2 and bool(err.strip()), f"rc={rc} err={err}")

        # Non-.md file
        txt = write(d, "plan.txt", make_plan("- [ ] T1 x — `a.py` · Accept: ok · Verify: `echo ok`\n"))
        rc, _, err = run(txt)
        check("non-md file exits 2", rc == 2 and bool(err.strip()), f"rc={rc} err={err}")

        # No ## Tasks section
        no_tasks = write(d, "notasks.md", "# Plan: x\nStatus: DRAFT · Revision: 1 · Ticket: none\n\n## Context\nhi\n")
        rc, _, err = run(no_tasks)
        check("no ## Tasks exits 2", rc == 2 and bool(err.strip()), f"rc={rc} err={err}")

        # Dependency cycle
        cycle = (
            "- [ ] T1 a — `a.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T2\n"
            "- [ ] T2 b — `b.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T1\n"
        )
        cp = write(d, "cycle.md", make_plan(cycle))
        rc, _, err = run(cp)
        check("cycle exits 2", rc == 2 and "cycle" in err.lower(), f"rc={rc} err={err}")


def test_ticketed_short_blocked_by():
    with tempfile.TemporaryDirectory() as d:
        tasks = (
            "- [ ] ABC-1-T1 contract — `a.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] ABC-1-T2 impl — `b.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: T1\n"
        )
        p = write(d, "short-dep.md", make_plan(tasks, ticket="ABC-1"))
        rc, out, err = run(p, "--json")
        check("ticketed short BLOCKED_BY exits 0", rc == 0, err)
        data = json.loads(out)
        check(
            "ticketed short BLOCKED_BY serializes into 2 waves",
            data["mode"] == "SERIAL_ONLY" and len(data["waves"]) == 2
            and [t["id"] for t in data["waves"][0]] == ["ABC-1-T1"]
            and [t["id"] for t in data["waves"][1]] == ["ABC-1-T2"]
            and data["waves"][1][0]["blocked_by"] == ["ABC-1-T1"],
            f"got={data}",
        )

        indep = (
            "- [ ] ABC-1-T1 first — `a.py` · Accept: ok · Verify: `echo ok`\n"
            "- [ ] ABC-1-T2 second — `b.py` · Accept: ok · Verify: `echo ok`\n"
        )
        p2 = write(d, "indep.md", make_plan(indep, ticket="ABC-1"))
        rc, out, err = run(p2, "--json")
        data2 = json.loads(out)
        check("independent ticketed tasks stay PARALLEL", rc == 0 and data2["mode"] == "PARALLEL", f"got={data2}")

        foreign = (
            "- [ ] ABC-1-T1 first — `a.py` · Accept: ok · Verify: `echo ok` · BLOCKED_BY: OTHER-T1, PART1\n"
        )
        p3 = write(d, "foreign-dep.md", make_plan(foreign, ticket="ABC-1"))
        rc, out, err = run(p3, "--json")
        data3 = json.loads(out) if rc == 0 and out.strip() else {}
        check(
            "foreign/compound BLOCKED_BY tokens are ignored (no false self-cycle)",
            rc == 0 and data3.get("waves", [[{}]])[0][0].get("blocked_by") == [],
            f"rc={rc} out={out!r} err={err!r}",
        )


def waves_of(d, tasks, ticket="none"):
    rc, out, err = run(write(d, "w.md", make_plan(tasks, ticket=ticket)), "--json")
    data = json.loads(out) if rc == 0 and out.strip() else {}
    return rc, [[t["id"] for t in w] for w in data.get("waves", [])], err


def test_conservative_overlap():
    cases = {
        "dir vs file inside": ("`src/api/`", "`src/api/user.py`"),
        "full path vs basename": ("`skills/x/backend.sh`", "`backend.sh`"),
        "glob vs file inside": ("`src/api/*.py`", "`src/api/user.py`"),
    }
    with tempfile.TemporaryDirectory() as d:
        for name, (a, b) in cases.items():
            _, waves, err = waves_of(d, f"- [ ] T1 a — {a} · Accept: ok\n- [ ] T2 b — {b} · Accept: ok\n")
            check(f"{name} serialized", waves == [["T1"], ["T2"]], f"{waves} {err}")
        _, waves, err = waves_of(d, "- [ ] T1 a — `src/api` · Accept: ok\n- [ ] T2 b — `src/apix/a.py` · Accept: ok\n")
        check("sibling prefix is not overlap", waves == [["T1", "T2"]], f"{waves} {err}")
        _, waves, err = waves_of(d, "- [ ] T1 a — `a.py` · Accept: ok\n- [ ] T2 change schema · Accept: ok\n- [ ] T3 c — `c.py` · Accept: ok\n")
        check("task without files runs alone", waves == [["T1", "T3"], ["T2"]], f"{waves} {err}")
        _, waves, err = waves_of(d, "- [ ] T1 change schema · Accept: ok\n- [ ] T2 use it · Accept: ok\n")
        check("two tasks without files serialized", waves == [["T1"], ["T2"]], f"{waves} {err}")


def test_bad_dependencies_exit_2():
    with tempfile.TemporaryDirectory() as d:
        base = "- [ ] T1 a — a.py · Accept: ok\n- [ ] T2 b — b.py · Accept: ok\n"
        for name, dep in (("unknown id", "T9"), ("hyphen range", "T1-T2"), ("dot range", "T1..T2")):
            rc, _, err = waves_of(d, base + f"- [ ] T3 c — c.py · Accept: ok · BLOCKED_BY: {dep}\n")
            check(f"{name} exits 2", rc == 2 and "BLOCKED_BY" in err, f"rc={rc} err={err}")
        rc, _, err = waves_of(d, "- [ ] ABC-1-T1 a — a.py · Accept: ok · BLOCKED_BY: ABC-1-T9\n", ticket="ABC-1")
        check("unknown ticketed id exits 2", rc == 2, f"rc={rc} err={err}")


def test_earlier_part_dependency_allowed():
    with tempfile.TemporaryDirectory() as d:
        plan = make_plan("- [ ] T9 a — a.py · Accept: ok · BLOCKED_BY: T1\n").replace("Run reference: x", "Part: 2 of 2")
        rc, _, err = run(write(d, "p.md", plan))
        check("dependency on an earlier part is allowed", rc == 0, f"rc={rc} err={err}")
        rc, _, err = run(write(d, "q.md", plan.replace("BLOCKED_BY: T1", "BLOCKED_BY: T12")))
        check("later unknown id in a part still exits 2", rc == 2, f"rc={rc} err={err}")


def main():
    test_earlier_part_dependency_allowed()
    test_conservative_overlap()
    test_bad_dependencies_exit_2()
    test_parallel_independent_tasks()
    test_blocked_by_waves()
    test_file_overlap_guard()
    test_serial_only()
    test_track_parsing_and_inference()
    test_resume_and_all()
    test_task_filter()
    test_json_structure()
    test_errors_exit_2()
    test_ticketed_short_blocked_by()
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all plan-waves tests passed")


if __name__ == "__main__":
    main()
