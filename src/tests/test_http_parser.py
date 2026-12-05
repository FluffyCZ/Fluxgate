import asyncio

import pytest

from fluxgate.http.parser import HttpParseError, read_http_request


def make_stream(raw_bytes: bytes) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    reader.feed_data(raw_bytes)
    reader.feed_eof()
    return reader

async def test_parse_simple_get_request():
    raw = b"GET /api/status HTTP/1.1\r\nHost: localhost:8080\r\nUser-Agent: pytest\r\n\r\n"
    req = await read_http_request(make_stream(raw))

    assert req is not None
    assert req.method == "GET"
    assert req.path == "/api/status"
    assert req.version == "HTTP/1.1"
    assert req.headers["Host"] == "localhost:8080"
    assert req.body == b""

async def test_parse_post_with_body():
    body = b'{"hello": "world"}'
    raw = (
        f"POST /submit HTTP/1.1\r\n"
        f"Host: localhost\r\n"
        f"Content-Length: {len(body)}\r\n\r\n"
    ).encode("latin-1") + body

    req = await read_http_request(make_stream(raw))

    assert req is not None
    assert req.method == "POST"
    assert req.body == body

async def test_invalid_request_line_raises():
    raw = b"INVALID_HEADER\r\n\r\n"
    with pytest.raises(HttpParseError):
        await read_http_request(make_stream(raw))