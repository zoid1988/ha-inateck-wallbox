"""Private queue for explicitly supplied Codex development tasks.

No listener, chat scraping, automatic task creation or model call on idle.
The optional per-user launchd agent invokes one bounded worker at a time.
"""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import uuid

import run_hybrid_task as runner


STATUSES = {"queued", "running", "completed", "blocked", "cancelled",
            "interrupted", "resolved"}
OUTCOMES = {"running", "completed", "quota_exhausted", "provider_error",
            "invalid_stream", "timed_out", "launch_failed", "git_boundary_changed",
            "interrupted", "cancelled"}
MAX_JOBS = 128
ID_PATTERN = re.compile(r"[a-f0-9]{32}")


def fail(code):
    raise runner.RunnerError(code)


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if path.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        fail("unsafe_queue_directory")


@contextmanager
def lock(path, wait=False):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            fail("worker_already_active")
        yield
    finally:
        os.close(fd)


def validate_id(job_id):
    if not isinstance(job_id, str) or not ID_PATTERN.fullmatch(job_id):
        fail("invalid_job_id")


class Queue:
    def __init__(self, repository):
        self.root, self.common = runner.repository(repository)
        self.directory = self.common / "hybrid-queue"
        self.jobs = self.directory / "jobs"

    def prepare(self):
        private_directory(self.directory)
        private_directory(self.jobs)

    @contextmanager
    def transaction(self):
        self.prepare()
        with lock(self.directory / "metadata.lock", wait=True):
            yield

    def read(self, job_id):
        validate_id(job_id)
        path = self.jobs / (job_id + ".json")
        if (path.is_symlink() or path.stat().st_size > 1024 * 1024
                or path.stat().st_mode & 0o077 or path.stat().st_uid != os.getuid()):
            fail("unsafe_job_file")
        try:
            job = json.loads(path.read_text())
        except (ValueError, UnicodeError):
            fail("invalid_job_record")
        if not isinstance(job, dict):
            fail("invalid_job_record")
        task = job.get("task")
        if (job.get("version") != 1 or job.get("job_id") != job_id
                or job.get("repository") != str(self.root)
                or not isinstance(job.get("status"), str)
                or job["status"] not in STATUSES
                or not isinstance(job.get("preferred"), str)
                or job["preferred"] not in runner.MODELS
                or type(job.get("write")) is not bool
                or type(job.get("needs_review")) is not bool
                or type(job.get("cancel_requested")) is not bool
                or type(job.get("resume")) is not bool
                or type(job.get("runner_started")) is not bool
                or not isinstance(task, str) or not task.strip()
                or len(task.encode()) > runner.MAX_TASK
                or job.get("task_sha256") != hashlib.sha256(task.encode()).hexdigest()
                or not isinstance(job.get("updated_at"), str)
                or not 1 <= len(job["updated_at"]) <= 64
                or not isinstance(job.get("source_head"), str)
                or not re.fullmatch(r"[a-f0-9]{40,64}", job["source_head"])
                or type(job.get("timeout")) not in (int, float)
                or not math.isfinite(job["timeout"]) or not 0 < job["timeout"] <= 900):
            fail("invalid_job_record")
        attempts = job.get("attempts")
        if (not isinstance(attempts, list) or len(attempts) > 2
                or any(not isinstance(a, dict)
                       or not isinstance(a.get("provider"), str)
                       or a["provider"] not in runner.MODELS
                       or not isinstance(a.get("outcome"), str)
                       or a["outcome"] not in OUTCOMES for a in attempts)):
            fail("invalid_job_record")
        return job

    def all(self):
        paths = sorted(self.jobs.glob("*.json"))
        if len(paths) > MAX_JOBS:
            fail("queue_capacity_exceeded")
        return [self.read(path.stem) for path in paths]

    def save(self, job):
        runner.save_state(self.jobs / (job["job_id"] + ".json"), job)

    def owns_checkpoint(self, job, state):
        return (state.get("version") == 1
                and state.get("repository") == str(self.root)
                and state.get("task_sha256") == job["task_sha256"]
                and state.get("source_head") == job["source_head"]
                and state.get("write") == job["write"]
                and state.get("models") == runner.MODELS)

    @staticmethod
    def reduced(job):
        return {key: job[key] for key in (
            "job_id", "status", "preferred", "write", "needs_review",
            "cancel_requested", "attempts",
        )}

    def enqueue(self, task, preferred="openai", write=False, timeout=900, job_id=None):
        job_id = uuid.uuid4().hex if job_id is None else job_id
        validate_id(job_id)
        if (not isinstance(task, str) or not task.strip()
                or len(task.encode()) > runner.MAX_TASK
                or preferred not in runner.MODELS or type(write) is not bool
                or type(timeout) not in (int, float) or not math.isfinite(timeout)
                or not 0 < timeout <= 900):
            fail("invalid_task")
        identity = {"task_sha256": hashlib.sha256(task.encode()).hexdigest(),
                    "preferred": preferred, "write": write, "timeout": timeout}
        with self.transaction():
            path = self.jobs / (job_id + ".json")
            if path.exists() or path.is_symlink():
                existing = self.read(job_id)
                if any(existing.get(k) != v for k, v in identity.items()):
                    fail("request_id_conflict")
                return self.reduced(existing)
            if len(self.all()) >= MAX_JOBS:
                fail("queue_capacity_exceeded")
            job = {"version": 1, "job_id": job_id, "repository": str(self.root),
                   "source_head": runner.git(self.root, "rev-parse", "HEAD"),
                   "task": task, **identity, "status": "queued", "attempts": [],
                   "needs_review": False, "cancel_requested": False,
                   "resume": False, "runner_started": False}
            self.save(job)
            return self.reduced(job)

    def status(self, job_id=None):
        with self.transaction():
            jobs = [self.read(job_id)] if job_id else self.all()
            return {"status": "queue", "jobs": [self.reduced(j) for j in jobs]}

    def cancel(self, job_id):
        with self.transaction():
            job = self.read(job_id)
            if job["status"] == "queued":
                job["status"] = "cancelled"
            elif job["status"] == "running":
                job["cancel_requested"] = True
            self.save(job)
            return self.reduced(job)

    def resume(self, job_id):
        self.prepare()
        with lock(self.directory / "worker.lock"):
            with self.transaction():
                job = self.read(job_id)
                if not job["needs_review"]:
                    fail("job_does_not_need_resume")
                if runner.git(self.root, "rev-parse", "HEAD") != job["source_head"]:
                    fail("source_head_changed")
                checkpoint = self.common / "hybrid-runner-state.json"
                state = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
                if not isinstance(state, dict):
                    fail("invalid_checkpoint")
                can_resume = (self.owns_checkpoint(job, state)
                              and state.get("status") not in ("completed", "abandoned"))
                job.update(status="queued", needs_review=False, cancel_requested=False,
                           resume=can_resume, attempts=[])
                self.save(job)
                return self.reduced(job)

    def resolve(self, job_id):
        # Explicit owner review releases a failed job without discarding edits
        # or presenting its actual outcome as successful.
        self.prepare()
        with lock(self.directory / "worker.lock"), runner.task_lock(self.common):
            with self.transaction():
                job = self.read(job_id)
                if not job["needs_review"] or job["status"] == "running":
                    fail("job_does_not_need_resolution")
                checkpoint = self.common / "hybrid-runner-state.json"
                if checkpoint.exists():
                    state = json.loads(checkpoint.read_text())
                    if not isinstance(state, dict) or state.get("version") != 1:
                        fail("invalid_checkpoint")
                    if state.get("status") not in ("completed", "abandoned"):
                        if not self.owns_checkpoint(job, state):
                            fail("checkpoint_belongs_to_another_task")
                        state["status"] = "abandoned"
                        runner.save_state(checkpoint, state)
                job.update(status="resolved", needs_review=False)
                self.save(job)
                return self.reduced(job)

    def work(self, executable="codex"):
        self.prepare()
        with lock(self.directory / "worker.lock"):
            with self.transaction():
                jobs = self.all()
                # The worker lock is now ours. A previously running record is
                # uncertain after a crash, never an instruction to replay it.
                for job in jobs:
                    if job["status"] == "running":
                        job.update(status="interrupted", needs_review=True)
                        self.save(job)
                if any(job["needs_review"] for job in jobs):
                    return {"status": "review_required"}
                queued = [job for job in jobs if job["status"] == "queued"]
                if not queued:
                    return {"status": "idle"}
                job = min(queued, key=lambda item: (item["updated_at"], item["job_id"]))
                if runner.git(self.root, "rev-parse", "HEAD") != job["source_head"]:
                    job.update(status="blocked", needs_review=True)
                    self.save(job)
                    return self.reduced(job)
                job.update(status="running")
                self.save(job)
            def cancelled():
                with self.transaction():
                    return self.read(job["job_id"])["cancel_requested"]
            try:
                # Save this before calling: even interruption immediately after
                # handoff is an uncertain execution and needs explicit review.
                with self.transaction():
                    job = self.read(job["job_id"])
                    job["runner_started"] = True
                    self.save(job)
                result = runner.supervise(
                    self.root, self.common, job["task"], job["preferred"],
                    runner.MODELS, job["write"], job["resume"], job["timeout"],
                    executable=executable, should_cancel=cancelled,
                )
                outcome = result["status"]
                attempts = result["attempts"]
            except runner.RunnerError:
                outcome, attempts = "blocked", []
            except BaseException:
                with self.transaction():
                    job = self.read(job["job_id"])
                    job.update(status="interrupted", needs_review=True)
                    self.save(job)
                raise
            with self.transaction():
                job = self.read(job["job_id"])
                status = outcome if outcome in ("completed", "cancelled") else "blocked"
                job.update(status=status, attempts=attempts,
                           needs_review=outcome != "completed")
                self.save(job)
                return self.reduced(job)


