"""Read one pinned public app archive as data. Never execute/extract vendor code.

Only the response constant needed for the owner's authenticated profile is
returned. No manufacturer/device key tables are imported. Network/storage and
user consent belong to the caller; this module performs no network request.
"""

import hashlib
import io
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

from .origin import OriginError, decode_json

MAX_APP_BYTES = 64 * 1024 * 1024
MAX_SPLIT_BYTES = 32 * 1024 * 1024
MAX_LIBRARY_BYTES = 24 * 1024 * 1024


class BootstrapError(Exception):
    """Fixed reason only, never archive bytes, extracted values or paths."""

    def __init__(self, reason="app_changed"):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class AppSpec:
    archive_sha256: str
    library_sha256: str
    secret_sha256: str
    offset: int
    length: int
    package: str = "com.inateck.synergy"
    version: str = "1.2.7"
    version_code: str = "28"


# Compatibility metadata, not the response constant or manufacturer key tables.
EXAMINED_APP = AppSpec(
    "56a37c77e8218f59554028ac84bbf7133c677c4e58ae54080e887072581a859e",
    "98f0aca7d65301d7a1edb0741f63c274ecb9ebf30a6291c85234871055909680",
    "5f04f667e0bc4beea62d00bc3a49675a9f95e628aaec6184e516d5399c90bd4f",
    4909780,
    66,
)


def _member(archive, name, maximum):
    infos = archive.infolist()
    if len(infos) > 128 or sum(i.filename == name for i in infos) != 1:
        raise BootstrapError()
    info = archive.getinfo(name)
    if info.file_size > maximum or info.flag_bits & 1:
        raise BootstrapError()
    with archive.open(info) as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum or len(data) != info.file_size:
        raise BootstrapError()
    return data


def valid_response_secret(secret, spec=EXAMINED_APP):
    return (
        isinstance(secret, str)
        and len(secret) == spec.length
        and secret.isascii()
        and hashlib.sha256(secret.encode()).hexdigest() == spec.secret_sha256
    )


def response_secret_from_app(path: Path, spec=EXAMINED_APP):
    """Digest-pinned archive, bounded members, no writes or app-code execution."""
    try:
        if path.stat().st_size > MAX_APP_BYTES:
            raise BootstrapError()
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            total = 0
            while chunk := stream.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_APP_BYTES:
                    raise BootstrapError()
                digest.update(chunk)
        if digest.hexdigest() != spec.archive_sha256:
            raise BootstrapError()
        with zipfile.ZipFile(path) as archive:
            manifest = decode_json(_member(archive, "manifest.json", 8192))
            if (
                not isinstance(manifest, dict)
                or manifest.get("package_name") != spec.package
                or manifest.get("version_name") != spec.version
                or manifest.get("version_code") != spec.version_code
            ):
                raise BootstrapError()
            split = _member(archive, "config.armeabi_v7a.apk", MAX_SPLIT_BYTES)
        with zipfile.ZipFile(io.BytesIO(split)) as archive:
            library = _member(archive, "lib/armeabi-v7a/libapp.so", MAX_LIBRARY_BYTES)
        if hashlib.sha256(library).hexdigest() != spec.library_sha256:
            raise BootstrapError()
        secret = library[spec.offset : spec.offset + spec.length].decode("ascii")
        if not valid_response_secret(secret, spec):
            raise BootstrapError()
        return secret
    except (
        OSError,
        ValueError,
        UnicodeError,
        KeyError,
        zipfile.BadZipFile,
        RuntimeError,
        OriginError,
        zlib.error,
    ) as error:
        if isinstance(error, BootstrapError):
            raise
        raise BootstrapError() from None
