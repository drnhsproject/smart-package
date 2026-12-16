#!/usr/bin/env python3
"""Tests for skills/smart-guard/scripts/guard-check.py. Standard library only.

  python3 -I evals/test-guard-check.py

Exit 0: all pass. Exit 1: at least one failure.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "smart-guard" / "scripts" / "guard-check.py"
FAILS = []

RULES = """# Billing rules

## BC-003 — Invoices are immutable
Severity: CRITICAL
Applies: spec, plan
Forbidden: edit the invoice | overwrite the invoice
Prefer: issue a credit note

## AR-005 — Facade is the module entry point
Call the facade.
"""


def run(files, *args):
    """Write `files` (name -> text) into a temp project and run the script there."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for name, text in files.items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, cwd=d)
        return r.returncode, r.stdout + r.stderr


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name} {detail}")


def fails(out):
    return [ln for ln in out.splitlines() if ln.startswith("FAIL ")]


def rules_tests():
    f = {".agents/rules/billing.md": RULES}
    rc, out = run(f, "rules")
    check("valid rule set", rc == 0 and "BC-003" in out and "CRITICAL" in out and "AR-005" in out and "HIGH" in out, out)
    rc, out = run({**f, ".agents/rules/other.md": "## BC-003 — Another meaning\n"}, "rules")
    check("duplicate id across files", rc == 1 and "billing.md" in out and "other.md" in out and "BC-003" in out, out)
    rc, out = run({".agents/rules/a.md": "## BC-001 — x\nSeverity: URGENT\n"}, "rules")
    check("bad severity", rc == 1 and "URGENT" in out, out)
    rc, out = run({".agents/rules/a.md": "## BC-001 — x\nApplies: spec, code\n"}, "rules")
    check("bad applies", rc == 1 and "code" in out, out)
    rc, out = run({".agents/rules/a.md": "### BC-001 - wrong heading shape\n"}, "rules")
    check("no rules is blocked and prints the heading shape", rc == 3 and "## <ID> — <title>" in out
          and "RESULT: BLOCKED" in out, out)
    rc, out = run({".agents/rules/a.md": "```\n## BC-009 — example only\n```\n## BC-001 — x\n"}, "rules")
    check("fenced heading is not a rule", rc == 0 and "BC-009" not in out, out)
    rc, out = run({".agents/rules/a.md": "## BC-001 — x\n## BC-002 - hyphen instead of dash\n"}, "rules")
    check("wrong heading beside a good rule warns", rc == 0 and "WARN" in out and "a.md:2" in out, out)
    rc, out = run({".agents/rules/a.md": "## BC-001 — x\n\nSeverity: LOW\n\nSeverity: URGENT\n"}, "rules")
    check("options end after their block", rc == 0 and "BC-001 LOW" in out, out)
    rc, out = run({"myrules/a.md": "## BC-001 — x\n"}, "rules", "--rules", "myrules")
    check("--rules folder", rc == 0 and "BC-001" in out, out)
    rc, out = run(f, "nonsense")
    check("bad usage", rc == 2, out)


SPEC = """# Spec: Credit notes

## Behaviour
- REQ-1: A wrong invoice is corrected with a credit note (BC-003).
[NEEDS CLARIFICATION: who may issue a credit note?]
"""
PLAN = """# Plan: Credit notes
Ticket: SMARTPLAN-FEAT-GUARD-001
Follows the rule BC-003.
[NEEDS CLARIFICATION: who may issue a credit note?]
"""


def check_cmd(plan, spec=SPEC, *extra):
    files = {".agents/rules/billing.md": RULES, "plan.md": plan}
    args = ["check", "plan.md", *extra]
    if spec is not None:
        files["spec.md"] = spec
        args += ["--from", "spec.md"]
    return run(files, *args)


def id_tests():
    rc, out = check_cmd(PLAN)
    check("clean plan passes", rc == 0 and "RESULT: OK" in out and not fails(out), out)
    rc, out = check_cmd(PLAN + "See BC-999.\n")
    check("unknown id", rc == 1 and len(fails(out)) == 1 and "BC-999" in out, out)
    rc, out = check_cmd(PLAN.replace("Follows the rule BC-003.\n", ""))
    check("dropped id", rc == 1 and len(fails(out)) == 1 and "BC-003" in out, out)
    rc, out = check_cmd(PLAN.replace("Follows the rule BC-003.", "N/A: BC-003 — no invoice is touched"))
    check("n/a escape passes", rc == 0, out)
    rc, out = check_cmd(PLAN.replace("Follows the rule BC-003.", "N/A: BC-003 —"))
    check("n/a without a reason does not pass", rc == 1 and "BC-003" in out, out)
    rc, out = check_cmd(PLAN + "## BC-003 — Invoices are immutable\n")
    check("copied heading", rc == 1 and len(fails(out)) == 1 and "BC-003" in out, out)
    rc, out = check_cmd(PLAN + "Codes SMARTPLAN-FEAT-GUARD-001, APP-BC-999, BC-999-T1, UTF-008 and SHA-256.\n")
    check("ticket code ignored", rc == 0, out)
    rc, out = check_cmd(PLAN + "The rule (BC-999) applies.\n")
    check("id in brackets is read", rc == 1 and "BC-999" in out, out)


def second_half_tests():
    rc, out = check_cmd(PLAN.replace("[NEEDS CLARIFICATION: who may issue a credit note?]\n", ""))
    check("marker dropped", rc == 1 and len(fails(out)) == 1 and "who may issue" in out, out)
    closed = "Resolved: who may issue a credit note? — decided by Sari"
    rc, out = check_cmd(PLAN.replace("[NEEDS CLARIFICATION: who may issue a credit note?]", closed))
    check("marker resolved by user passes", rc == 0, out)
    rc, out = check_cmd(PLAN.replace("[NEEDS CLARIFICATION: who may issue a credit note?]",
                                     "Resolved: who may issue a credit note? — decided by"))
    check("resolution without a name fails", rc == 1, out)
    rc, out = check_cmd(PLAN + "Step: Edit the invoice in place.\n")
    check("candidate does not fail", rc == 0 and "CANDIDATE BC-003 line 5" in out and "RESULT: OK" in out, out)
    traced = PLAN + "## Tasks\n- [ ] T1 add route · Accept: AC-1\n- [ ] T2 follow BC-003\n## Notes\n- free line\n"
    rc, out = check_cmd(traced, SPEC, "--trace")
    check("traced tasks pass", rc == 0, out)
    rc, out = check_cmd(traced.replace("· Accept: AC-1", ""), SPEC, "--trace")
    check("untraced task", rc == 1 and len(fails(out)) == 1 and "line 6" in out, out)
    rc, out = check_cmd(traced.replace("· Accept: AC-1", ""))
    check("no --trace no task check", rc == 0, out)
    rc, out = run({"plan.md": PLAN}, "check", "plan.md")
    check("blocked without rules", rc == 3 and "RESULT: BLOCKED" in out, out)
    rc, out = run({".agents/rules/billing.md": RULES}, "check", "plan.md")
    check("blocked without an artifact", rc == 3 and "RESULT: BLOCKED" in out, out)
    rc, out = run({".agents/rules/billing.md": RULES, "plan.md": PLAN}, "check", "plan.md", "--from", "gone.md")
    check("blocked without the --from file", rc == 3 and "RESULT: BLOCKED" in out, out)


def main():
    rules_tests()
    id_tests()
    second_half_tests()
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all guard-check tests passed")


if __name__ == "__main__":
    main()