def launchctl(*args):
    return subprocess.run(["/bin/launchctl", *args], capture_output=True,
                          timeout=15, check=False).returncode


def service_plan(queue, home, python, codex):
    suffix = hashlib.sha256(str(queue.root).encode()).hexdigest()[:12]
    label = "local.inateck.hybrid-worker." + suffix
    runtime = runtime_directory(queue)
    config = {
        "Label": label,
        "ProgramArguments": [str(python), str(runtime / "hybrid_queue.py"),
                             "--repo", str(queue.root), "work", "--execute",
                             "--codex", str(codex)],
        "WorkingDirectory": str(queue.root),
        # Intervals missed during sleep are not a guarantee of catch-up. The
        # next awake interval scans durable queued work; it never creates work.
        "StartInterval": 60,
        "ProcessType": "Background", "ExitTimeOut": 10,
        "Umask": 0o077,
        "StandardOutPath": "/dev/null", "StandardErrorPath": "/dev/null",
        "EnvironmentVariables": {"PATH": os.pathsep.join([
            str(Path(codex).parent), "/usr/local/bin", "/opt/homebrew/bin",
            "/usr/bin", "/bin", "/usr/sbin", "/sbin",
        ])},
    }
    path = Path(home) / "Library/LaunchAgents" / (label + ".plist")
    return path, config


