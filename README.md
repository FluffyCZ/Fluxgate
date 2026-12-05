# ⚡ Fluxgate

[![CI](https://github.com/FluffyCZ/Fluxgate/actions/workflows/ci.yml/badge.svg)](https://github.com/FluffyCZ/Fluxgate/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

A lightweight, asynchronous **L7 Reverse Proxy and Load Balancer** built in Python using `asyncio`. Designed with clean layered architecture, active health checking, token-bucket rate limiting, custom 24-bit True Color logging, and a live terminal dashboard.

<!-- Uncomment after saving your screenshot to docs/dashboard.png -->
<!-- ![Fluxgate Live Dashboard](docs/dashboard.png) -->

---

## Features

* **Asynchronous L7 HTTP Engine:** Non-blocking TCP/HTTP request parsing and bidirectional streaming powered by `asyncio` without heavy web frameworks.
* **Load Balancing Strategies:** Pluggable strategy pattern supporting `round_robin` and `least_connections`.
* **Active Health Checks:** Background probes automatically remove unreachable backends from the rotation and restore them once they recover.
* **Token Bucket Rate Limiting:** Per-IP burst and refill rate enforcement returning standard `429 Too Many Requests` responses with `Retry-After` headers.
* **Header Manipulation:** Automatically injects and appends client IP addresses via `X-Forwarded-For`.
* **Custom HEX Logger & Live TUI:** Built-in 24-bit ANSI True Color logger (Catppuccin Mocha palette) paired with a `rich`-powered real-time terminal dashboard (`--no-ui` flag available for headless logging).

---

## Architecture

Fluxgate separates network transport, protocol parsing, balancing logic, middleware, and telemetry into decoupled modules:

```text
                      ┌─────────────────────────┐
  Incoming HTTP ─────▶│   ProxyServer (asyncio) │
                      └────────────┬────────────┘
                                   │
                      ┌────────────▼────────────┐
                      │   L7 HTTP/1.1 Parser    │
                      └────────────┬────────────┘
                                   │
                      ┌────────────▼────────────┐
                      │ TokenBucketRateLimiter  │──▶ 429 Too Many Requests
                      └────────────┬────────────┘
                                   │
                      ┌────────────▼────────────┐     ┌──────────────────┐
                      │   BalancingStrategy     │◀────│  HealthChecker   │
                      └────────────┬────────────┘     └──────────────────┘
                                   │
               ┌───────────────────┼───────────────────┐
               ▼                                       ▼
      ┌─────────────────┐                     ┌─────────────────┐
      │   Backend #1    │                     │   Backend #2    │
      └─────────────────┘                     └─────────────────┘
```

### Project Layout

```text
fluxgate/
├── .github/workflows/ci.yml    # Automated Ruff linting & pytest pipeline
├── config.toml                 # Server, balancer, rate-limit, and backend definitions
├── pyproject.toml              # Package metadata, entry points, and tool configuration
├── src/
│   └── fluxgate/
│       ├── main.py             # CLI entry point and event loop orchestration
│       ├── config.py           # Typed dataclass configuration loader (tomllib)
│       ├── network/            # Asyncio TCP server and bidirectional stream piping
│       ├── http/               # HTTP/1.1 request models and stream parser
│       ├── balancer/           # RoundRobin / LeastConnections strategies & health probes
│       ├── middleware/         # Per-IP Token Bucket rate limiter
│       ├── telemetry/          # Custom 24-bit HEX ANSI log handler & live metrics store
│       └── ui/                 # Real-time Rich terminal dashboard
└── tests/                      # Unit tests for HTTP parser, balancer, and rate limiter
```

---

## Quick Start

### 1. Installation

Clone the repository and install the package in editable mode inside a virtual environment:

```bash
git clone [https://github.com/FluffyCZ/fluxgate.git](https://github.com/FluffyCZ/fluxgate.git)
cd fluxgate

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Configuration (`config.toml`)

```toml
[server]
host = "127.0.0.1"
port = 8080

[balancer]
strategy = "round_robin" # "round_robin" or "least_connections"
health_check_interval = 5

[rate_limit]
enabled = true
capacity = 5
refill_rate = 1.0

[[backends]]
name = "backend-1"
host = "127.0.0.1"
port = 8001

[[backends]]
name = "backend-2"
host = "127.0.0.1"
port = 8002
```

### 3. Running Locally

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

---

## Testing & Linting

```bash
pytest
ruff check .
```