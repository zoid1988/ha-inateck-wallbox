"""Conservative source-tree check; reports locations, never matched values.

This supplements review and the private known-secret audit. It is not a general
secret detection product and does not prove that a repository is safe to publish.
"""

import re
import struct
import sys
import zlib
from pathlib import Path

IGNORED = {
    ".git",
    ".venv",
    ".venv-ha",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "build",
    "dist",
}
PROHIBITED_SUFFIXES = {
    ".bin",
    ".elf",
    ".pcap",
    ".pcapng",
    ".jsonl",
    ".pem",
    ".key",
    ".p12",
}
PATTERNS = {
    "JWT-like credential": re.compile(
        r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{20,}"
    ),
    "personal filesystem path": re.compile(r"/Users/[A-Za-z0-9_.-]+/"),
    "private IPv4 address": re.compile(
        r"(?<![\d.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})(?![\d.])"
    ),
    "personal LAN hostname": re.compile(r"https?://[^\s/'\"]+\.lan(?=[:/\s'\"]|$)"),
}

BRAND_ICONS = {
    Path("custom_components/inateck_wallbox/brand/icon.png"): 256,
    Path("custom_components/inateck_wallbox/brand/icon@2x.png"): 512,
}


def brand_icon_error(path: Path, relative: Path) -> str | None:
    """Allow only the project's bounded, metadata-free RGBA brand images."""
    size = BRAND_ICONS.get(relative)
    if size is None:
        return "unexpected binary content"
    data = path.read_bytes()
    if len(data) > 250_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "invalid brand PNG"
    offset = 8
    chunks = []
    while offset + 12 <= len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        end = offset + 12 + length
        if end > len(data):
            return "invalid brand PNG"
        kind = data[offset + 4 : offset + 8]
        payload = data[offset + 8 : end - 4]
        crc = struct.unpack_from(">I", data, end - 4)[0]
        if kind not in (b"IHDR", b"IDAT", b"IEND"):
            return "brand PNG metadata or unsupported chunk"
        if zlib.crc32(kind + payload) != crc:
            return "invalid brand PNG checksum"
        if kind == b"IHDR" and payload != struct.pack(
            ">IIBBBBB", size, size, 8, 6, 0, 0, 0
        ):
            return "invalid brand PNG dimensions or format"
        if kind == b"IEND" and payload:
            return "invalid brand PNG"
        chunks.append(kind)
        offset = end
    if (
        offset != len(data)
        or len(chunks) < 3
        or chunks[0] != b"IHDR"
        or chunks[-1] != b"IEND"
        or any(k != b"IDAT" for k in chunks[1:-1])
    ):
        return "invalid brand PNG layout"
    return None


def inspect(root: Path) -> list[str]:
    findings = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(
            part in IGNORED or part.endswith(".egg-info") for part in relative.parts
        ):
            continue
        if path.is_symlink():
            findings.append(f"{relative}: symlinks require explicit review")
            continue
        if not path.is_file():
            continue
        if path.suffix.lower() == ".png":
            issue = brand_icon_error(path, relative)
            if issue:
                findings.append(f"{relative}: {issue}")
            continue
        if (
            path.suffix.lower() in PROHIBITED_SUFFIXES
            or path.name
            in {"secrets.yaml", "secrets.yml", ".env", "original-key-tables.json"}
            or "credentials" in path.name.lower()
            and path.suffix == ".json"
            or path.name.startswith("session")
            and path.suffix == ".json"
            or path.name.startswith(".env.")
            and path.name != ".env.example"
        ):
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
    root = (
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else Path(__file__).resolve().parents[1]
    )
    issues = inspect(root)
    for issue in issues:
        print(issue)
    if issues:
        raise SystemExit(1)
    print("Public-tree check passed; no private data is loaded by this check.")
