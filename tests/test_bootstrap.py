"""Pinned public app data reader; generated archives only, never vendor code."""

import hashlib
import io
import json
import zipfile
from dataclasses import replace

import pytest

from inateck_wallbox.bootstrap import (
    AppSpec,
    BootstrapError,
    response_secret_from_app,
    valid_response_secret,
)

SECRET = "synthetic-response-constant-only"


def app(tmp_path, *, manifest=None, secret=SECRET, duplicate=False):
    library = b"synthetic-not-executable\0" + secret.encode() + b"\0tail"
    split = io.BytesIO()
    with zipfile.ZipFile(split, "w") as z:
        z.writestr("lib/armeabi-v7a/libapp.so", library)
    path = tmp_path / "generated.xapk"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "manifest.json",
            json.dumps(
                {
                    "package_name": "com.inateck.synergy",
                    "version_name": "1.2.7",
                    "version_code": "28",
                }
            )
            if manifest is None
            else manifest,
        )
        z.writestr("config.armeabi_v7a.apk", split.getvalue())
        if duplicate:
            with pytest.warns(UserWarning):
                z.writestr("config.armeabi_v7a.apk", split.getvalue())
    spec = AppSpec(
        hashlib.sha256(path.read_bytes()).hexdigest(),
        hashlib.sha256(library).hexdigest(),
        hashlib.sha256(secret.encode()).hexdigest(),
        len(b"synthetic-not-executable\0"),
        len(secret),
    )
    return path, spec


def test_pinned_app_reader_returns_only_response_material(tmp_path):
    path, spec = app(tmp_path)
    before = set(tmp_path.iterdir())
    assert response_secret_from_app(path, spec) == SECRET
    assert valid_response_secret(SECRET, spec)
    assert set(tmp_path.iterdir()) == before
    assert SECRET not in repr(spec)


@pytest.mark.parametrize("field", ["archive_sha256", "library_sha256", "secret_sha256"])
def test_any_digest_mismatch_fails_closed(tmp_path, field):
    path, spec = app(tmp_path)
    with pytest.raises(BootstrapError, match="^app_changed$"):
        response_secret_from_app(path, replace(spec, **{field: "0" * 64}))


@pytest.mark.parametrize(
    "manifest",
    [
        "{}",
        "[]",
        "bad-json",
        '{"package_name":"other","version_name":"1.2.7"}',
        '{"package_name":"com.inateck.synergy","version_name":"next"}',
    ],
)
def test_unexpected_manifest_has_fixed_error(tmp_path, manifest):
    path, spec = app(tmp_path, manifest=manifest)
    with pytest.raises(BootstrapError, match="^app_changed$"):
        response_secret_from_app(path, spec)


def test_duplicate_members_rejected(tmp_path):
    path, spec = app(tmp_path, duplicate=True)
    with pytest.raises(BootstrapError):
        response_secret_from_app(path, spec)


@pytest.mark.parametrize("offset,length", [(0, 12), (9999999, 30), (0, 0)])
def test_invalid_constant_range_is_rejected(tmp_path, offset, length):
    path, spec = app(tmp_path)
    with pytest.raises(BootstrapError):
        response_secret_from_app(path, replace(spec, offset=offset, length=length))


def test_archive_size_bound(tmp_path, monkeypatch):
    path, spec = app(tmp_path)
    monkeypatch.setattr("inateck_wallbox.bootstrap.MAX_APP_BYTES", 10)
    with pytest.raises(BootstrapError):
        response_secret_from_app(path, spec)


@pytest.mark.parametrize("code", ["29", 28, None, "latest"])
def test_version_code_must_match_the_examined_build(tmp_path, code):
    manifest = json.dumps(
        {
            "package_name": "com.inateck.synergy",
            "version_name": "1.2.7",
            "version_code": code,
        }
    )
    path, spec = app(tmp_path, manifest=manifest)
    with pytest.raises(BootstrapError, match="^app_changed$"):
        response_secret_from_app(path, spec)


def test_ha_runtime_copy_matches_independent_sources():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for module in (
        "codec",
        "profile",
        "recovery",
        "origin",
        "origin_http",
        "bootstrap",
        "diagnostics",
        "measurements",
        "cloud_read",
        "receiver_setup",
    ):
        assert (
            root / "custom_components/inateck_wallbox/_protocol" / f"{module}.py"
        ).read_bytes() == (root / "src/inateck_wallbox" / f"{module}.py").read_bytes()
