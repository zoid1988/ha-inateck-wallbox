"""Transport boundary tests, including no redirect, replay, raw error or I/O."""

import asyncio
import json
from unittest.mock import Mock

import aiohttp
import pytest

from inateck_wallbox.origin import MAX_BODY, OriginError, OriginProblem
from inateck_wallbox.origin_http import BASE_URL, AiohttpOriginTransport


class Response:
    def __init__(self, *, status=200, body=b'{"data":{}}', headers=None, chunks=None):
        self.status, self.headers = status, headers or {}
        self.chunks = [body] if chunks is None else chunks
        self.content = self
        self.closed = False
        self.chunks_read = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.closed = True

    async def iter_chunked(self, size):
        for chunk in self.chunks:
            self.chunks_read += 1
            if isinstance(chunk, BaseException):
                raise chunk
            yield chunk


def transport(response):
    session = Mock(spec=aiohttp.ClientSession)
    session.request.return_value = response
    return AiohttpOriginTransport(session), session


@pytest.mark.parametrize("endpoint", ["auth/login", "auth/profile", "device/list"])
def test_fixed_endpoints_methods_headers_and_verified_transport(endpoint):
    response = Response(chunks=[b'{"da', b'ta":{}}'])
    client, session = transport(response)
    result = asyncio.run(
        client.request(
            endpoint,
            token="synthetic-token",
            payload={"account": "synthetic@example.test"}
            if endpoint == "auth/login"
            else None,
        )
    )
    assert result == {"data": {}} and response.closed
    method, url = session.request.call_args.args
    kwargs = session.request.call_args.kwargs
    assert method == ("POST" if endpoint == "auth/login" else "GET")
    assert url == BASE_URL + endpoint and kwargs["allow_redirects"] is False
    assert kwargs["ssl"] is True and kwargs["timeout"].total == 20
    assert kwargs["headers"]["Authorization"] == "Bearer synthetic-token"
    assert kwargs["raise_for_status"] is False
    session.close.assert_not_called()


@pytest.mark.parametrize(
    "endpoint",
    [
        "../auth/login",
        "device/add-by-share-code",
        "https://other.example.test/",
        "device/update",
        "auth/logout",
    ],
)
def test_no_arbitrary_endpoint_or_account_device_modification(endpoint):
    client, session = transport(Response())
    with pytest.raises(ValueError):
        asyncio.run(client.request(endpoint, token="synthetic-token"))
    session.request.assert_not_called()


def test_protected_operation_requires_token_and_write_payload_is_rejected():
    client, session = transport(Response())
    with pytest.raises(OriginError, match="^auth_required$"):
        asyncio.run(client.request("device/list"))
    with pytest.raises(ValueError):
        asyncio.run(client.request("device/list", token="x", payload={"write": True}))
    session.request.assert_not_called()


@pytest.mark.parametrize(
    "status,reason",
    [
        (301, OriginProblem.INVALID_RESPONSE),
        (302, OriginProblem.INVALID_RESPONSE),
        (401, OriginProblem.AUTH_REQUIRED),
        (403, OriginProblem.ACCESS_DENIED),
        (429, OriginProblem.RATE_LIMITED),
        (408, OriginProblem.SERVER),
        (503, OriginProblem.SERVER),
    ],
)
def test_http_failure_does_not_read_log_or_follow_body(status, reason):
    response = Response(
        status=status,
        headers={"Location": "https://unrelated.example.test/", "Retry-After": "120"},
        body=b"private-server-detail",
    )
    client, session = transport(response)
    with pytest.raises(OriginError) as error:
        asyncio.run(client.request("auth/profile", token="secret-token"))
    assert error.value.reason is reason and error.value.retry_after_s == 120
    assert "private-server-detail" not in str(error.value)
    assert response.chunks_read == 0 and response.closed
    assert session.request.call_count == 1


def test_oversize_stream_closes_without_consuming_the_rest():
    response = Response(chunks=[b" " * MAX_BODY, b" ", b"unread"])
    client, _ = transport(response)
    with pytest.raises(OriginError, match="^invalid_response$"):
        asyncio.run(client.request("auth/profile", token="x"))
    assert response.closed and response.chunks_read == 2


@pytest.mark.parametrize(
    "error",
    [
        aiohttp.ClientConnectionError("private-connect-detail"),
        asyncio.TimeoutError("private-timeout"),
        OSError("private-socket"),
    ],
)
def test_network_failure_is_redacted_and_not_retried(error):
    client, session = transport(Response())
    session.request.side_effect = error
    with pytest.raises(OriginError, match="^network$"):
        asyncio.run(client.request("auth/profile", token="private-token"))
    assert session.request.call_count == 1


def test_mid_stream_failure_closes_and_preserves_cancellation():
    for error in (
        aiohttp.ClientPayloadError("private-stream"),
        asyncio.CancelledError(),
    ):
        response = Response(chunks=[b'{"data":', error])
        client, _ = transport(response)
        expected = (
            asyncio.CancelledError
            if isinstance(error, asyncio.CancelledError)
            else OriginError
        )
        with pytest.raises(expected):
            asyncio.run(client.request("auth/profile", token="x"))
        assert response.closed


@pytest.mark.parametrize(
    "body",
    [b"[]", b"null", b"not JSON", json.dumps({"data": 1, "x": float("nan")}).encode()],
)
def test_http_success_still_needs_valid_json_object(body):
    response = Response(body=body)
    client, _ = transport(response)
    with pytest.raises(OriginError, match="^invalid_response$"):
        asyncio.run(client.request("auth/profile", token="x"))
    assert response.closed
