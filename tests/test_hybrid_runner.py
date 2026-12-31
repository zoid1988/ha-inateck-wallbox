"""Synthetic local executables only; no model, account, network or device use."""

import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest


@pytest.fixture
def runner():
    path = Path(__file__).resolve().parents[1] / "tools/run_hybrid_task.py"
    spec = importlib.util.spec_from_file_location("hybrid_runner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repository with spaces"
    root.mkdir()
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(root), "-c", "core.hooksPath=/dev/null", *args],
            env=env, capture_output=True, check=True, text=True,
        ).stdout.strip()
    git("-c", "init.templateDir=", "init", "-q")
    (root / "AGENTS.md").write_text("# Synthetic agent instructions\n")
    (root / "PROJECT_STATE.md").write_text("# Synthetic checkpoint\n")
    git("add", ".")
    git("-c", "user.name=Synthetic", "-c", "user.email=test@example.invalid",
        "commit", "-qm", "Synthetic baseline")
    return root


def fake_cli(tmp_path, plans):
    """Record only test invocations and emit supplied synthetic CLI envelopes."""
    executable = tmp_path / "fake-codex"
    seen = tmp_path / "seen.jsonl"
    executable.write_text(
        f"#!{sys.executable}\n"
        "import json,sys,pathlib,time,os,signal,subprocess\n"
        f"plans={plans!r}\n"
        f"seen=pathlib.Path({str(seen)!r})\n"
        "provider='ollama' if '--oss' in sys.argv else 'openai'\n"
        "prompt=sys.stdin.read()\n"
        "with seen.open('a') as f:\n"
        " f.write(json.dumps({'provider':provider,'args':sys.argv[1:],'prompt':prompt,'pid':os.getpid()})+'\\n')\n"
        "plan=plans[provider]\n"
        "if plan.get('child'):\n"
        " subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'],close_fds=False)\n"
        "if plan.get('change'):\n"
        " root=pathlib.Path(sys.argv[sys.argv.index('--cd')+1])\n"
        " (root/'PROJECT_STATE.md').write_text('# Synthetic interrupted edit\\n')\n"
        "if plan.get('sleep'):\n"
        " time.sleep(plan['sleep'])\n"
        "for event in plan.get('events',[]):\n"
        " print(json.dumps(event),flush=True)\n"
        "sys.exit(plan.get('exit',0))\n"
    )
    executable.chmod(0o700)
    return executable, seen


SUCCESS = {"events": [{"type": "turn.completed", "usage": {}}]}
QUOTA = {"events": [{"type": "turn.failed", "error": {
    "message": "You've hit your usage limit. Try again later."}}], "exit": 1}


def execute(runner, repo, executable, **kwargs):
    root, common = runner.repository(repo)
    return runner.supervise(
        root, common, "Inspect synthetic project", kwargs.pop("preferred", "openai"),
        runner.MODELS, kwargs.pop("write", False), kwargs.pop("resume", False),
        kwargs.pop("timeout", 5), executable=str(executable), **kwargs,
    )


@pytest.mark.parametrize("preferred", ["openai", "ollama"])
def test_real_process_fallback_is_bounded_and_fresh(runner, repo, tmp_path, preferred):
    other = "ollama" if preferred == "openai" else "openai"
    exe, seen = fake_cli(tmp_path, {preferred: QUOTA, other: SUCCESS})
    result = execute(runner, repo, exe, preferred=preferred)
    assert result["status"] == "completed"
    calls = [json.loads(line) for line in seen.read_text().splitlines()]
    assert [call["provider"] for call in calls] == [preferred, other]
    assert "prior process may have partially completed" not in calls[0]["prompt"]
    assert "prior process may have partially completed" in calls[1]["prompt"]
    for call in calls:
        args = call["args"]
        assert "--ephemeral" in args and "--no-subagents" in args
        assert "--ignore-user-config" in args
        assert args[args.index("--sandbox") + 1] == "read-only"
        assert not any("bypass" in arg for arg in args)
    state = repo / ".git/hybrid-runner-state.json"
    assert state.stat().st_mode & 0o777 == 0o600
    assert "Inspect synthetic project" not in state.read_text()
    assert runner.git(repo, "status", "--porcelain") == ""


def test_both_exhausted_does_not_loop(runner, repo, tmp_path):
    exe, seen = fake_cli(tmp_path, {"openai": QUOTA, "ollama": QUOTA})
    result = execute(runner, repo, exe)
    assert result["status"] == "quota_exhausted"
    assert len(seen.read_text().splitlines()) == 2


@pytest.mark.parametrize("event,code", [
    ({"type": "turn.failed", "error": {"message": "HTTP 429"}}, 1),
    ({"type": "turn.failed", "error": {"message": "Authentication failed"}}, 1),
    ({"type": "error", "message": "Network connection failed"}, 1),
    ({"type": "item.completed", "item": {"type": "agent_message",
       "text": "You've hit your usage limit."}}, 1),
    ({"type": "item.completed", "item": {"type": "command_execution",
       "aggregated_output": "quota_exceeded", "exit_code": 1}}, 1),
    ({"type": "turn.failed", "error": {"message": "usage limit exceeded"}}, 0),
    ({"type": "turn.failed", "error": {"code": {"nested": "quota_exceeded"}}}, 1),
])
def test_no_fallback_on_generic_or_embedded_errors(runner, repo, tmp_path, event, code):
    exe, seen = fake_cli(tmp_path, {"openai": {"events": [event], "exit": code}})
    result = execute(runner, repo, exe)
    assert result["status"] == "provider_error"
    assert len(seen.read_text().splitlines()) == 1


