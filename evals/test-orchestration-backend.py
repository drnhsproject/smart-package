#!/usr/bin/env python3
"""Tests for skills/smart-orchestration/scripts/backend.sh and watch.sh.

  python3 -I evals/test-orchestration-backend.py

Standard library only. Exit 0: all pass. Exit 1: at least one failure.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "skills" / "smart-orchestration" / "scripts"
BACKEND_SH = SCRIPTS_DIR / "backend.sh"
WATCH_SH = SCRIPTS_DIR / "watch.sh"
FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"FAIL {name}: {detail}")


def make_env(home, extra=None):
    env = {
        "HOME": str(home),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    }
    if extra:
        env.update(extra)
    return env


def run_backend(args, home, extra_env=None, bash_bin="/bin/bash"):
    if not BACKEND_SH.exists():
        return 127, f"missing {BACKEND_SH}"
    p = subprocess.run(
        [bash_bin, str(BACKEND_SH), *args],
        capture_output=True,
        text=True,
        env=make_env(home, extra_env),
    )
    return p.returncode, (p.stdout + p.stderr).strip()


def write_config(home, rel_path, data):
    p = Path(home) / rel_path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))
    return p


def test_scripts_exist():
    check("backend.sh exists", BACKEND_SH.is_file(), str(BACKEND_SH))
    check("watch.sh exists", WATCH_SH.is_file(), str(WATCH_SH))
    if BACKEND_SH.is_file():
        text = BACKEND_SH.read_text()
        check("backend.sh does not use bash-4 mapfile", "mapfile" not in text, "found mapfile")


def test_config_primary():
    with tempfile.TemporaryDirectory() as home:
        write_config(home, ".config/smart-orchestration/config.json", {"backend": "shell"})
        rc, out = run_backend(["detect"], home)
        check("primary smart-orchestration config is used", rc == 0 and out == "shell", f"rc={rc} out={out!r}")


def test_config_fallback_to_mandor_agent():
    with tempfile.TemporaryDirectory() as home:
        write_config(home, ".config/mandor-agent/config.json", {"backend": "shell"})
        rc, out = run_backend(["detect"], home)
        check("falls back to mandor-agent config when smart-orchestration absent", rc == 0 and out == "shell", f"rc={rc} out={out!r}")


def test_config_precedence():
    with tempfile.TemporaryDirectory() as home:
        write_config(home, ".config/smart-orchestration/config.json", {"backend": "shell"})
        # Use an invalid backend in fallback; if fallback were read, detect would fail.
        write_config(home, ".config/mandor-agent/config.json", {"backend": "invalid-fallback"})
        rc, out = run_backend(["detect"], home)
        check("smart-orchestration config takes precedence over mandor-agent", rc == 0 and out == "shell", f"rc={rc} out={out!r}")


def test_env_override():
    with tempfile.TemporaryDirectory() as home:
        write_config(home, ".config/smart-orchestration/config.json", {"backend": "invalid-from-config"})
        rc, out = run_backend(["detect"], home, extra_env={"DELEGATE_BACKEND": "shell"})
        check("DELEGATE_BACKEND overrides config", rc == 0 and out == "shell", f"rc={rc} out={out!r}")


def test_tmux_default_session():
    if not shutil.which("tmux"):
        return
    with tempfile.TemporaryDirectory() as home:
        rc, out = run_backend(["self-id"], home, extra_env={"DELEGATE_BACKEND": "tmux"})
        check("tmux default session is smart-orchestration", rc == 0 and out == "smart-orchestration:0", f"rc={rc} out={out!r}")


def test_shell_lifecycle_without_mapfile():
    with tempfile.TemporaryDirectory() as home:
        home_p = Path(home)
        wt = home_p / "wt-t1"
        wt.mkdir()
        bin_dir = home_p / "bin"
        bin_dir.mkdir()
        fake_worker = bin_dir / "fake-agent"
        fake_worker.write_text(
            "#!/bin/sh\n"
            "echo \"args:$*\"\n"
            "sleep 5\n"
        )
        fake_worker.chmod(fake_worker.stat().st_mode | stat.S_IXUSR)

        env = {
            "DELEGATE_BACKEND": "shell",
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        }

        rc, out = run_backend(["start", "w1", str(wt), "fake-agent", "--", "--flag", "val"], home, extra_env=env)
        check("shell start succeeds", rc == 0 and out == "w1", f"rc={rc} out={out!r}")

        state_wt = home_p / ".local" / "state" / "smart-orchestration" / "w1.wt"
        check("default state dir is smart-orchestration", state_wt.is_file() and state_wt.read_text().strip() == str(wt), str(state_wt))

        rc, out = run_backend(["prompt", "w1", "hello worker"], home, extra_env=env)
        check("shell prompt succeeds under /bin/bash without mapfile", rc == 0, f"rc={rc} out={out!r}")

        rc, out = run_backend(["status", "w1"], home, extra_env=env)
        check("shell status reports running worker", rc == 0 and out == "idle 1", f"rc={rc} out={out!r}")

        # Wait briefly for background worker to flush its initial line.
        out = ""
        for _ in range(20):
            rc, out = run_backend(["read", "w1"], home, extra_env=env)
            if "-p hello worker --flag val" in out:
                break
            time.sleep(0.1)
        check("shell read captures worker log with args", rc == 0 and "-p hello worker --flag val" in out, f"rc={rc} out={out!r}")

        rc, out = run_backend(["close", "w1"], home, extra_env=env)
        check("shell close succeeds", rc == 0, f"rc={rc} out={out!r}")
        check("shell close removes state file", not state_wt.exists(), str(state_wt))

        # Also verify shell prompt works with zero extra args (guards set -u empty array expansion on bash 3.2).
        wt2 = home_p / "wt-t2"
        wt2.mkdir()
        rc, out = run_backend(["start", "w2", str(wt2), "fake-agent"], home, extra_env=env)
        check("shell start with no extra args succeeds", rc == 0 and out == "w2", f"rc={rc} out={out!r}")
        rc, out = run_backend(["prompt", "w2", "no extra args"], home, extra_env=env)
        check("shell prompt with no extra args succeeds under /bin/bash", rc == 0, f"rc={rc} out={out!r}")
        run_backend(["close", "w2"], home, extra_env=env)


def main():
    test_scripts_exist()
    test_config_primary()
    test_config_fallback_to_mandor_agent()
    test_config_precedence()
    test_env_override()
    test_tmux_default_session()
    test_shell_lifecycle_without_mapfile()
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all orchestration-backend tests passed")


if __name__ == "__main__":
    main()
