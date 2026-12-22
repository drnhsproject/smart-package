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


def wait_for(get, ok, timeout=30):
    """Poll until ok(get()); return the last value. Fixed sleeps fail on a busy machine."""
    end = time.monotonic() + timeout
    while True:
        value = get()
        if ok(value) or time.monotonic() > end:
            return value
        time.sleep(0.2)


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
        check("shell status reports running worker", rc == 0 and out == "working 1", f"rc={rc} out={out!r}")

        # Wait briefly for background worker to flush its initial line.
        rc, out = wait_for(lambda: run_backend(["read", "w1"], home, extra_env=env),
                           lambda r: "-p hello worker --flag val" in r[1])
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


def test_invalid_worker_name_rejected():
    with tempfile.TemporaryDirectory() as home:
        home_p = Path(home)
        wt = home_p / "wt"
        wt.mkdir()
        state_dir = home_p / "state"
        env = {"DELEGATE_BACKEND": "shell", "DELEGATE_STATE_DIR": str(state_dir)}

        for bad in ("../escaped", "a/b", "..", ".", "bad name", "ok\n;evil"):
            rc, out = run_backend(["start", bad, str(wt), "echo"], home, extra_env=env)
            check(f"shell start rejects invalid name {bad!r}", rc != 0, f"rc={rc} out={out!r}")
        check("traversal target outside state dir not created", not (home_p / "escaped.wt").exists())

        rc, out = run_backend(["close", "../escaped"], home, extra_env=env)
        check("shell close rejects traversal name", rc != 0, f"rc={rc} out={out!r}")

        rc, out = run_backend(["start", "orch-t1", str(wt), "echo"], home, extra_env=env)
        check("legitimate worker name orch-t1 accepted", rc == 0 and out == "orch-t1", f"rc={rc} out={out!r}")
        run_backend(["close", "orch-t1"], home, extra_env=env)


def test_watch_timeout_on_growing_report():
    with tempfile.TemporaryDirectory() as td:
        rep = Path(td) / "report.md"
        rep.write_text("a")
        proc = subprocess.Popen(
            ["/bin/bash", str(WATCH_SH), "dummy", str(rep), "60", "2", "1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(5):
            if proc.poll() is not None:
                break
            time.sleep(0.6)
            with open(rep, "a") as f:
                f.write("x")
        if proc.poll() is None:
            proc.terminate()
            out, _ = proc.communicate(timeout=2)
            check("watch.sh times out on growing report", False, f"still running past max=2s, out={out!r}")
        else:
            out, err = proc.communicate(timeout=2)
            check("watch.sh exits TIMEOUT on growing report", proc.returncode == 0 and out.strip() == "TIMEOUT", f"rc={proc.returncode} out={out!r} err={err!r}")

        rep2 = Path(td) / "stable.md"
        rep2.write_text("READY\n")
        p2 = subprocess.run(
            ["/bin/bash", str(WATCH_SH), "dummy", str(rep2), "60", "5", "1"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        check("watch.sh exits REPORT on stable report", p2.returncode == 0 and p2.stdout.strip() == "REPORT", f"rc={p2.returncode} out={p2.stdout!r}")


def test_shell_followup_keeps_brief():
    with tempfile.TemporaryDirectory() as home:
        home_p = Path(home)
        wt = home_p / "wt"
        (wt / ".delegate").mkdir(parents=True)
        (wt / ".delegate" / "brief.md").write_text("rules\n")
        bin_dir = home_p / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "fake-agent"
        fake.write_text('#!/bin/sh\necho "args:$*"\n')
        fake.chmod(0o755)
        env = {"DELEGATE_BACKEND": "shell", "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"}
        run_backend(["start", "w1", str(wt), "fake-agent"], home, extra_env=env)
        for text in ("Read .delegate/fix.md and do it.", "continue"):
            run_backend(["prompt", "w1", text], home, extra_env=env)
            want = f"Read .delegate/brief.md first; its rules still apply. Then: {text}"
            log = wait_for((wt / ".delegate" / "worker.log").read_text, lambda s: want in s)
            check(f"headless follow-up {text!r} carries the brief", want in log, log)


def test_tmux_status_and_dialog():
    if not shutil.which("tmux"):
        return
    # Short /tmp path: a tmux socket path has a small length limit. Private server.
    with tempfile.TemporaryDirectory(dir="/tmp") as home:
        home_p = Path(home)
        bin_dir = home_p / "bin"
        bin_dir.mkdir()
        scripts = {
            "busy-agent": "#!/bin/sh\nwhile :; do date +%s; sleep 1; done\n",
            "quiet-agent": "#!/bin/sh\necho ready\nsleep 60\n",
            "dialog-agent": "#!/bin/sh\necho 'Do you trust the files in this folder?'\n"
                            "echo '> 1. Yes, proceed'\nread x\necho ANSWERED\nsleep 60\n",
        }
        for name, body in scripts.items():
            (bin_dir / name).write_text(body)
            (bin_dir / name).chmod(0o755)
        env = {
            "DELEGATE_BACKEND": "tmux",
            "TMUX_TMPDIR": home,
            "DELEGATE_TMUX_IDLE": "3",
            "DELEGATE_TMUX_SETTLE": "30",
            # zsh would write .zsh_history into HOME while it is being removed.
            "SHELL": "/bin/sh",
            "HISTFILE": "/dev/null",
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        }
        try:
            for name in ("busy", "quiet", "dialog"):
                rc, out = run_backend(["start", name, home, f"{name}-agent"], home, extra_env=env)
                check(f"tmux start {name}", rc == 0, out)
            time.sleep(5)
            for name, state, label in (("busy", "working", "tmux busy worker is working"),
                                       ("quiet", "idle", "tmux quiet worker is idle"),
                                       ("dialog", "blocked", "tmux dialog is blocked")):
                rc, out = wait_for(lambda: run_backend(["status", name], home, extra_env=env),
                                   lambda r: r[1].startswith(state + " "))
                check(label, out.startswith(state + " "), out)
            rc, out = run_backend(["prompt", "dialog", "hello"], home, extra_env=env)
            check("tmux prompt refuses a dialog", rc != 0 and "agent_blocked" in out, f"rc={rc} out={out!r}")
            time.sleep(0.5)
            rc, out = run_backend(["read", "dialog"], home, extra_env=env)
            check("tmux dialog was not answered", "ANSWERED" not in out and "hello" not in out, out)
            rc, out = run_backend(["prompt", "quiet", "hello"], home, extra_env=env)
            check("tmux prompt reaches a ready worker", rc == 0, out)
        finally:
            subprocess.run(["tmux", "kill-server"], env=make_env(home, env), capture_output=True)


def main():
    for test in (
        test_shell_followup_keeps_brief,
        test_tmux_status_and_dialog,
        test_scripts_exist,
        test_config_primary,
        test_config_fallback_to_mandor_agent,
        test_config_precedence,
        test_env_override,
        test_tmux_default_session,
        test_shell_lifecycle_without_mapfile,
        test_invalid_worker_name_rejected,
        test_watch_timeout_on_growing_report,
    ):
        try:
            test()
        except Exception as exc:  # one crash must not skip the tests after it
            check(f"{test.__name__} runs to the end", False, repr(exc))
    if FAILS:
        print("\n".join(FAILS))
        print(f"{len(FAILS)} failure(s)")
        sys.exit(1)
    print("OK all orchestration-backend tests passed")


if __name__ == "__main__":
    main()