def runtime_directory(queue):
    source = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for name in ("hybrid_queue.py", "run_hybrid_task.py"):
        digest.update(name.encode())
        digest.update((source / name).read_bytes())
    return queue.directory / ("runtime-" + digest.hexdigest()[:16])


def service_status(queue, home=None):
    path, config = service_plan(queue, home or Path.home(), sys.executable, "codex")
    loaded = sys.platform == "darwin" and launchctl(
        "print", f"gui/{os.getuid()}/{config['Label']}"
    ) == 0
    return {"status": "service", "label": config["Label"],
            "plist_present": path.is_file(), "loaded": loaded}


def uninstall_service(queue, apply=False, home=None):
    if sys.platform != "darwin":
        fail("launchd_requires_macos")
    path, config = service_plan(queue, home or Path.home(), sys.executable, "codex")
    if not apply:
        return {"status": "uninstall_plan", "label": config["Label"],
                "private_jobs_preserved": True}
    # Validate that this is our bounded worker before stopping/removing it.
    if path.is_symlink() or not path.is_file():
        fail("owned_launch_agent_missing")
    existing = plistlib.loads(path.read_bytes())
    args = existing.get("ProgramArguments", [])
    if (existing.get("Label") != config["Label"] or len(args) != 8
            or args[2:6] != ["--repo", str(queue.root), "work", "--execute"]
            or not Path(args[1]).is_relative_to(queue.directory)
            or Path(args[1]).name != "hybrid_queue.py"):
        fail("existing_launch_agent_differs")
    target = f"gui/{os.getuid()}/{config['Label']}"
    if launchctl("print", target) == 0 and launchctl("bootout", target) != 0:
        fail("service_stop_failed")
    if launchctl("print", target) == 0:
        fail("service_still_loaded")
    path.unlink()
    return {"status": "service_removed", "private_jobs_preserved": True}


