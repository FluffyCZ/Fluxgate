import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fluxgate.network.server import ProxyServer
    from fluxgate.telemetry.logger import ProxyMetrics



def render_prometheus_metrics(proxy: "ProxyServer", metrics: "ProxyMetrics") -> str:
    uptime = max(0.0, time.monotonic() - metrics.start_time)
    total_requests = sum(metrics.status_counts.values())

    lines: list[str] = [
        "# HELP fluxgate_uptime_seconds Total uptime of the Fluxgate proxy in seconds.",
        "# TYPE fluxgate_uptime_seconds gauge",
        f"fluxgate_uptime_seconds {uptime:.2f}",
        "",
        "# HELP fluxgate_requests_total Total number of HTTP requests processed.",
        "# TYPE fluxgate_requests_total counter",
        f"fluxgate_requests_total {total_requests}",
        "",
        "# HELP fluxgate_responses_total HTTP responses grouped by status code.",
        "# TYPE fluxgate_responses_total counter",
    ]

    for status_code, count in sorted(metrics.status_counts.items()):
        lines.append(f'fluxgate_responses_total{{code="{status_code}"}} {count}')

    lines.extend(
        [
            "",
            "# HELP fluxgate_backend_up Health status of upstream backend nodes (1 = online, 0 = offline).",
            "# TYPE fluxgate_backend_up gauge",
        ]
    )
    for node in proxy.backends:
        val = 1 if node.healthy else 0
        lines.append(
            f'fluxgate_backend_up{{backend="{node.config.name}",pool="{node.config.pool}"}} {val}'
        )

    lines.extend(
        [
            "",
            "# HELP fluxgate_backend_activate_connections Current active connections per backend node.",
            "# TYPE fluxgate_backend_activate_connections gauge",
        ]
    )
    for node in proxy.backends:
        lines.append(
            f'fluxgate_backend_active_connections{{backend="{node.config.name}",pool="{node.config.pool}"}} {node.active_connections}'
        )

    return "\n".join(lines) + "\n"