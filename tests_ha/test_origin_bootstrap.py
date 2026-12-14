"""HA app-download boundary: synthetic bytes, no public download or account request."""

from unittest.mock import AsyncMock, MagicMock, patch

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
