# ⚡ Fluxgate

[![CI](https://github.com/FluffyCZ/Fluxgate/actions/workflows/ci.yml/badge.svg)](https://github.com/FluffyCZ/Fluxgate/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

A lightweight, asynchronous **L7 Reverse Proxy and Load Balancer** built in Python using `asyncio`. Designed with clean layered architecture, TLS/HTTPS termination, path-based pool routing, active health checking, upstream timeouts with automatic retries and circuit breaking, token-bucket rate limiting, request tracing, Prometheus metrics, a real-time web telemetry UI, and a live terminal dashboard.

---

## Features

- **Asynchronous L7 HTTP/HTTPS Engine:** Non-blocking TCP/TLS stream handling and bidirectional proxying powered by `asyncio` without heavy web frameworks.
- **TLS / HTTPS Termination:** Native `ssl.SSLContext` support to terminate encrypted HTTPS traffic at the edge and forward clean HTTP traffic upstream with `X-Forwarded-Proto`.
- **L7 Path-Based Routing & Rewriting:** Routes incoming traffic to dedicated backend pools using longest-prefix matching with optional path prefix stripping (`strip_prefix`).
- **Load Balancing Strategies:** Pluggable per-pool strategy pattern supporting `round_robin` and `least_connections`.
- **Resilience (Health Checks, Timeouts, Retries & Circuit Breaker):** Background probes remove unreachable backends from rotation, while per-node Circuit Breakers (`CLOSED`, `OPEN`, `HALF_OPEN`), configurable upstream timeouts, and automatic retries transparently fail over to healthy nodes.
- **Token Bucket Rate Limiting:** Per-IP burst and refill rate enforcement returning `429 Too Many Requests` responses with `Retry-After` headers.
- **Request Tracing & Custom Error Pages:** Generates a unique 12-character `X-Request-ID` per request across logs, upstream headers, and styled HTML error pages (`400`, `404`, `429`, `502`, `503`, `504`).
- **Prometheus Metrics & Web Telemetry Dashboard:** Dedicated internal telemetry server exposing OpenMetrics/Prometheus data (`/metrics`), JSON stats (`/api/stats`), and a real-time Catppuccin Mocha web dashboard (`/`) with live RPS charts.
- **Custom HEX Logger & Live TUI:** Built-in 24-bit ANSI True Color logger paired with a `rich`-powered real-time terminal dashboard (`--no-ui` flag available for headless logging).

---

## Architecture

Fluxgate separates network transport, TLS termination, protocol parsing, routing, balancing logic, middleware, and observability into decoupled modules:

```text
                           ┌─────────────────────────┐
  Incoming HTTP/HTTPS ────▶│   ProxyServer (asyncio) │
                           │    + TLS Termination    │
                           └────────────┬────────────┘
                                        │ (Injects X-Request-ID)
                           ┌────────────▼────────────┐
                           │   L7 HTTP/1.1 Parser    │
                           └────────────┬────────────┘
                                        │
                           ┌────────────▼────────────┐
                           │ TokenBucketRateLimiter  │──▶ 429 HTML Error Page
                           └────────────┬────────────┘
                                        │
                           ┌────────────▼────────────┐
                           │       PathRouter        │──▶ 404 HTML Error Page
                           │ (Longest-Prefix Match)  │
                           └────────────┬────────────┘
                                        │
                           ┌────────────▼────────────┐     ┌──────────────────┐
                           │   BalancingStrategy     │◀────│  HealthChecker   │
                           │ + Retries/CircuitBreaker│     └──────────────────┘
                           └────────────┬────────────┘
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                                       ▼
           ┌─────────────────┐                     ┌─────────────────┐
           │   Pool: "api"   │                     │   Pool: "web"   │
           └─────────────────┘                     └─────────────────┘
```

### Project Layout

```text
Fluxgate/
├── .github/workflows/ci.yml    # Automated Ruff linting & pytest pipeline
├── config.toml                 # Server, TLS, metrics, balancer, rate-limit, pool, and route definitions
├── pyproject.toml              # Package metadata, entry points, and tool configuration
├── src/
│   └── fluxgate/
│       ├── main.py             # CLI entry point, event loop exception handling, and orchestration
│       ├── config.py           # Typed dataclass configuration loader (tomllib)
│       ├── network/            # Asyncio TCP/TLS server, retry loop, and bidirectional stream piping
│       ├── http/               # HTTP/1.1 request parser and styled HTML error page builders
│       ├── balancer/           # PathRouter, balancing strategies, CircuitBreaker & health probes
│       ├── middleware/         # Per-IP Token Bucket rate limiter
│       ├── telemetry/          # 24-bit HEX logger, Prometheus exporter, Web UI & telemetry server
│       └── ui/                 # Real-time Rich terminal dashboard
└── tests/                      # Unit tests for parser, responses, router, balancer, circuit, rate limiter & metrics
```

---

## Quick Start

### 1. Installation

Clone the repository and install the package in editable mode inside a virtual environment:

```bash
git clone [https://github.com/FluffyCZ/Fluxgate.git](https://github.com/FluffyCZ/Fluxgate.git)
cd Fluxgate

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Local TLS Certificates (Optional)

To enable HTTPS termination locally, generate a development certificate using [`mkcert`](https://github.com/FiloSottile/mkcert) (trusted by browsers automatically) or OpenSSL:

```bash
mkdir certs
mkcert -install
mkcert -cert-file certs/cert.pem -key-file certs/key.pem localhost 127.0.0.1
```

*(Note: `certs/` is git-ignored so private keys are never committed.)*

### 3. Configuration (`config.toml`)

```toml
[server]
host = "127.0.0.1"
port = 8080

[tls]
enabled = true
cert_file = "certs/cert.pem"
key_file = "certs/key.pem"

[metrics]
enabled = true
host = "127.0.0.1"
port = 9090

[balancer]
strategy = "round_robin" # "round_robin" or "least_connections"
health_check_interval = 5
upstream_timeout = 5.0
max_retries = 2
circuit_breaker_threshold = 3
circuit_breaker_recovery = 15.0

[rate_limit]
enabled = true
capacity = 10
refill_rate = 2.0

[[backends]]
name = "api-1"
pool = "api"
host = "127.0.0.1"
port = 8001

[[backends]]
name = "web-1"
pool = "web"
host = "127.0.0.1"
port = 8002

[[routes]]
prefix = "/api"
pool = "api"
strip_prefix = true

[[routes]]
prefix = "/"
pool = "web"
strip_prefix = false
```

### 4. Running Locally

Start two sample backend servers in separate terminals:

```bash
python -m http.server 8001
python -m http.server 8002
```

Launch Fluxgate with the live terminal dashboard:

```bash
fluxgate
```

Or run in headless mode with raw 24-bit HEX ANSI logs:

```bash
fluxgate --no-ui
```

Once running:
- `https://127.0.0.1:8080/` routes to the `web` pool (`127.0.0.1:8002`).
- `https://127.0.0.1:8080/api/` strips `/api` and routes `/` to the `api` pool (`127.0.0.1:8001`).
- `http://127.0.0.1:9090/` opens the live Web Telemetry Dashboard.
- `http://127.0.0.1:9090/metrics` serves raw Prometheus metrics.

---

## Testing & Linting

```bash
pytest
ruff check .
```