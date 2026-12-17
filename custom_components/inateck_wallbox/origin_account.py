"""Explicit setup-only Origin account validation; no MQTT or device commands."""

import asyncio
import os
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import aiohttp
from homeassistant.helpers.aiohttp_client import (
    async_create_clientsession,
    async_get_clientsession,
)
from homeassistant.helpers.storage import Store

from ._protocol.bootstrap import (
    EXAMINED_APP,
    MAX_APP_BYTES,
    BootstrapError,
    response_secret_from_app,
    valid_response_secret,
)
from ._protocol.origin import OriginClient, ResponseCipher
from ._protocol.origin_http import AiohttpOriginTransport
from .const import DOMAIN

APP_URL = (
    f"https://d.apkpure.net/b/XAPK/{EXAMINED_APP.package}"
    f"?versionCode={EXAMINED_APP.version_code}"
)
APP_HOSTS = {"d.apkpure.net", "data.winudf.com"}
BOOTSTRAP_KEY = DOMAIN + ".origin_bootstrap"
DOWNLOAD_TIMEOUT_SECONDS = 180


class _AppDownload:
    """Keep ownership even when cancellation races with an executor result."""

    def __init__(self):
        self.path = None
        self.stream = None

    def open(self):
        fd, name = tempfile.mkstemp()
        self.path = Path(name)
        try:
            self.stream = os.fdopen(fd, "wb")
        except Exception:
            os.close(fd)
            raise

    def close(self):
        if self.stream is not None:
            self.stream.close()

    def cleanup(self):
        try:
            self.close()
        finally:
            if self.path is not None:
                self.path.unlink(missing_ok=True)


async def _complete_io(hass, operation, *args):
    """Finish owned disk work before cancellation allows cleanup to start.

    Executor work cannot be stopped by cancelling its awaiter. Shielding alone
    would abandon the result and could leak a newly created file/descriptor or
    close a stream while another thread was still writing it.
    """
    job = hass.async_add_executor_job(operation, *args)
    cancelled = None
    while True:
        try:
            result = await asyncio.shield(job)
        except asyncio.CancelledError as error:
            if job.cancelled():
                raise
            cancelled = error
        except Exception:
            if cancelled is not None:
                raise cancelled from None
            raise
        else:
            if cancelled is not None:
                raise cancelled
            return result


def _validate_download_url(url):
    try:
        parts = urlsplit(url)
        if (
            not url
            or any(ord(char) < 32 for char in url)
            or parts.scheme != "https"
            or parts.hostname not in APP_HOSTS
            or parts.username
            or parts.password
            or parts.fragment
            or parts.port not in (None, 443)
        ):
            raise ValueError()
    except ValueError:
        raise BootstrapError("cannot_download") from None


async def async_cached_secret(hass):
    cached = await Store(hass, 1, BOOTSTRAP_KEY).async_load()
    secret = cached.get("secret") if isinstance(cached, dict) else None
    return secret if valid_response_secret(secret) else None


async def async_prepare_secret(hass):
    """One consented, digest-pinned public app download, cached privately in HA."""
    lock = hass.data.setdefault(DOMAIN, {}).setdefault("bootstrap_lock", asyncio.Lock())
    async with lock:
        if secret := await async_cached_secret(hass):
            return secret
        session = async_create_clientsession(hass)
        download = _AppDownload()
        try:
            async with asyncio.timeout(DOWNLOAD_TIMEOUT_SECONDS):
                await _complete_io(hass, download.open)
                url = APP_URL
                for hop in range(4):
                    _validate_download_url(url)
                    async with session.get(
                        url,
                        allow_redirects=False,
                        timeout=aiohttp.ClientTimeout(total=150),
                    ) as response:
                        if response.status in (301, 302, 303, 307, 308) and hop < 3:
                            location = response.headers.get("Location")
                            if not location:
                                raise BootstrapError("cannot_download")
                            try:
                                url = urljoin(url, location)
                            except ValueError:
                                raise BootstrapError("cannot_download") from None
                            continue
                        if (
                            response.status != 200
                            or response.content_length is not None
                            and response.content_length > MAX_APP_BYTES
                        ):
                            raise BootstrapError("cannot_download")
                        size = 0
                        async for chunk in response.content.iter_chunked(1024 * 1024):
                            size += len(chunk)
                            if size > MAX_APP_BYTES:
                                raise BootstrapError("app_changed")
                            await _complete_io(hass, download.stream.write, chunk)
                        break
                else:
                    raise BootstrapError("cannot_download")
                await _complete_io(hass, download.close)
                secret = await _complete_io(
                    hass, response_secret_from_app, download.path
                )
                await Store(hass, 1, BOOTSTRAP_KEY).async_save(
                    {
                        "secret": secret,
                        "app_version": EXAMINED_APP.version,
                        "version_code": EXAMINED_APP.version_code,
                    }
                )
                return secret
        except TimeoutError, aiohttp.ClientError, OSError:
            raise BootstrapError("cannot_download") from None
        finally:
            try:
                await _complete_io(hass, download.cleanup)
            finally:
                await session.close()


def make_origin_client(hass, secret):
    return OriginClient(
        AiohttpOriginTransport(async_get_clientsession(hass)),
        cipher=ResponseCipher(secret),
    )
