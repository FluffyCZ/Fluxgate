import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BackendConfig:
    name: str
    host: str
    port: int

@dataclass(frozen=True)
class RateLimitConfig:
    enabled: bool = True
    capacity: int = 10
    refill_rate: float = 2.0

@dataclass(frozen=True)
class ProxyConfig:
    host: str
    port: int
    strategy: str
    health_check_interval: int
    rate_limit: RateLimitConfig
    backends: tuple[BackendConfig, ...]

def load_config(path: str | Path = "config.toml") -> ProxyConfig:
    config_path = Path(path)
    with config_path.open("rb") as f:
        raw = tomllib.load(f)

    server = raw.get("server", {})
    balancer = raw.get("balancer", {})
    rl_raw = raw.get("rate_limit", {})
    backends_raw = raw.get("backends", [])

    if not backends_raw:
        raise ValueError("Configuration must have atleast one [[backends]].")

    backends = tuple(
        BackendConfig(
            name=b["name"],
            host=b["host"],
            port=int(b["port"]),
        )
        for b in backends_raw
    )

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
        rate_limit=rate_limit,
        backends=backends,
    )