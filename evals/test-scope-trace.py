#!/usr/bin/env python3
"""The copies of scope-trace.py must be byte-identical. Standard library only.

  python3 -I evals/test-scope-trace.py

Exit 0: all pass. Exit 1: at least one failure.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "skills"
SOURCE = "smart-implement"
NAME = "scope-trace.py"
FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name} {detail}")


def differing(source, copies):
    """The copies that are missing or not byte-identical to the source."""
    want = source.read_bytes()
    return [c for c in copies if not c.is_file() or c.read_bytes() != want]


def run_trace(script, *args):
    return subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True)


def test_snapshot_permissions_and_credentials(source):
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        repo = tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)

        (repo / "app.py").write_text("print('v1')\n")
        (repo / "sub").mkdir()
        (repo / "sub" / "config.py").write_text("X = 1\n")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

        # Dirty regular files + dirty credential files
        (repo / "app.py").write_text("print('v2')\n")
        os.chmod(repo / "app.py", 0o644)
        (repo / "sub" / "helper.py").write_text("Y = 2\n")
        os.chmod(repo / "sub" / "helper.py", 0o644)
        (repo / ".env").write_text("SECRET=abc\nTOKEN=123\n")
        os.chmod(repo / ".env", 0o644)
        (repo / "certs").mkdir()
        (repo / "certs" / "server.key").write_text("PRIVATE KEY\n")
        os.chmod(repo / "certs" / "server.key", 0o644)

        plan = tmp / "plan.md"
        plan.write_text("- [ ] T1 app.py\n")

        snap = tmp / "snap"
        p = run_trace(source, "snapshot", "--root", str(repo), "--out", str(snap))
        check("snapshot exits 0", p.returncode == 0, p.stderr)
        check("snapshot root mode 0700", stat.S_IMODE(snap.stat().st_mode) == 0o700, oct(stat.S_IMODE(snap.stat().st_mode)))
        check("snapshot files/ mode 0700", stat.S_IMODE((snap / "files").stat().st_mode) == 0o700, oct(stat.S_IMODE((snap / "files").stat().st_mode)))
        check("snapshot files/sub mode 0700", stat.S_IMODE((snap / "files" / "sub").stat().st_mode) == 0o700, oct(stat.S_IMODE((snap / "files" / "sub").stat().st_mode)))
        check("state.json mode 0600", stat.S_IMODE((snap / "state.json").stat().st_mode) == 0o600, oct(stat.S_IMODE((snap / "state.json").stat().st_mode)))
        check("copied app.py mode 0600", stat.S_IMODE((snap / "files" / "app.py").stat().st_mode) == 0o600, oct(stat.S_IMODE((snap / "files" / "app.py").stat().st_mode)))
        check("copied sub/helper.py mode 0600", stat.S_IMODE((snap / "files" / "sub" / "helper.py").stat().st_mode) == 0o600, oct(stat.S_IMODE((snap / "files" / "sub" / "helper.py").stat().st_mode)))
        check(".env absent from snapshot/files", not (snap / "files" / ".env").exists())
        check("certs/server.key absent from snapshot/files", not (snap / "files" / "certs" / "server.key").exists())

        state = json.loads((snap / "state.json").read_text())
        check(".env copied is False", state["prerun"].get(".env", {}).get("copied") is False)
        check(".env sha256 recorded", bool(state["prerun"].get(".env", {}).get("sha256")))
        check("server.key copied is False", state["prerun"].get("certs/server.key", {}).get("copied") is False)

        # Untouched credential files -> 0 unmapped
        p = run_trace(source, "trace", str(plan), "--root", str(repo), "--snapshot", str(snap))
        check("trace passes when untouched", p.returncode == 0 and "0 unmapped" in p.stdout, p.stdout + p.stderr)

        # Modified .env -> 1 unmapped hunk
        (repo / ".env").write_text("SECRET=xyz\nTOKEN=456\nEXTRA=789\n")
        p = run_trace(source, "trace", str(plan), "--root", str(repo), "--snapshot", str(snap))
        check("trace flags modified .env as 1 unmapped hunk", p.returncode == 1 and "1 unmapped" in p.stdout and "UNMAPPED .env:1" in p.stdout, p.stdout + p.stderr)

        # Restore .env, create new credential file (mixed case) -> 1 unmapped hunk
        (repo / ".env").write_text("SECRET=abc\nTOKEN=123\n")
        (repo / "API_Credentials.json").write_text('{"key": "secret"}\n')
        p = run_trace(source, "trace", str(plan), "--root", str(repo), "--snapshot", str(snap))
        check("trace flags new credential file as 1 unmapped hunk", p.returncode == 1 and "1 unmapped" in p.stdout and "UNMAPPED API_Credentials.json:1" in p.stdout, p.stdout + p.stderr)

        # Backwards compatibility: state.json without "copied" key defaults to True
        (repo / "API_Credentials.json").unlink()
        state["prerun"]["app.py"].pop("copied", None)
        (snap / "state.json").write_text(json.dumps(state, indent=2))
        p = run_trace(source, "trace", str(plan), "--root", str(repo), "--snapshot", str(snap))
        check("state.json without copied key is backwards-compatible", p.returncode == 0 and "0 unmapped" in p.stdout, p.stdout + p.stderr)


def test_prerun_deleted_credential(source):
    """Pre-run deleted tracked credential file must be treated as pre-run (0 unmapped),
    while recreating it during the run must be flagged as 1 unmapped hunk."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        repo = tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
        (repo / "app.py").write_text("print('v1')\n")
        (repo / ".env").write_text("SECRET=old\n")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

        # Delete tracked .env BEFORE snapshot
        (repo / ".env").unlink()
        snap = tmp / "snap"
        p = run_trace(source, "snapshot", "--root", str(repo), "--out", str(snap))
        check("deleted cred snapshot exits 0", p.returncode == 0, p.stderr)

        plan = tmp / "plan.md"
        plan.write_text("- [x] T1 app.py\n")
        (repo / "app.py").write_text("print('v2')\n")

        # Untouched pre-run deleted .env -> 0 unmapped
        p = run_trace(source, "trace", str(plan), "--root", str(repo), "--snapshot", str(snap))
        check("pre-run deleted .env trace exits 0", p.returncode == 0 and "0 unmapped" in p.stdout, p.stdout + p.stderr)

        # Recreating .env during run -> 1 unmapped hunk
        (repo / ".env").write_text("SECRET=new\n")
        p = run_trace(source, "trace", str(plan), "--root", str(repo), "--snapshot", str(snap))
        check("recreated .env after pre-run delete flags 1 unmapped", p.returncode == 1 and "UNMAPPED .env:1" in p.stdout, p.stdout + p.stderr)


