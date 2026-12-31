"""Private queue and detached-worker acceptance with fake local CLIs only."""

import importlib.util
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import time

import pytest

from test_hybrid_runner import QUOTA, SUCCESS, fake_cli
from test_hybrid_runner import repo as repo


@pytest.fixture
def module(monkeypatch):
    tools = Path(__file__).resolve().parents[1] / "tools"
    monkeypatch.syspath_prepend(str(tools))
    spec = importlib.util.spec_from_file_location("hybrid_queue_test", tools / "hybrid_queue.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def queue(module, repo):
    return module.Queue(repo)


def test_private_storage_and_reduced_status(queue):
    secret_marker = "synthetic-private-task-text"
    result = queue.enqueue(secret_marker)
    path = queue.jobs / (result["job_id"] + ".json")
    assert queue.directory.stat().st_mode & 0o777 == 0o700
    assert queue.jobs.stat().st_mode & 0o777 == 0o700
    assert path.stat().st_mode & 0o777 == 0o600
    assert secret_marker in path.read_text()
    assert secret_marker not in json.dumps(queue.status())
    assert "repository" not in result and "task_sha256" not in result


def test_request_id_is_idempotent_and_rejects_conflict(queue, module):
    request_id = "a" * 32
    first = queue.enqueue("Synthetic task", job_id=request_id)
    assert queue.enqueue("Synthetic task", job_id=request_id) == first
    with pytest.raises(module.runner.RunnerError, match="request_id_conflict"):
        queue.enqueue("Different task", job_id=request_id)
    assert len(queue.status()["jobs"]) == 1


@pytest.mark.parametrize("job_id", ["../escape", "", "x" * 32, "A" * 32])
def test_invalid_ids_never_escape_queue(queue, module, job_id):
    with pytest.raises(module.runner.RunnerError, match="invalid_job_id"):
        queue.enqueue("Synthetic task", job_id=job_id)


def test_idle_worker_never_contacts_provider(queue, module, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("idle queue called a model")
    monkeypatch.setattr(module.runner, "supervise", forbidden)
    assert queue.work() == {"status": "idle"}


def test_one_job_per_wake_and_no_replay_of_completed_task(queue, tmp_path):
    first = queue.enqueue("First synthetic task")
    second = queue.enqueue("Second synthetic task")
    exe, seen = fake_cli(tmp_path, {"openai": SUCCESS})
    assert queue.work(str(exe))["job_id"] == first["job_id"]
    assert len(seen.read_text().splitlines()) == 1
    assert queue.status(second["job_id"])["jobs"][0]["status"] == "queued"
    assert queue.work(str(exe))["job_id"] == second["job_id"]
    assert queue.work(str(exe))["status"] == "idle"
    assert len(seen.read_text().splitlines()) == 2


@pytest.mark.parametrize("preferred", ["openai", "ollama"])
def test_queue_uses_actual_runner_fallback(queue, tmp_path, preferred):
    other = "ollama" if preferred == "openai" else "openai"
    queue.enqueue("Synthetic task", preferred=preferred)
    exe, seen = fake_cli(tmp_path, {preferred: QUOTA, other: SUCCESS})
    result = queue.work(str(exe))
    assert result["status"] == "completed"
    assert [a["provider"] for a in result["attempts"]] == [preferred, other]
    assert len(seen.read_text().splitlines()) == 2


def test_both_quotas_park_queue_without_further_attempts(queue, tmp_path):
    queue.enqueue("Synthetic task")
    second = queue.enqueue("Do not start yet")
    exe, seen = fake_cli(tmp_path, {"openai": QUOTA, "ollama": QUOTA})
    result = queue.work(str(exe))
    assert result["status"] == "blocked" and result["needs_review"]
    assert queue.work(str(exe))["status"] == "review_required"
    assert queue.status(second["job_id"])["jobs"][0]["status"] == "queued"
    assert len(seen.read_text().splitlines()) == 2


def test_queued_cancel_never_starts_provider(queue, module, monkeypatch):
    job = queue.enqueue("Synthetic task")
    assert queue.cancel(job["job_id"])["status"] == "cancelled"
    def forbidden(*args, **kwargs):
        pytest.fail("cancelled task called a model")
    monkeypatch.setattr(module.runner, "supervise", forbidden)
    assert queue.work()["status"] == "idle"


def test_running_cancel_stops_real_synthetic_process(queue, module, tmp_path):
    job = queue.enqueue("Synthetic cancellable task")
    exe, seen = fake_cli(tmp_path, {"openai": {"sleep": 30, "child": True}})
    process = subprocess.Popen(
        [sys.executable, module.__file__, "--repo", str(queue.root), "work",
         "--execute", "--codex", str(exe)], stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True,
    )
    try:
        deadline = time.monotonic() + 5
        while not seen.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert seen.exists()
        assert queue.cancel(job["job_id"])["cancel_requested"]
        output, error = process.communicate(timeout=5)
        assert process.returncode == 0, error
        result = json.loads(output)
        assert result["status"] == "cancelled" and result["needs_review"]
        assert len(seen.read_text().splitlines()) == 1
    finally:
        if process.poll() is None:
            process.terminate()
            process.communicate(timeout=5)


def test_crash_record_is_not_replayed(queue, module, monkeypatch):
    job = queue.enqueue("Uncertain task")
    with queue.transaction():
        stored = queue.read(job["job_id"])
        stored["status"] = "running"
        queue.save(stored)
    def forbidden(*args, **kwargs):
        pytest.fail("uncertain task replayed automatically")
    monkeypatch.setattr(module.runner, "supervise", forbidden)
    assert queue.work()["status"] == "review_required"
    assert queue.status(job["job_id"])["jobs"][0]["status"] == "interrupted"


def test_explicit_resume_can_complete_same_task(queue, tmp_path):
    # Resume semantics must not depend on a 100 ms Python startup budget.
    # Timeout cleanup is covered separately; explicit quota failures are stable.
    job = queue.enqueue("Synthetic task", timeout=5)
    exe, _ = fake_cli(tmp_path, {"openai": QUOTA, "ollama": QUOTA})
    assert queue.work(str(exe))["status"] == "blocked"
    assert queue.resume(job["job_id"])["status"] == "queued"
    exe, _ = fake_cli(tmp_path, {"openai": SUCCESS})
    assert queue.work(str(exe))["status"] == "completed"


def test_resolve_keeps_partial_edits_and_releases_only_reviewed_job(queue, module, tmp_path):
    job = queue.enqueue("Synthetic writable task", write=True)
    exe, _ = fake_cli(tmp_path, {"openai": {**QUOTA, "change": True}, "ollama": QUOTA})
    assert queue.work(str(exe))["needs_review"]
    assert queue.resolve(job["job_id"])["status"] == "resolved"
    assert "Synthetic interrupted edit" in (queue.root / "PROJECT_STATE.md").read_text()
    checkpoint = json.loads((queue.common / "hybrid-runner-state.json").read_text())
    assert checkpoint["status"] == "abandoned"
    queue.enqueue("Another synthetic read-only task")
    exe, _ = fake_cli(tmp_path, {"openai": SUCCESS})
    assert queue.work(str(exe))["status"] == "completed"


def test_resolution_cannot_abandon_another_worktrees_checkpoint(queue, module, tmp_path):
    job = queue.enqueue("Synthetic task")
    exe, _ = fake_cli(tmp_path, {"openai": QUOTA, "ollama": QUOTA})
    queue.work(str(exe))
    path = queue.common / "hybrid-runner-state.json"
    state = json.loads(path.read_text())
    state["repository"] = str(tmp_path / "another-worktree")
    path.write_text(json.dumps(state))
    before = path.read_bytes()
    with pytest.raises(module.runner.RunnerError, match="belongs_to_another_task"):
        queue.resolve(job["job_id"])
    assert path.read_bytes() == before
    assert queue.status(job["job_id"])["jobs"][0]["needs_review"]


def test_worker_sigterm_records_uncertain_work_without_replaying(queue, module, tmp_path):
    job = queue.enqueue("Synthetic interrupted task")
    exe, seen = fake_cli(tmp_path, {"openai": {"sleep": 30, "child": True}})
    process = subprocess.Popen(
        [sys.executable, module.__file__, "--repo", str(queue.root), "work",
         "--execute", "--codex", str(exe)], stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True,
    )
    try:
        deadline = time.monotonic() + 5
        while not seen.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert seen.exists()
        process.terminate()
        output, error = process.communicate(timeout=5)
        assert process.returncode == 130, error
        assert json.loads(output)["status"] == "interrupted"
        status = queue.status(job["job_id"])["jobs"][0]
        assert status["status"] == "interrupted" and status["needs_review"]
        assert queue.work(str(exe))["status"] == "review_required"
        assert len(seen.read_text().splitlines()) == 1
    finally:
        if process.poll() is None:
            process.terminate()
            process.communicate(timeout=5)


def test_source_change_blocks_execution_before_launch(queue, module, tmp_path):
    job = queue.enqueue("Synthetic task")
    module.runner.git(queue.root, "-c", "core.hooksPath=/dev/null", "-c",
                      "user.name=Synthetic", "-c", "user.email=test@example.invalid",
                      "commit", "--allow-empty", "-qm", "Synthetic new source")
    exe, seen = fake_cli(tmp_path, {"openai": SUCCESS})
    assert queue.work(str(exe))["status"] == "blocked"
    assert not seen.exists()
    with pytest.raises(module.runner.RunnerError, match="source_head_changed"):
        queue.resume(job["job_id"])


def test_second_worker_cannot_claim_task_but_status_still_works(queue, module):
    job = queue.enqueue("Synthetic task")
    with module.lock(queue.directory / "worker.lock"):
        assert queue.status(job["job_id"])["jobs"][0]["status"] == "queued"
        with pytest.raises(module.runner.RunnerError, match="worker_already_active"):
            queue.work()


@pytest.mark.parametrize("key,value", [
    ("status", []), ("preferred", {}), ("write", 1), ("task_sha256", "bad"),
    ("timeout", float("nan")), ("attempts", [{"provider": []}]),
])
def test_corrupt_record_fails_closed(queue, module, key, value):
    job = queue.enqueue("Synthetic task")
    path = queue.jobs / (job["job_id"] + ".json")
    stored = json.loads(path.read_text())
    stored[key] = value
    path.write_text(json.dumps(stored))
    with pytest.raises(module.runner.RunnerError, match="invalid_job_record"):
        queue.work()


def test_symlink_or_public_job_is_refused(queue, module, tmp_path):
    job = queue.enqueue("Synthetic task")
    path = queue.jobs / (job["job_id"] + ".json")
    path.chmod(0o644)
    with pytest.raises(module.runner.RunnerError, match="unsafe_job_file"):
        queue.status()
    path.chmod(0o600)
    outside = tmp_path / "private-other-file"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(module.runner.RunnerError, match="unsafe_job_file"):
        queue.status()


def test_queue_capacity_is_bounded(queue, module, monkeypatch):
    monkeypatch.setattr(module, "MAX_JOBS", 1)
    queue.enqueue("Synthetic task")
    with pytest.raises(module.runner.RunnerError, match="queue_capacity_exceeded"):
        queue.enqueue("Another task")


def test_install_plan_is_idle_safe_and_uses_absolute_arguments(queue, module, tmp_path):
    path, config = module.service_plan(queue, tmp_path, sys.executable, sys.executable)
    assert path.parent == tmp_path / "Library/LaunchAgents"
    assert config["StartInterval"] == 60
    assert "KeepAlive" not in config and "WatchPaths" not in config
    assert config["StandardErrorPath"] == "/dev/null"
    assert config["Umask"] == 0o077
    assert config["ProgramArguments"][0] == sys.executable
    assert "--execute" in config["ProgramArguments"]
    assert "--write" not in config["ProgramArguments"]
    assert plistlib.loads(plistlib.dumps(config)) == config


def test_service_install_is_explicit_snapshotted_and_preserves_existing_files(queue, module, tmp_path, monkeypatch):
    monkeypatch.setattr(module.sys, "platform", "darwin")
    calls = []
    loaded = False
    def launch(*args):
        nonlocal loaded
        calls.append(args)
        if args[0] == "bootstrap":
            loaded = True
            return 0
        return 0 if loaded else 1
    monkeypatch.setattr(module, "launchctl", launch)
    preview = module.install_service(queue, sys.executable, sys.executable, home=tmp_path)
    assert preview["status"] == "service_plan" and not calls
    assert not queue.directory.exists()
    result = module.install_service(queue, sys.executable, sys.executable, apply=True, home=tmp_path)
    assert result["status"] == "service_installed"
    runtime = module.runtime_directory(queue)
    assert (runtime / "hybrid_queue.py").read_bytes() == Path(module.__file__).read_bytes()
    assert (runtime / "run_hybrid_task.py").stat().st_mode & 0o777 == 0o600
    with pytest.raises(module.runner.RunnerError, match="already_loaded"):
        module.install_service(queue, sys.executable, sys.executable, apply=True, home=tmp_path)


def test_uninstall_stops_only_owned_service_and_keeps_private_jobs(queue, module, tmp_path, monkeypatch):
    monkeypatch.setattr(module.sys, "platform", "darwin")
    loaded = False
    def launch(*args):
        nonlocal loaded
        if args[0] == "bootstrap":
            loaded = True
            return 0
        if args[0] == "bootout":
            loaded = False
            return 0
        return 0 if loaded else 1
    monkeypatch.setattr(module, "launchctl", launch)
    job = queue.enqueue("Synthetic task")
    module.install_service(queue, sys.executable, sys.executable, apply=True, home=tmp_path)
    assert module.service_status(queue, home=tmp_path)["loaded"]
    assert module.uninstall_service(queue, home=tmp_path)["status"] == "uninstall_plan"
    assert loaded
    result = module.uninstall_service(queue, apply=True, home=tmp_path)
    assert result["status"] == "service_removed" and not loaded
    assert queue.status(job["job_id"])["jobs"][0]["status"] == "queued"
    assert module.runtime_directory(queue).is_dir()


def test_unknown_launch_agent_is_not_replaced_or_unloaded(queue, module, tmp_path, monkeypatch):
    monkeypatch.setattr(module.sys, "platform", "darwin")
    calls = []
    monkeypatch.setattr(module, "launchctl", lambda *args: calls.append(args) or 1)
    path, config = module.service_plan(queue, tmp_path, sys.executable, sys.executable)
    path.parent.mkdir(parents=True)
    path.write_text("Unrelated existing configuration")
    with pytest.raises(module.runner.RunnerError, match="existing_launch_agent_differs"):
        module.install_service(queue, sys.executable, sys.executable, apply=True, home=tmp_path)
    assert path.read_text() == "Unrelated existing configuration"
    assert not any(args[0] in ("bootstrap", "bootout") for args in calls)


def test_work_preview_never_calls_worker(module, repo, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("preview ran work")
    monkeypatch.setattr(module.Queue, "work", forbidden)
    assert module.main(["--repo", str(repo), "work"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "worker_dry_run"


def test_review_flag_required_for_resume_and_resolve(module, repo):
    with pytest.raises(SystemExit) as error:
        module.main(["--repo", str(repo), "resolve", "--job-id", "a" * 32])
    assert error.value.code == 2
