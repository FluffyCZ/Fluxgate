import asyncio

from fluxgate.http.models import HttpRequest

HEADER_END = b"\r\n\r\n"
MAX_HEADER_SIZE = 65536 # 64 KB rate limit

class HttpParseError(Exception):
    """Error while parsing incoming HTTP request"""

async def read_http_request(reader: asyncio.StreamReader) -> HttpRequest | None:
    buffer = bytearray()

    # Reads the header until \r\n\r\n
    while HEADER_END not in buffer:
        chunk = await reader.read(4096)
        if not chunk:
            if not buffer:
                return None # The client has closed the connection without any data
            raise HttpParseError("Unfull HTTP header before closing the connection.")

        buffer.extend(chunk)
        if len(buffer) > MAX_HEADER_SIZE:
            raise HttpParseError("HTTP Headers are bigger than the allowed max!")

    head_bytes, remaining = bytes(buffer).split(HEADER_END, maxsplit=1)
    lines = head_bytes.decode("latin-1").split("\r\n")

    # Parsing Request-Line (GET / HTTP/1.1)
    request_parts = lines[0].split(" ")
    if len(request_parts) != 3:
        raise HttpParseError(f"Unvalid HTTP line: {lines[0]!r}")

    method, path, version = request_parts

    # Parsing headers (Key: Value)
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" not in line:
            raise HttpParseError(f"Unvalid header: {line!r}")
        key, value = line.split(":", maxsplit=1)
        headers[key.strip()] = value.strip()

    # If Content-Length exists, reads the rest of the body request
    body = bytearray(remaining)
    content_length = int(headers.get("Content-Length", 0))
    while len(body) < content_length:
        to_read = content_length - len(body)
        chunk = await reader.read(min(4096, to_read))
        if not chunk:
            raise HttpParseError("Connection has been closed before reading the body request!")
        body.extend(chunk)

    return HttpRequest(
        method=method,
        path=path,
        version=version,
        headers=headers,
        body=bytes(body),
    )

