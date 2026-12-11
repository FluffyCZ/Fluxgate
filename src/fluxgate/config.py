import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TlsConfig:
    enabled: bool = False
    cert_file: str = "certs/cert.pem"
    key_file: str = "certs/key.pem"

@dataclass(frozen=True)
class BackendConfig:
    name: str
    host: str
    port: int
    pool: str = "default"

@dataclass(frozen=True)
class RouteConfig:
    prefix: str
    pool: str
    strip_prefix: bool = False

@dataclass(frozen=True)
class RateLimitConfig:
    enabled: bool = True
    capacity: int = 10
    refill_rate: float = 2.0

@dataclass(frozen=True)
class MetricsConfig:
    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 9090

@dataclass(frozen=True)
class ProxyConfig:
    host: str
    port: int
    strategy: str
    health_check_interval: int
    tls: TlsConfig
    metrics: MetricsConfig
    rate_limit: RateLimitConfig
    backends: tuple[BackendConfig, ...]
    routes: tuple[RouteConfig, ...]
    upstream_timeout: float = 5.0
    max_retries: int = 2
    circuit_breaker_threshold: int = 3
    circuit_breaker_recovery: float = 15.0

def load_config(path: str | Path = "config.toml") -> ProxyConfig:
    config_path = Path(path)
    with config_path.open("rb") as f:
        raw = tomllib.load(f)

    server = raw.get("server", {})
    tls_raw = raw.get("tls", {})
    metrics_raw = raw.get("metrics", {})
    balancer = raw.get("balancer", {})
    rl_raw = raw.get("rate_limit", {})
    backends_raw = raw.get("backends", [])
    routes_raw = raw.get("routes", [])

    if not backends_raw:
        raise ValueError("Configuration must have atleast one [[backends]].")

    tls = TlsConfig(
        enabled=bool(tls_raw.get("enabled", False)),
        cert_file=str(tls_raw.get("cert_file", "certs/cert.pem")),
        key_file=str(tls_raw.get("key_file", "certs/key.pem")),
    )

    metrics = MetricsConfig(
        enabled=bool(metrics_raw.get("enabled", True)),
        host=str(metrics_raw.get("host", "127.0.0.1")),
        port=int(metrics_raw.get("port", 9090)),
    )

    backends = tuple(
        BackendConfig(
            name=b["name"],
            host=b["host"],
            port=int(b["port"]),
            pool=b.get("pool", "default"),
        )
        for b in backends_raw
    )

    if routes_raw:
        routes = tuple(
            RouteConfig(
                prefix=r["prefix"],
                pool=r["pool"],
                strip_prefix=bool(r.get("strip_prefix", False))
            )
            for r in routes_raw
        )
    else:
        routes = (RouteConfig(prefix="/", pool="default", strip_prefix=False),)

    rate_limit = RateLimitConfig(
        enabled=bool(rl_raw.get("enabled", True)),
        capacity=int(rl_raw.get("capacity", 10)),
        refill_rate=float(rl_raw.get("refill_rate", 2.0)),
    )

    return ProxyConfig(
        host=server.get("host", "127.0.0.1"),
        port=int(server.get("port", 8080)),
        strategy=balancer.get("strategy", "round_robin"),
        health_check_interval=int(balancer.get("health_check_interval", 5)),
        upstream_timeout=float(balancer.get("upstream_timeout", 5.0)),
        max_retries=int(balancer.get("max_retries", 2)),
        circuit_breaker_threshold=int(balancer.get("circuit_breaker_threshold", 3)),
        circuit_breaker_recovery=float(balancer.get("circuit_breaker_recovery", 15.0)),
        tls=tls,
        metrics=metrics,
        rate_limit=rate_limit,
        backends=backends,
        routes=routes,
    )