def install_service(queue, python, codex, apply=False, home=None):
    if sys.platform != "darwin":
        fail("launchd_requires_macos")
    python, codex = Path(python).resolve(), Path(codex).resolve()
    if not all(p.is_file() and os.access(p, os.X_OK) for p in (python, codex)):
        fail("missing_service_executable")
    path, config = service_plan(queue, home or Path.home(), python, codex)
    if not apply:
        return {"status": "service_plan", "label": config["Label"],
                "interval_seconds": 60, "max_jobs_per_wake": 1,
                "automatic_task_creation": False}
    queue.prepare()
    with lock(queue.directory / "worker.lock"):
        target = f"gui/{os.getuid()}/{config['Label']}"
        if launchctl("print", target) == 0:
            fail("service_already_loaded")
        runtime = runtime_directory(queue)
        private_directory(runtime)
        for name in ("hybrid_queue.py", "run_hybrid_task.py"):
            source = Path(__file__).resolve().parent / name
            destination = runtime / name
            content = source.read_bytes()
            if destination.exists():
                if destination.is_symlink() or destination.read_bytes() != content:
                    fail("installed_runtime_differs")
            else:
                fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
        content = plistlib.dumps(config)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() or path.is_symlink():
            if path.is_symlink() or path.read_bytes() != content:
                fail("existing_launch_agent_differs")
        else:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
        if launchctl("bootstrap", f"gui/{os.getuid()}", str(path)) != 0:
            fail("service_bootstrap_failed")
        if launchctl("print", target) != 0:
            fail("service_not_loaded")
    return {"status": "service_installed", "label": config["Label"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="action", required=True)
    enqueue = commands.add_parser("enqueue")
    enqueue.add_argument("--task-file", type=Path, required=True)
    enqueue.add_argument("--prefer", choices=runner.MODELS, default="openai")
    enqueue.add_argument("--write", action="store_true")
    enqueue.add_argument("--timeout", type=float, default=900)
    enqueue.add_argument("--request-id")
    commands.add_parser("status").add_argument("--job-id")
    for action in ("cancel", "resume", "resolve"):
        command = commands.add_parser(action)
        command.add_argument("--job-id", required=True)
        if action in ("resume", "resolve"):
            command.add_argument("--reviewed", action="store_true", required=True)
    work = commands.add_parser("work")
    work.add_argument("--execute", action="store_true")
    work.add_argument("--codex", default="codex")
    service = commands.add_parser("install-service")
    service.add_argument("--apply", action="store_true")
    service.add_argument("--python", default=sys.executable)
    service.add_argument("--codex", default=shutil.which("codex") or "codex")
    commands.add_parser("service-status")
    commands.add_parser("uninstall-service").add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        queue = Queue(args.repo)
        if args.action == "enqueue":
            with args.task_file.open("rb") as stream:
                task = stream.read(runner.MAX_TASK + 1).decode("utf-8")
            result = queue.enqueue(task, args.prefer, args.write, args.timeout, args.request_id)
        elif args.action == "status":
            result = queue.status(args.job_id)
        elif args.action in ("cancel", "resume", "resolve"):
            result = getattr(queue, args.action)(args.job_id)
        elif args.action == "install-service":
            result = install_service(queue, args.python, args.codex, args.apply)
        elif args.action == "service-status":
            result = service_status(queue)
        elif args.action == "uninstall-service":
            result = uninstall_service(queue, args.apply)
        elif not args.execute:
            result = {"status": "worker_dry_run"}
        else:
            previous = signal.getsignal(signal.SIGTERM)
            def terminate(signum, frame):
                raise KeyboardInterrupt
            signal.signal(signal.SIGTERM, terminate)
            try:
                result = queue.work(args.codex)
            finally:
                signal.signal(signal.SIGTERM, previous)
        print(json.dumps(result))
        return 0
    except KeyboardInterrupt:
        print('{"status":"interrupted"}')
        return 130
    except (runner.RunnerError, OSError, ValueError, UnicodeError,
            subprocess.SubprocessError) as error:
        reason = str(error) if isinstance(error, runner.RunnerError) else "local_operation_failed"
        print(json.dumps({"status": "blocked", "reason": reason}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
