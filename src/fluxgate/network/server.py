import asyncio
import logging
import math
import ssl
import uuid
from collections import defaultdict
from pathlib import Path

from fluxgate.balancer.circuit import CircuitBreaker
from fluxgate.balancer.health import HealthChecker
from fluxgate.balancer.router import PathRouter, RouteNotFoundError
from fluxgate.balancer.strategies import (
    BackendNode,
    BalancingStrategy,
    NoHealthyBackendsError,
    create_strategy,
)
from fluxgate.config import ProxyConfig
from fluxgate.http.parser import HttpParseError, read_http_request
from fluxgate.http.responses import build_error_response
from fluxgate.middleware.ratelimit import TokenBucketRateLimiter
from fluxgate.telemetry.logger import ProxyMetrics

logger = logging.getLogger(__name__)


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(8192):
            writer.write(data)
            await writer.drain()
    except (ConnectionResetError, BrokenPipeError, OSError):
        pass
    finally:
        if not writer.is_closing():
            writer.close()
        try:
            await writer.wait_closed()
        except (OSError, ConnectionResetError, BrokenPipeError):
            pass

class ProxyServer:
    def __init__(self, config: ProxyConfig, metrics: ProxyMetrics | None = None) -> None:
        self.config = config
        self.metrics = metrics
        self.backends = [
            BackendNode(
                config=b,
                circuit=CircuitBreaker(
                    failure_threshold=config.circuit_breaker_threshold,
                    recovery_timeout=config.circuit_breaker_recovery,
                ),
            )
            for b in config.backends
        ]
        self.router = PathRouter(config.routes)

        self.pools: dict[str, list[BackendNode]] = defaultdict(list)
        for node in self.backends:
            self.pools[node.config.pool].append(node)

        self.strategies: dict[str, BalancingStrategy] = {
            pool: create_strategy(config.strategy) for pool in self.pools
        }
        self.health_checker = HealthChecker(
            self.backends, interval=config.health_check_interval
        )
        self.rate_limiter = (
            TokenBucketRateLimiter(
                capacity=config.rate_limit.capacity,
                refill_rate=config.rate_limit.refill_rate,
            )
            if config.rate_limit.enabled
            else None
        )

    def _record(self, status_code: int) -> None:
        if self.metrics is not None:
            self.metrics.record_request(status_code)

    def _build_ssl_context(self) -> ssl.SSLContext | None:
        if not self.config.tls.enabled:
            return None

        cert_path = Path(self.config.tls.cert_file)
        key_path = Path(self.config.tls.key_file)
        if not cert_path.exists() or not key_path.exists():
            raise FileNotFoundError(
                f"TLS Certificate or key was not found: {cert_path}, {key_path}"
            )

        ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
        return ctx

    async def handle_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        peer = client_writer.get_extra_info("peername")
        client_ip = peer[0] if peer else "unknown"
        req_id = uuid.uuid4().hex[:12]
        proto = "https" if self.config.tls.enabled else "http"
        node: BackendNode | None = None

        try:
            # Reads L7 HTTP Request
            request = await read_http_request(client_reader)
            if request is None:
                return

            # Middleware: Rate Limit Checker
            if self.rate_limiter is not None:
                allowed, retry_after = self.rate_limiter.allow_request(client_ip)
                if not allowed:
                    retry_seconds = max(1, math.ceil(retry_after))
                    logger.warning(
                        "[%s] 429 Too Many Requests for %s (Try again in %ss)",
                        req_id,
                        client_ip,
                        retry_seconds,
                    )
                    self._record(429)
                    client_writer.write(
                        build_error_response(
                            429,
                            f"Rate limit exceeded. Please try again in {retry_seconds} seconds.",
                            request_id=req_id,
                            extra_headers={"Retry-After": str(retry_seconds)},
                        )
                    )
                    await client_writer.drain()
                    return

            # L7 Path Routing (selecting the pool and the option for rewritting the path)
            original_path = request.path
            pool_name, rewritten_path = self.router.resolve(original_path)
            request.path = rewritten_path

            pool_nodes = self.pools.get(pool_name)
            if not pool_nodes:
                raise NoHealthyBackendsError(f"Pool {pool_name} doesn't have any backends!")

            # L7 Header Injection (X-Forwarded-For, X-Forwarded-Proto, X-Request-ID)
            existing_xff = request.headers.get("X-Forwarded-For")
            request.headers["X-Forwarded-For"] = (
                f"{existing_xff}, {client_ip}" if existing_xff else client_ip
            )
            request.headers["X-Forwarded-Proto"] = proto
            request.headers["X-Request-ID"] = req_id
            request.headers["Connection"] = "close"

            route_info = (
                f"{original_path} ({rewritten_path})"
                if original_path != rewritten_path
                else original_path
            )

            # Upstream selection with Timeout, Automatic Retries, and Circuit Breaker
            attempted: set[str] = set()
            max_attempts = max(1, 1 + self.config.max_retries)
            backend_reader: asyncio.StreamReader | None = None
            backend_writer: asyncio.StreamWriter | None = None
            first_chunk: bytes = b""
            last_exc: Exception | None = None

            for attempt in range(1, max_attempts + 1):
                candidates = [
                    n for n in pool_nodes if n.is_available and n.config.name not in attempted
                ]
                if not candidates:
                    break

                node = self.strategies[pool_name].select(candidates)
                attempted.add(node.config.name)
                node.active_connections += 1
                backend = node.config

                logger.info(
                    "[%s] %s | %s %s -> [%s] %s (%s:%s) [attempt %d/%d]",
                    req_id,
                    client_ip,
                    request.method,
                    route_info,
                    pool_name,
                    backend.name,
                    backend.host,
                    backend.port,
                    attempt,
                    max_attempts,
                )

                try:
                    reader, writer = await asyncio.wait_for(
                        asyncio.open_connection(backend.host, backend.port),
                        timeout=self.config.upstream_timeout,
                    )
                    backend_reader, backend_writer = reader, writer
                    writer.write(request.to_bytes())
                    await asyncio.wait_for(
                        writer.drain(),
                        timeout=self.config.upstream_timeout,
                    )
                    first_chunk = await asyncio.wait_for(
                        reader.read(8192),
                        timeout=self.config.upstream_timeout,
                    )
                    node.circuit.record_success()
                    break
                except (TimeoutError, OSError) as exc:
                    last_exc = exc
                    node.circuit.record_failure()
                    node.active_connections -= 1

                    logger.warning(
                        "[%s] Upstream %s failed (%s), circuit=%s",
                        req_id,
                        backend.name,
                        type(exc).__name__,
                        node.circuit.state.value,
                    )

                    if backend_writer and not backend_writer.is_closing():
                        backend_writer.close()

                    node = None
                    backend_reader = None
                    backend_writer = None
            if backend_reader is None or backend_writer is None:
                if isinstance(last_exc, TimeoutError):
                    logger.error(
                        "[%s] 504 Gateway Timeout after %d attempt(s)",
                        req_id,
                        len(attempted),
                    )
                    self._record(504)
                    client_writer.write(
                        build_error_response(
                            504,
                            "Upstream backend server did not respond within the configured timeout.",
                            request_id=req_id,
                        )
                    )
                    await client_writer.drain()
                    return
                if not attempted:
                    raise NoHealthyBackendsError(f"No available backends in pool {pool_name!r}.")
                raise OSError(f"All {len(attempted)} upstream attempt(s) failed.") from last_exc

            # Send initial response chunk and pipe the remaining stream back to the client
            if first_chunk:
                client_writer.write(first_chunk)
                await client_writer.drain()

            await _pipe(backend_reader, client_writer)
            self._record(200)

        except HttpParseError as exc:
            logger.warning("[%s] 400 Bad Request from %s: %s", req_id, client_ip, exc)
            self._record(400)
            client_writer.write(
                build_error_response(
                    400,
                    "The incoming HTTP request could not be parsed by the proxy.",
                    request_id=req_id,
                )
            )
            await client_writer.drain()
        except RouteNotFoundError as exc:
            logger.warning("[%s] 404 Not Found: %s", req_id, exc)
            self._record(404)
            client_writer.write(
                build_error_response(
                    404,
                    "No upstream route matches the requested URL path.",
                    request_id=req_id,
                )
            )
            await client_writer.drain()
        except NoHealthyBackendsError as exc:
            logger.error("[%s] 503 Service Unavailable: %s", req_id, exc)
            self._record(503)
            client_writer.write(
                build_error_response(
                    503,
                    "All upstream servers in the target pool are currently offline.",
                    request_id=req_id,
                )
            )
            await client_writer.drain()
        except OSError as exc:
            logger.error("[%s] Backend unreachable: %s", req_id, exc)
            self._record(502)
            if node:
                node.healthy = False
            client_writer.write(
                build_error_response(
                    502,
                    "The upstream backend server closed the connection unexpectedly.",
                    request_id=req_id,
                )
            )
            await client_writer.drain()
        finally:
            if node:
                node.active_connections -= 1
            if not client_writer.is_closing():
                client_writer.close()
            try:
                await client_writer.wait_closed()
            except (OSError, ConnectionResetError, BrokenPipeError):
                pass

    async def serve_forever(self) -> None:
        ssl_ctx = self._build_ssl_context()
        server = await asyncio.start_server(
            self.handle_client,
            host=self.config.host,
            port=self.config.port,
            ssl=ssl_ctx,
        )
        addr = server.sockets[0].getsockname()
        scheme = "https" if ssl_ctx else "http"
        logger.info(
            "Fluxgate is listening on %s://%s:%s (strategy: %s)",
            scheme,
            addr[0],
            addr[1],
            self.config.strategy,
        )

        # Running the health checker in the background
        health_task = asyncio.create_task(self.health_checker.run_forever())
        try:
            async with server:
                await server.serve_forever()
        finally:
            health_task.cancel()