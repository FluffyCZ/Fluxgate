from dataclasses import dataclass, field


@dataclass
class HttpRequest:
    method: str
    path: str
    version: str
    headers: dict[str, str,] = field(default_factory=dict)
    body: bytes = b""

    def to_bytes(self) -> bytes:
        request_line = f"{self.method} {self.path} {self.version}\r\n"
        header_lines = "".join(f"{k}: {v}\r\n" for k, v in self.headers.items())
        raw_head = (request_line + header_lines + "\r\n").encode("latin-1")
        return raw_head + self.body
    