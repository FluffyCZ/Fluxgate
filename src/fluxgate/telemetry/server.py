import asyncio
import logging
from typing import TYPE_CHECKING

from fluxgate.telemetry.dashboard_web import render_dashboard_html, render_stats_json
from fluxgate.telemetry.prometheus import render_prometheus_metrics

if TYPE_CHECKING:
    from fluxgate.network.server import ProxyServer
    from fluxgate.telemetry.logger import ProxyMetrics


logger = logging.getLogger(__name__)


def _http_response(status: str, content_type: str, body: bytes) -> bytes:
    header = (
        f"HTTP/1.1 {status}\r\n"
        f"Content-Type: {content_type}\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Cache-Control: no-store\r\n"
        "Connection: close\r\n\r\n"
    ).encode("latin-1")
    return header + body

class MetricsServer:
    def __init__(
        self,
        host: str,
        port: int,
        proxy: "ProxyServer",
        metrics: "ProxyMetrics",
    ) -> None:
        self.host = host
        self.port = port
        self.proxy = proxy
        self.metrics = metrics

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=5.0)
            if not line:
                return

            parts = line.decode("latin-1").strip().split()
            method = parts[0] if len(parts) >= 1 else ""
            path = parts[1] if len(parts) >= 2 else ""

            if method == "GET" and path == "/":
                payload = render_dashboard_html().encode("utf-8")
                writer.write(_http_response("200 OK", "text/html; charset=utf-8", payload))
            elif method == "GET" and path == "/api/stats":
                payload = render_stats_json(self.proxy, self.metrics).encode("utf-8")
                writer.write(_http_response("200 OK", "application/json; charset=utf-8", payload))
            elif method == "GET" and path == "/metrics":
                payload = render_prometheus_metrics(self.proxy, self.metrics).encode("utf-8")
                writer.write(
                    _http_response("200 OK", "text/plain; version=0.0.4; charset=utf-8", payload)
                )
            elif method == "GET" and path == "/healthz":
                writer.write(_http_response("200 OK", "text/plain; charset=utf-8", b"ok"))
            else:
                writer.write(_http_response("404 Not Found", "text/plain; charset=utf-8", b"Not Found"))

            await writer.drain()
        except (TimeoutError, OSError):
            pass
        finally:
            if not writer.is_closing():
                writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def serve_forever(self) -> None:
        server = await asyncio.start_server(self._handle_client, host=self.host, port=self.port)
        logger.info(
            "Telemetry UI listening on http://%s:%s/ (Prometheus: /metrics)",
            self.host,
            self.port,
        )
        async with server:
            await server.serve_forever()