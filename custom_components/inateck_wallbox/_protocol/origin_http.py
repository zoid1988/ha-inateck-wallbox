"""Optional aiohttp transport, fixed Origin endpoints and no automatic retries."""

import asyncio
from datetime import datetime, timezone

import aiohttp

from .origin import MAX_BODY, OriginError, OriginProblem, decode_json
from .recovery import retry_after_seconds

BASE_URL = "https://tomons-app.licheng-tech.com/origin/api/"
ENDPOINTS = {"auth/login", "auth/profile", "device/list"}


class AiohttpOriginTransport:
    """Uses a caller-owned session; importing/constructing does not connect.

    Supply a session without secret-bearing tracing/default credentials. HA can
    supply its own ClientSession. This class never closes the shared session.
    """

    def __init__(self, session: aiohttp.ClientSession):
        self._session = session

    async def request(self, endpoint, *, token=None, payload=None):
        if endpoint not in ENDPOINTS or (endpoint == "auth/login") != (
            payload is not None
        ):
            raise ValueError("Unsupported Origin operation")
        if endpoint != "auth/login" and not token:
            raise OriginError(OriginProblem.AUTH_REQUIRED)
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            async with self._session.request(
                "POST" if payload is not None else "GET",
                BASE_URL + endpoint,
                headers=headers,
                json=payload,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=20),
                raise_for_status=False,
                ssl=True,
            ) as response:
                if response.status != 200:
                    problem = {
                        401: OriginProblem.AUTH_REQUIRED,
                        403: OriginProblem.ACCESS_DENIED,
                        429: OriginProblem.RATE_LIMITED,
                        408: OriginProblem.SERVER,
                        425: OriginProblem.SERVER,
                    }.get(
                        response.status,
                        OriginProblem.SERVER
                        if response.status >= 500
                        else OriginProblem.INVALID_RESPONSE,
                    )
                    hint = retry_after_seconds(
                        response.headers.get("Retry-After"),
                        now=datetime.now(timezone.utc),
                    )
                    raise OriginError(problem, retry_after_s=hint)
                body = bytearray()
                async for chunk in response.content.iter_chunked(16384):
                    if len(body) + len(chunk) > MAX_BODY:
                        raise OriginError(OriginProblem.INVALID_RESPONSE)
                    body.extend(chunk)
                result = decode_json(bytes(body))
                if not isinstance(result, dict):
                    raise OriginError(OriginProblem.INVALID_RESPONSE)
                return result
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
            raise OriginError(OriginProblem.NETWORK) from None