def test_cleanup(source):
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        repo = tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
        (repo / "app.py").write_text("print('v1')\n")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

        # Real snapshot dir -> removed, exit 0
        snap = tmp / "snap"
        p = run_trace(source, "snapshot", "--root", str(repo), "--out", str(snap))
        check("cleanup setup snapshot exits 0", p.returncode == 0, p.stderr)
        p = run_trace(source, "cleanup", "--snapshot", str(snap))
        check("cleanup real snapshot exits 0", p.returncode == 0, p.stderr)
        check("cleanup real snapshot prints confirmation", f"snapshot removed · {snap}" in p.stdout, p.stdout)
        check("cleanup removes snapshot dir", not snap.exists())

        # Non-snapshot dir (empty or arbitrary file) -> exit 2, untouched
        other = tmp / "other"
        other.mkdir()
        marker = other / "keep.txt"
        marker.write_text("keep\n")
        p = run_trace(source, "cleanup", "--snapshot", str(other))
        check("cleanup non-snapshot exits 2", p.returncode == 2, p.stdout + p.stderr)
        check("cleanup non-snapshot leaves dir untouched", marker.is_file())

        # Invalid state.json (wrong types / missing keys) -> exit 2, untouched
        bad_snap = tmp / "bad_snap"
        bad_snap.mkdir()
        (bad_snap / "state.json").write_text(json.dumps({"head": 123, "prerun": []}))
        p = run_trace(source, "cleanup", "--snapshot", str(bad_snap))
        check("cleanup invalid state types exits 2", p.returncode == 2, p.stdout + p.stderr)
        check("cleanup invalid state types leaves dir untouched", (bad_snap / "state.json").is_file())

        # state.json is a symlink -> exit 2, untouched
        sym_state_dir = tmp / "sym_state_dir"
        sym_state_dir.mkdir()
        real_state = tmp / "real_state.json"
        real_state.write_text(json.dumps({"head": "abc", "prerun": {}}))
        (sym_state_dir / "state.json").symlink_to(real_state)
        p = run_trace(source, "cleanup", "--snapshot", str(sym_state_dir))
        check("cleanup symlink state.json exits 2", p.returncode == 2, p.stdout + p.stderr)
        check("cleanup symlink state.json leaves dir untouched", (sym_state_dir / "state.json").is_symlink())

        # Missing dir -> exit 2
        missing = tmp / "does_not_exist"
        p = run_trace(source, "cleanup", "--snapshot", str(missing))
        check("cleanup missing dir exits 2", p.returncode == 2, p.stdout + p.stderr)

        # Symlink to a real snapshot dir -> exit 2, symlink and target untouched
        target_snap = tmp / "target_snap"
        p = run_trace(source, "snapshot", "--root", str(repo), "--out", str(target_snap))
        check("cleanup symlink setup snapshot exits 0", p.returncode == 0, p.stderr)
        link_snap = tmp / "link_snap"
        link_snap.symlink_to(target_snap)
        p = run_trace(source, "cleanup", "--snapshot", str(link_snap))
        check("cleanup symlink dir exits 2", p.returncode == 2, p.stdout + p.stderr)
        check("cleanup symlink untouched", link_snap.is_symlink())
        check("cleanup symlink target untouched", (target_snap / "state.json").is_file())


def main():
    source = SKILLS / SOURCE / "scripts" / NAME
    copies = [p for p in sorted(SKILLS.glob(f"*/scripts/{NAME}")) if p != source]
    check("smart-fix carries a copy", SKILLS / "smart-fix" / "scripts" / NAME in copies, str(copies))
    bad = differing(source, copies)
    check("every copy is identical", not bad, ", ".join(str(p) for p in bad))
    with tempfile.TemporaryDirectory() as d:
        same, changed = Path(d) / "same.py", Path(d) / "changed.py"
        same.write_bytes(source.read_bytes())
        changed.write_bytes(source.read_bytes() + b"\n")
        check("an identical copy passes", differing(source, [same]) == [])
        check("a copy changed by one byte fails", differing(source, [same, changed]) == [changed])
        check("a missing copy fails", differing(source, [Path(d) / "no.py"]) == [Path(d) / "no.py"])
    test_snapshot_permissions_and_credentials(source)
    test_prerun_deleted_credential(source)
    test_cleanup(source)
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all scope-trace tests passed")


if __name__ == "__main__":
    main()
