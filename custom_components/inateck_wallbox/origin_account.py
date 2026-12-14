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
    MAX_APP_BYTES,
    BootstrapError,
    response_secret_from_app,
    valid_response_secret,
)
from ._protocol.origin import OriginClient, ResponseCipher
from ._protocol.origin_http import AiohttpOriginTransport
from .const import DOMAIN

APP_URL = "https://d.apkpure.net/b/XAPK/com.inateck.synergy?version=latest"
APP_HOSTS = {"d.apkpure.net", "data.winudf.com"}
BOOTSTRAP_KEY = DOMAIN + ".origin_bootstrap"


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
        path = None
        stream = None
        try:
            fd, name = await hass.async_add_executor_job(tempfile.mkstemp)
            path = Path(name)
            stream = await hass.async_add_executor_job(os.fdopen, fd, "wb")
            url = APP_URL
            for hop in range(4):
                parts = urlsplit(url)
                if (
                    parts.scheme != "https"
                    or parts.hostname not in APP_HOSTS
                    or parts.username
                    or parts.password
                    or parts.port not in (None, 443)
                ):
                    raise BootstrapError("cannot_download")
                async with session.get(
                    url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=150)
                ) as response:
                    if response.status in (301, 302, 303, 307, 308) and hop < 3:
                        url = urljoin(url, response.headers.get("Location", ""))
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
                        await hass.async_add_executor_job(stream.write, chunk)
                    break
            else:
                raise BootstrapError("cannot_download")
            await hass.async_add_executor_job(stream.close)
            stream = None
            secret = await hass.async_add_executor_job(response_secret_from_app, path)
            await Store(hass, 1, BOOTSTRAP_KEY).async_save(
                {"secret": secret, "app_version": "1.2.7"}
            )
            return secret
        except TimeoutError, aiohttp.ClientError, OSError:
            raise BootstrapError("cannot_download") from None
        finally:
            if stream is not None:
                await hass.async_add_executor_job(stream.close)
            if path is not None:
                await hass.async_add_executor_job(path.unlink, True)
            await session.close()


def make_origin_client(hass, secret):
    return OriginClient(
        AiohttpOriginTransport(async_get_clientsession(hass)),
        cipher=ResponseCipher(secret),
    )
