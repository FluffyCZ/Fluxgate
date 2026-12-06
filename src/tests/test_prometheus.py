from fluxgate.config import (
    BackendConfig,
    MetricsConfig,
    ProxyConfig,
    RateLimitConfig,
    RouteConfig,
    TlsConfig,
)
from fluxgate.network.server import ProxyServer
from fluxgate.telemetry.logger import ProxyMetrics
from fluxgate.telemetry.prometheus import render_prometheus_metrics


def test_render_prometheus_metrics():
    config = ProxyConfig(
        host="127.0.0.1",
        port=8080,
        strategy="round_robin",
        health_check_interval=5,
        tls=TlsConfig(),
        metrics=MetricsConfig(),
        rate_limit=RateLimitConfig(enabled=False),
        backends=(BackendConfig(name="api-1", host="127.0.0.1", port=8001, pool="api"),),
        routes=(RouteConfig(prefix="/", pool="api"),),
    )
    metrics = ProxyMetrics()
    metrics.record_request(200)
    metrics.record_request(404)

    proxy = ProxyServer(config, metrics=metrics)
    output = render_prometheus_metrics(proxy, metrics)

    assert "fluxgate_requests_total 2" in output
    assert 'fluxgate_responses_total{code="200"} 1' in output
    assert 'fluxgate_responses_total{code="404"} 1' in output
    assert 'fluxgate_backend_up{backend="api-1",pool="api"} 1' in output