@pytest.mark.parametrize("events,expected", [
    ([{"type": "turn.failed", "error": {"code": "insufficient_quota"}}],
     "quota_exhausted"),
    ([{"type": "error", "message": "quota exceeded"},
      {"type": "turn.failed", "error": {"message": "Authentication failed"}}],
     "provider_error"),
    ([{"type": "turn.completed"}, {"type": "turn.failed", "error": {
      "message": "quota exceeded"}}], "invalid_stream"),
    ([{"type": "turn.completed"}, {"type": "turn.completed"}], "invalid_stream"),
])
def test_contradictory_terminal_events_fail_closed(runner, events, expected):
    stream = runner.Events()
    stream.feed("\n".join(json.dumps(event) for event in events).encode())
    assert stream.outcome(1) == expected


@pytest.mark.parametrize("data", [b"not json\n", b"[]\n", b"\xff\n"])
def test_malformed_stream_does_not_become_quota(runner, data):
    stream = runner.Events()
    stream.feed(data)
    assert stream.outcome(1) == "invalid_stream"


def test_large_or_chunked_event_stream_is_bounded(runner):
    stream = runner.Events()
    data = json.dumps({"type": "turn.completed"}).encode()
    for byte in data:
        stream.feed(bytes([byte]))
    assert stream.outcome(0) == "completed"
    stream = runner.Events()
    stream.feed(b"x" * (runner.MAX_LINE + 1))
    assert stream.invalid


def test_partial_edit_is_preserved_across_quota(runner, repo, tmp_path):
    exe, seen = fake_cli(tmp_path, {"openai": {**QUOTA, "change": True},
                                    "ollama": SUCCESS})
    result = execute(runner, repo, exe, write=True)
    assert result["status"] == "completed"
    assert (repo / "PROJECT_STATE.md").read_text() == "# Synthetic interrupted edit\n"
    assert "PROJECT_STATE.md" in runner.git(repo, "status", "--porcelain")
    assert runner.git(repo, "diff", "--cached") == ""
    calls = [json.loads(line) for line in seen.read_text().splitlines()]
    assert all("workspace-write" in call["args"] for call in calls)


def test_new_dirty_write_task_is_rejected_without_launch(runner, repo, tmp_path):
    (repo / "PROJECT_STATE.md").write_text("User work\n")
    exe, seen = fake_cli(tmp_path, {"openai": SUCCESS})
    with pytest.raises(runner.RunnerError, match="requires_clean_worktree"):
        execute(runner, repo, exe, write=True)
    assert not seen.exists()
    assert (repo / "PROJECT_STATE.md").read_text() == "User work\n"


def test_lock_prevents_a_second_writer(runner, repo, tmp_path):
    _, common = runner.repository(repo)
    exe, seen = fake_cli(tmp_path, {"openai": SUCCESS})
    with runner.task_lock(common):
        with pytest.raises(runner.RunnerError, match="another_runner_is_active"):
            execute(runner, repo, exe)
    assert not seen.exists()


def test_linked_worktree_uses_same_lock(runner, repo, tmp_path):
    worktree = tmp_path / "linked"
    runner.git(repo, "-c", "core.hooksPath=/dev/null", "worktree", "add", "--detach",
               str(worktree), "HEAD")
    assert runner.repository(worktree)[1] == runner.repository(repo)[1]


def test_interrupted_task_needs_matching_explicit_resume(runner, repo, tmp_path):
    exe, seen = fake_cli(tmp_path, {"openai": {"sleep": 5}})
    assert execute(runner, repo, exe, timeout=0.1)["status"] == "timed_out"
    with pytest.raises(runner.RunnerError, match="explicit_resume"):
        execute(runner, repo, exe)
    exe, _ = fake_cli(tmp_path, {"openai": SUCCESS})
    result = execute(runner, repo, exe, resume=True)
    assert result["status"] == "completed"
    with pytest.raises(runner.RunnerError, match="does_not_match"):
        execute(runner, repo, exe, resume=True)


def test_changed_task_cannot_resume(runner, repo, tmp_path):
    exe, seen = fake_cli(tmp_path, {"openai": QUOTA, "ollama": QUOTA})
    execute(runner, repo, exe)
    root, common = runner.repository(repo)
    with pytest.raises(runner.RunnerError, match="does_not_match"):
        runner.supervise(root, common, "Different task", "openai", runner.MODELS,
                         False, True, 5, executable=str(exe))
    assert len(seen.read_text().splitlines()) == 2


