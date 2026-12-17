"""HA app-download boundary: synthetic bytes, no public download or account request."""

import asyncio
import os
import threading
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest
from homeassistant.helpers.storage import Store

from custom_components.inateck_wallbox import origin_account as module
from custom_components.inateck_wallbox._protocol.bootstrap import BootstrapError

SECRET = "synthetic-test-secret"


class Response:
    def __init__(
        self, status=200, body=b"synthetic-app-archive", location=None, length=None
    ):
        self.status = status
        self.content_length = len(body) if length is None else length
        self.headers = {"Location": location} if location else {}
        self.content = self
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def iter_chunked(self, size):
        yield self.body


@pytest.fixture
def download_session():
    session = MagicMock()
    session.close = AsyncMock()
    with patch.object(module, "async_create_clientsession", return_value=session):
        yield session


async def test_cached_material_does_not_download(hass):
    await Store(hass, 1, module.BOOTSTRAP_KEY).async_save({"secret": SECRET})
    with (
        patch.object(module, "valid_response_secret", lambda x: x == SECRET),
        patch.object(module, "async_create_clientsession") as create,
    ):
        assert await module.async_prepare_secret(hass) == SECRET
        create.assert_not_called()


async def test_public_download_is_separate_and_temporary_file_removed(
    hass, download_session
):
    download_session.get.side_effect = [
        Response(302, location="https://data.winudf.com/synthetic-download"),
        Response(),
    ]
    seen = []

    def extract(path):
        seen.append(path)
        assert path.read_bytes() == b"synthetic-app-archive"
        return SECRET

    with patch.object(module, "response_secret_from_app", extract):
        assert await module.async_prepare_secret(hass) == SECRET
    assert len(seen) == 1 and not seen[0].exists()
    for call in download_session.get.call_args_list:
        assert "token" not in str(call) and "Authorization" not in str(call)
        assert call.kwargs["allow_redirects"] is False
    download_session.close.assert_awaited_once()
    saved = await Store(hass, 1, module.BOOTSTRAP_KEY).async_load()
    assert saved["secret"] == SECRET and "password" not in saved


@pytest.mark.parametrize(
    "location",
    [
        "http://data.winudf.com/app",
        "https://unrelated.example.test/app",
        "https://name:password@data.winudf.com/app",
        "https://data.winudf.com:123/app",
        "https://data.winudf.com:invalid/app",
        "https://data.winudf.com:99999/app",
    ],
)
async def test_download_redirect_is_restricted(hass, download_session, location):
    download_session.get.return_value = Response(302, location=location)
    with pytest.raises(BootstrapError, match="cannot_download"):
        await module.async_prepare_secret(hass)
    assert download_session.get.call_count == 1
    download_session.close.assert_awaited_once()
    assert await Store(hass, 1, module.BOOTSTRAP_KEY).async_load() is None


@pytest.mark.parametrize(
    "response",
    [Response(403), Response(500), Response(length=module.MAX_APP_BYTES + 1)],
)
async def test_failed_or_oversized_download_never_caches(
    hass, download_session, response
):
    download_session.get.return_value = response
    with pytest.raises(BootstrapError):
        await module.async_prepare_secret(hass)
    assert await Store(hass, 1, module.BOOTSTRAP_KEY).async_load() is None


async def test_changed_archive_is_not_cached(hass, download_session):
    download_session.get.return_value = Response()
    seen = []

    def extract(path):
        seen.append(path)
        raise BootstrapError()

    with (
        patch.object(module, "response_secret_from_app", extract),
        pytest.raises(BootstrapError),
    ):
        await module.async_prepare_secret(hass)
    assert not seen[0].exists()
    assert await Store(hass, 1, module.BOOTSTRAP_KEY).async_load() is None


async def test_cancellation_during_file_creation_removes_late_executor_resource(
    hass, download_session
):
    started, finished = asyncio.Event(), asyncio.Event()
    release = threading.Event()
    original = module.tempfile.mkstemp
    resources = {}

    def delayed_create():
        fd, name = original()
        resources.update(fd=fd, path=Path(name), inode=os.fstat(fd).st_ino)
        hass.loop.call_soon_threadsafe(started.set)
        try:
            assert release.wait(5), "Test must release the executor worker"
        finally:
            hass.loop.call_soon_threadsafe(finished.set)
        return fd, name

    with patch.object(module.tempfile, "mkstemp", delayed_create):
        task = asyncio.create_task(module.async_prepare_secret(hass))
        try:
            async with asyncio.timeout(5):
                await started.wait()
            task.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
            async with asyncio.timeout(5):
                await finished.wait()
            assert not resources["path"].exists()
            try:
                assert os.fstat(resources["fd"]).st_ino != resources["inode"]
            except OSError:
                pass
        finally:
            release.set()
            # Keep even the intentionally failing pre-fix run free of leaked files/FDs.
            if resources:
                try:
                    if os.fstat(resources["fd"]).st_ino == resources["inode"]:
                        os.close(resources["fd"])
                except OSError:
                    pass
                resources["path"].unlink(missing_ok=True)
    download_session.close.assert_awaited_once()
    download_session.get.assert_not_called()


