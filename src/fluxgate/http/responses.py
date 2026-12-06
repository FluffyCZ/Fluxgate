from http import HTTPStatus

_ERROR_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{code} {title} — Fluxgate</title>
  <style>
    body {{
      margin: 0;
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #1e1e2e;
      color: #cdd6f4;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }}
    .card {{
      max-width: 520px;
      padding: 2rem 2.5rem;
      background: #181825;
      border: 1px solid #313244;
      border-top: 4px solid #f38ba8;
      border-radius: 10px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.4);
    }}
    .code {{
      font-size: 2.5rem;
      font-weight: 700;
      color: #f38ba8;
      margin: 0 0 0.25rem 0;
    }}
    h1 {{
      font-size: 1.25rem;
      margin: 0 0 1rem 0;
      color: #cba6f7;
    }}
    p {{
      color: #a6adc8;
      line-height: 1.5;
      margin: 0 0 1.5rem 0;
    }}
    .meta {{
      padding-top: 1rem;
      border-top: 1px solid #313244;
      font-size: 0.85rem;
      color: #6c7086;
      display: flex;
      justify-content: space-between;
    }}
    .req-id {{ color: #89b4fa; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="code">{code}</div>
    <h1>{title}</h1>
    <p>{description}</p>
    <div class="meta">
      <span>⚡ Fluxgate L7 Proxy</span>
      <span>Request ID: <span class="req-id">{request_id}</span></span>
    </div>
  </div>
</body>
</html>"""


def build_error_response(
    status_code: int,
    description: str,
    request_id: str,
    extra_headers: dict[str, str] | None = None
) -> bytes:
    try:
        phrase = HTTPStatus(status_code).phrase
    except ValueError:
        phrase = "Error"

    html_body = _ERROR_TEMPLATE.format(
        code=status_code,
        title=phrase,
        description=description,
        request_id=request_id,
    ).encode("utf-8")

    headers = {
        "Content-Type": "text/html; charset=utf-8",
        "Content-Length": str(len(html_body)),
        "X-Request-ID": request_id,
        "Connection": "close",
    }
    if extra_headers:
        headers.update(extra_headers)

    header_lines = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
    head = f"HTTP/1.1 {status_code} {phrase}\r\n{header_lines}\r\n".encode("latin-1")
    return head + html_body