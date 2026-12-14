"""Conservative source-tree check; reports locations, never matched values.

This supplements review and the private known-secret audit. It is not a general
secret detection product and does not prove that a repository is safe to publish.
"""
from pathlib import Path
import re
import sys

IGNORED = {".git", ".venv", ".venv-ha", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist"}
PROHIBITED_SUFFIXES = {".bin", ".elf", ".pcap", ".pcapng", ".jsonl", ".pem", ".key", ".p12"}
PATTERNS = {
    "JWT-like credential": re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{20,}"),
    "personal filesystem path": re.compile(r"/Users/[A-Za-z0-9_.-]+/"),
    "private IPv4 address": re.compile(r"(?<![\d.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})(?![\d.])"),
    "personal LAN hostname": re.compile(r"https?://[^\s/'\"]+\.lan(?=[:/\s'\"]|$)"),
}


def inspect(root: Path) -> list[str]:
    findings = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part in IGNORED or part.endswith(".egg-info") for part in relative.parts):
            continue
        if path.is_symlink():
            findings.append(f"{relative}: symlinks require explicit review")
            continue
        if not path.is_file():
            continue
        if (path.suffix.lower() in PROHIBITED_SUFFIXES
            or path.name in {"secrets.yaml", "secrets.yml", ".env", "original-key-tables.json"}
            or "credentials" in path.name.lower() and path.suffix == ".json"
            or path.name.startswith("session") and path.suffix == ".json"
            or path.name.startswith(".env.") and path.name != ".env.example"):
            findings.append(f"{relative}: private or binary file type")
            continue
        if path.stat().st_size > 250_000:
            findings.append(f"{relative}: unexpected large file")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeError:
            findings.append(f"{relative}: unexpected binary content")
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for label, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append(f"{relative}:{number}: {label}")
    return findings


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    issues = inspect(root)
    for issue in issues:
        print(issue)
    if issues:
        raise SystemExit(1)
    print("Public-tree check passed; no private data is loaded by this check.")