def test_unknown_checkpoint_is_not_overwritten(runner, repo, tmp_path):
    path = repo / ".git/hybrid-runner-state.json"
    path.write_text("unreadable synthetic checkpoint")
    exe, seen = fake_cli(tmp_path, {"openai": SUCCESS})
    with pytest.raises(runner.RunnerError, match="invalid_checkpoint"):
        execute(runner, repo, exe)
    assert path.read_text() == "unreadable synthetic checkpoint"
    assert not seen.exists()


def test_missing_executable_has_no_fallback(runner, repo, tmp_path):
    result = execute(runner, repo, tmp_path / "missing-codex")
    assert result["status"] == "launch_failed"
    assert len(result["attempts"]) == 1


def test_head_or_index_changes_block_fallback(runner, repo, monkeypatch):
    def changed(*args):
        (repo / "PROJECT_STATE.md").write_text("Synthetic staged edit\n")
        runner.git(repo, "add", "PROJECT_STATE.md")
        return "quota_exhausted"
    monkeypatch.setattr(runner, "run_process", changed)
    result = execute(runner, repo, "not-launched")
    assert result["status"] == "git_boundary_changed"
    assert len(result["attempts"]) == 1
    assert "Synthetic staged edit" in runner.git(repo, "diff", "--cached")


def test_interrupt_records_checkpoint_and_releases_lock(runner, repo, monkeypatch):
    def interrupted(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(runner, "run_process", interrupted)
    with pytest.raises(KeyboardInterrupt):
        execute(runner, repo, "not-launched")
    _, common = runner.repository(repo)
    state = json.loads((common / "hybrid-runner-state.json").read_text())
    assert state["status"] == "interrupted"
    with runner.task_lock(common):
        pass


def test_timeout_stops_descendants_before_unlock(runner, repo, tmp_path):
    exe, _ = fake_cli(tmp_path, {"openai": {"sleep": 30, "child": True}})
    result = execute(runner, repo, exe, timeout=0.3)
    assert result["status"] == "timed_out"
    _, common = runner.repository(repo)
    # The synthetic child inherits the lock descriptor. A surviving child would
    # keep this nonblocking acquisition from succeeding after the parent returns.
    with runner.task_lock(common):
        pass


def test_sigterm_records_interruption_and_never_switches(runner, repo, tmp_path):
    exe, seen = fake_cli(tmp_path, {"openai": {"sleep": 30, "child": True}})
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "codex").symlink_to(exe)
    task = tmp_path / "task.txt"
    task.write_text("Inspect synthetic project")
    process = subprocess.Popen(
        [sys.executable, runner.__file__, "--repo", str(repo),
         "--task-file", str(task), "--execute"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env={**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]},
    )
    try:
        deadline = time.monotonic() + 5
        while not seen.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert seen.exists(), "synthetic CLI did not start"
        process.send_signal(signal.SIGTERM)
        output, _ = process.communicate(timeout=5)
        assert process.returncode == 130
        assert json.loads(output)["status"] == "interrupted"
        assert len(seen.read_text().splitlines()) == 1
        _, common = runner.repository(repo)
        assert json.loads((common / "hybrid-runner-state.json").read_text())["status"] == "interrupted"
        with runner.task_lock(common):
            pass
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        if seen.exists():
            pid = json.loads(seen.read_text().splitlines()[0])["pid"]
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_raw_events_do_not_leak_into_checkpoint_or_stdout(runner, repo, tmp_path, capsys):
    marker = "synthetic-private-log-must-not-be-exported"
    exe, _ = fake_cli(tmp_path, {"openai": {"events": [
        {"type": "item.completed", "item": {"type": "reasoning", "text": marker}},
        {"type": "error", "message": marker}], "exit": 1}})
    execute(runner, repo, exe)
    assert marker not in (repo / ".git/hybrid-runner-state.json").read_text()
    assert marker not in capsys.readouterr().out


def test_environment_does_not_inherit_parent_thread_or_api_override(runner, monkeypatch):
    for key in ("CODEX_THREAD_ID", "CODEX_TURN_ID", "CODEX_SESSION_ID",
                "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        monkeypatch.setenv(key, "synthetic-override")
    env = runner.child_environment()
    assert env.get("HOME") == os.environ.get("HOME")
    assert "OPENAI_API_KEY" not in env and "CODEX_THREAD_ID" not in env
    assert os.environ["OPENAI_API_KEY"] == "synthetic-override"


def test_dry_run_never_launches_or_creates_checkpoint(runner, repo, tmp_path, monkeypatch, capsys):
    task = tmp_path / "task.txt"
    task.write_text("Inspect synthetic project")
    def forbidden(*args, **kwargs):
        pytest.fail("dry-run launched a provider")
    monkeypatch.setattr(runner, "supervise", forbidden)
    assert runner.main(["--repo", str(repo), "--task-file", str(task)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "dry_run"
    assert not (repo / ".git/hybrid-runner-state.json").exists()
    assert not (repo / ".git/hybrid-runner.lock").exists()


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "0", "3601"])
def test_invalid_timeout_is_rejected(runner, repo, tmp_path, value, capsys):
    assert runner.main(["--repo", str(repo), "--task-file", str(tmp_path / "missing"),
                        "--timeout", value]) == 1
    assert "invalid_timeout" in capsys.readouterr().out