async def test_concurrent_setup_downloads_once_and_reuses_verified_cache(
    hass, download_session
):
    download_session.get.return_value = Response()
    with (
        patch.object(module, "valid_response_secret", lambda value: value == SECRET),
        patch.object(
            module, "response_secret_from_app", return_value=SECRET
        ) as extract,
    ):
        results = await asyncio.gather(
            *(module.async_prepare_secret(hass) for _ in range(3))
        )
    assert results == [SECRET] * 3
    download_session.get.assert_called_once()
    download_session.close.assert_awaited_once()
    extract.assert_called_once()


async def test_missing_redirect_location_fails_without_repeated_requests(
    hass, download_session
):
    download_session.get.return_value = Response(302)
    with pytest.raises(BootstrapError, match="cannot_download"):
        await module.async_prepare_secret(hass)
    download_session.get.assert_called_once()
    download_session.close.assert_awaited_once()


def test_download_url_selects_the_examined_build_not_latest():
    parts = urlsplit(module.APP_URL)
    assert parts.scheme == "https" and parts.hostname == "d.apkpure.net"
    assert parts.path == "/b/XAPK/" + module.EXAMINED_APP.package
    assert parse_qs(parts.query) == {"versionCode": [module.EXAMINED_APP.version_code]}
    assert "latest" not in module.APP_URL


class PausedResponse(Response):
    def __init__(self):
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def iter_chunked(self, size):
        self.started.set()
        await self.release.wait()
        yield self.body


def keep_downloads_in(directory):
    original = module.tempfile.mkstemp
    return patch.object(module.tempfile, "mkstemp", lambda: original(dir=directory))


async def test_cancel_stream_removes_file_and_closes_session_without_cache(
    hass, download_session, tmp_path
):
    response = PausedResponse()
    download_session.get.return_value = response
    with (
        keep_downloads_in(tmp_path),
        patch.object(module, "response_secret_from_app") as extract,
    ):
        task = asyncio.create_task(module.async_prepare_secret(hass))
        async with asyncio.timeout(5):
            await response.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        extract.assert_not_called()
    assert not list(tmp_path.iterdir())
    download_session.close.assert_awaited_once()
    assert await Store(hass, 1, module.BOOTSTRAP_KEY).async_load() is None


async def test_total_deadline_cleans_stalled_download(hass, download_session, tmp_path):
    download_session.get.return_value = PausedResponse()
    with (
        keep_downloads_in(tmp_path),
        patch.object(module, "DOWNLOAD_TIMEOUT_SECONDS", 0.05),
        patch.object(module, "response_secret_from_app") as extract,
        pytest.raises(BootstrapError, match="cannot_download"),
    ):
        await module.async_prepare_secret(hass)
    assert not list(tmp_path.iterdir())
    extract.assert_not_called()
    download_session.close.assert_awaited_once()
    assert await Store(hass, 1, module.BOOTSTRAP_KEY).async_load() is None


async def test_cancel_waiting_setup_does_not_cancel_download_owner(
    hass, download_session
):
    response = PausedResponse()
    download_session.get.return_value = response
    with (
        patch.object(module, "valid_response_secret", lambda value: value == SECRET),
        patch.object(module, "response_secret_from_app", return_value=SECRET),
    ):
        owner = asyncio.create_task(module.async_prepare_secret(hass))
        async with asyncio.timeout(5):
            await response.started.wait()
        waiter = asyncio.create_task(module.async_prepare_secret(hass))
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert not owner.done()
        download_session.close.assert_not_awaited()
        response.release.set()
        assert await owner == SECRET
    download_session.get.assert_called_once()
    download_session.close.assert_awaited_once()


async def test_repeated_cancellation_waits_for_write_before_closing(
    hass, download_session, tmp_path
):
    started = asyncio.Event()
    release = threading.Event()
    original = module.os.fdopen
    tracking = {"writing": False, "closed_during_write": False, "written": False}

    class SlowFile:
        def __init__(self, stream):
            self.stream = stream

        def write(self, data):
            tracking["writing"] = True
            hass.loop.call_soon_threadsafe(started.set)
            try:
                assert release.wait(5)
                result = self.stream.write(data)
                tracking["written"] = True
                return result
            finally:
                tracking["writing"] = False

        def close(self):
            tracking["closed_during_write"] |= tracking["writing"]
            self.stream.close()

    download_session.get.return_value = Response()
    with (
        keep_downloads_in(tmp_path),
        patch.object(module.os, "fdopen", lambda *args: SlowFile(original(*args))),
    ):
        task = asyncio.create_task(module.async_prepare_secret(hass))
        try:
            async with asyncio.timeout(5):
                await started.wait()
            task.cancel()
            await asyncio.sleep(0)
            task.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            release.set()
    assert tracking["written"] and not tracking["closed_during_write"]
    assert not list(tmp_path.iterdir())
    download_session.close.assert_awaited_once()
    assert await Store(hass, 1, module.BOOTSTRAP_KEY).async_load() is None
