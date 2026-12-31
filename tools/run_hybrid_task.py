"""Opt-in Codex task supervisor; dry-run by default, no daemon or GUI changes.

Only explicit provider quota errors permit one cross-provider fallback. Raw
events, reasoning, prompts and credentials are never written to the checkpoint
or printed. This is a local development tool, not part of the HA integration.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time


MODELS = {"openai": "gpt-6.1-sol", "ollama": "deepseek-v4.1-flash:cloud"}
QUOTA_CODES = {"usage_limit_reached", "insufficient_quota", "quota_exceeded"}
QUOTA_MESSAGE = re.compile(
    r"^(?:you've hit your usage limit\b|you have reached your usage limit\b|"
    r"usage limit (?:reached|exceeded)\b|insufficient quota\b|quota exceeded\b|"
    r"you have reached your (?:daily|weekly|monthly) usage limit\b)", re.I
)
MAX_LINE = 1024 * 1024
MAX_TASK = 64 * 1024


class RunnerError(Exception):
    """Fixed, non-sensitive failure code suitable for reduced output."""


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, timeout=15,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, check=False,
    )
    if result.returncode:
        raise RunnerError("git_check_failed")
    return result.stdout.decode().strip()


def repository(root):
    root = Path(git(root, "rev-parse", "--show-toplevel")).resolve()
    common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    for name in ("AGENTS.md", "PROJECT_STATE.md"):
        if not (root / name).is_file():
            raise RunnerError("missing_repository_instructions")
    return root, common


@contextmanager
def task_lock(common):
    # All cooperating invocations, including linked worktrees, share this lock.
    fd = os.open(common / "hybrid-runner.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RunnerError("another_runner_is_active") from None
        yield fd
    finally:
        os.close(fd)


def save_state(path, state):
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    # Same-directory replacement survives partial writes without storing logs.
    fd, temporary = tempfile.mkstemp(prefix=".hybrid-state-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(state, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def is_quota(error):
    if not isinstance(error, dict):
        return False
    code = error.get("code")
    if isinstance(code, str) and code in QUOTA_CODES:
        return True
    message = error.get("message")
    return isinstance(message, str) and bool(QUOTA_MESSAGE.match(message.strip()))


class Events:
    """Reduce only top-level terminal events, never tool or assistant text."""

    def __init__(self):
        self.completed = False
        self.failed = False
        self.quota = False
        self.other_error = False
        self.invalid = False
        self.buffer = b""

    def feed(self, chunk):
        self.buffer += chunk
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            self.line(line)
        if len(self.buffer) > MAX_LINE:
            self.invalid = True

    def line(self, line):
        if len(line) > MAX_LINE:
            self.invalid = True
            return
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            self.invalid = True
            return
        if not isinstance(event, dict):
            self.invalid = True
            return
        kind = event.get("type")
        if kind == "turn.completed":
            if self.completed or self.failed:
                self.invalid = True
            self.completed = True
        elif kind in ("error", "turn.failed"):
            if self.completed or (kind == "turn.failed" and self.failed):
                self.invalid = True
            if kind == "turn.failed":
                self.failed = True
            error = event.get("error") if kind == "turn.failed" else event
            if is_quota(error):
                self.quota = True
            else:
                self.other_error = True

    def outcome(self, returncode):
        if self.buffer:
            self.line(self.buffer)
            self.buffer = b""
        if self.invalid:
            return "invalid_stream"
        if self.other_error:
            return "provider_error"
        if returncode == 0 and self.completed and not self.failed and not self.quota:
            return "completed"
        if returncode > 0 and self.quota and not self.completed:
            return "quota_exhausted"
        return "provider_error"


def command(executable, provider, model, root, write):
    result = [
        executable, "exec", "--ignore-user-config", "--ephemeral",
        "--no-subagents", "--no-read-memories", "--web-search", "disabled",
        "--reasoning-summary", "none", "--json", "--color", "never",
        "--sandbox", "workspace-write" if write else "read-only",
        "--cd", str(root), "--model", model,
    ]
    if provider == "ollama":
        result += ["--oss", "--local-provider", "ollama"]
    else:
        result += ["--effort", "medium"]
    return result + ["-"]


def child_environment():
    env = dict(os.environ)
    # Fresh sessions use existing ChatGPT/Ollama sign-ins, not inherited thread
    # context or an accidental OpenAI API-key/provider override.
    for key in ("CODEX_THREAD_ID", "CODEX_TURN_ID", "CODEX_SESSION_ID",
                "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        env.pop(key, None)
    return env


def stop_group(process):
    # Reap the leader and stop remaining local children before any fallback.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            break
        if sig == signal.SIGTERM:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
    process.wait()


def run_process(argv, prompt, timeout, lock_fd, should_cancel=None):
    events = Events()
    if should_cancel and should_cancel():
        return "cancelled"
    # Anonymous temporary stdin avoids command-line prompt disclosure and pipe
    # backpressure before the timeout starts. It is closed on every exit path.
    with tempfile.TemporaryFile() as source:
        source.write(prompt.encode())
        source.seek(0)
        process = subprocess.Popen(
            argv, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=child_environment(), start_new_session=True, pass_fds=(lock_fd,),
        )
        deadline = time.monotonic() + timeout
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    if should_cancel and should_cancel():
                        return "cancelled"
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return "timed_out"
                    for key, _ in selector.select(min(remaining, 0.2)):
                        chunk = os.read(key.fd, 65536)
                        if chunk:
                            events.feed(chunk)
                            if events.invalid:
                                return "invalid_stream"
                        else:
                            selector.unregister(key.fileobj)
                try:
                    code = process.wait(timeout=max(0.001, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    return "timed_out"
                return events.outcome(code)
        finally:
            stop_group(process)
            process.stdout.close()


def task_prompt(task, resume, write):
    return (
        "This is one bounded repository development task. Read AGENTS.md and "
        "PROJECT_STATE.md first. Inspect Git status and diffs. Respect repository "
        "rules and preserve unrelated work. Do not commit, push, publish, deploy, "
        "change account/host settings or operate real devices. Do not launch "
        "background jobs or other agents. Do not store secrets or raw transcripts. "
        "Reply to the owner in German; maintain documentation in English. "
        + ("A prior process may have partially completed this same task. Inspect "
           "existing results and checkpoints before acting; never blindly repeat "
           "an operation. " if resume else "")
        + ("Update PROJECT_STATE.md at meaningful milestones and before long "
           "operations, with completed/unfinished work and actual test results. "
           if write else "This task is read-only. Do not change any files. ")
        + "A successful agent turn is not proof that tests or the task passed. "
        "Report remaining failures and the next concrete action.\n\nOwner task:\n"
        + task
    )


def supervise(root, common, task, preferred, models, write, resume, timeout,
              executable="codex", should_cancel=None):
    digest = hashlib.sha256(task.encode()).hexdigest()
    state_path = common / "hybrid-runner-state.json"
    with task_lock(common) as lock_fd:
        head = git(root, "rev-parse", "HEAD")
        identity = {"repository": str(root), "task_sha256": digest,
                    "source_head": head, "write": write, "models": models}
        old = None
        if state_path.exists():
            try:
                old = json.loads(state_path.read_text())
                if not isinstance(old, dict) or old.get("version") != 1:
                    raise ValueError
            except (ValueError, UnicodeError):
                raise RunnerError("invalid_checkpoint") from None
        if resume:
            if (not old or old.get("status") in ("completed", "abandoned")
                    or any(old.get(k) != v for k, v in identity.items())):
                raise RunnerError("checkpoint_does_not_match_task")
        elif old and old.get("status") not in ("completed", "abandoned"):
            raise RunnerError("unfinished_task_requires_explicit_resume")
        if write and not resume and git(root, "status", "--porcelain"):
            raise RunnerError("new_write_task_requires_clean_worktree")
        staged = git(root, "diff", "--cached", "--binary")
        state = {"version": 1, **identity, "preferred": preferred,
                 "status": "running", "attempts": []}
        save_state(state_path, state)
        order = [preferred, "ollama" if preferred == "openai" else "openai"]
        try:
            for provider in order:
                attempt = {"provider": provider, "outcome": "running"}
                state["attempts"].append(attempt)
                save_state(state_path, state)
                try:
                    process_args = (
                        command(executable, provider, models[provider], root, write),
                        task_prompt(task, resume or len(state["attempts"]) > 1, write),
                        timeout, lock_fd,
                    )
                    outcome = run_process(*process_args, *(
                        (should_cancel,) if should_cancel is not None else ()
                    ))
                except OSError:
                    outcome = "launch_failed"
                attempt["outcome"] = outcome
                if (git(root, "rev-parse", "HEAD") != head
                        or git(root, "diff", "--cached", "--binary") != staged):
                    outcome = attempt["outcome"] = "git_boundary_changed"
                state["status"] = outcome
                save_state(state_path, state)
                if outcome != "quota_exhausted":
                    return state
            return state
        except BaseException:
            state["status"] = "interrupted"
            state["attempts"][-1]["outcome"] = "interrupted"
            save_state(state_path, state)
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--task-file", type=Path, required=True)
    parser.add_argument("--prefer", choices=MODELS, default="openai")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--openai-model", default=MODELS["openai"])
    parser.add_argument("--ollama-model", default=MODELS["ollama"])
    args = parser.parse_args(argv)
    try:
        if not math.isfinite(args.timeout) or not 0 < args.timeout <= 3600:
            raise RunnerError("invalid_timeout")
        raw = args.task_file.read_bytes()
        if not raw.strip() or len(raw) > MAX_TASK:
            raise RunnerError("invalid_task_file")
        task = raw.decode("utf-8")
        root, common = repository(args.repo)
        models = {"openai": args.openai_model, "ollama": args.ollama_model}
        if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,150}", m)
                   for m in models.values()):
            raise RunnerError("invalid_model_name")
        if not args.execute:
            print(json.dumps({"status": "dry_run", "preferred": args.prefer,
                              "models": models, "write": args.write,
                              "max_provider_attempts": 2}))
            return 0
        previous_handler = signal.getsignal(signal.SIGTERM)
        def terminate(signum, frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, terminate)
        try:
            result = supervise(root, common, task, args.prefer, models, args.write,
                               args.resume, args.timeout)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
        print(json.dumps({k: result[k] for k in ("status", "attempts")}))
        if result["status"] == "completed":
            return 0
        return 75 if result["status"] == "quota_exhausted" else 1
    except KeyboardInterrupt:
        print('{"status":"interrupted"}')
        return 130
    except (OSError, UnicodeError, subprocess.SubprocessError, RunnerError) as error:
        code = str(error) if isinstance(error, RunnerError) else "local_operation_failed"
        print(json.dumps({"status": "blocked", "reason": code}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
