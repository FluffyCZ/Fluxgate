import asyncio
import logging
import math
from collections import defaultdict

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
from fluxgate.middleware.ratelimit import TokenBucketRateLimiter
from fluxgate.telemetry.logger import ProxyMetrics

logger = logging.getLogger(__name__)

async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(8192):
            writer.write(data)
            await writer.drain()
    except (ConnectionResetError, BrokenPipeError):
        pass
    finally:
        if not writer.is_closing():
            writer.close()
            await writer.wait_closed()

class ProxyServer:
    def __init__(self, config: ProxyConfig, metrics: ProxyMetrics | None = None) -> None:
        self.config = config
        self.metrics = metrics
        self.backends = [BackendNode(config=b) for b in config.backends]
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

    async def handle_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        peer = client_writer.get_extra_info("peername")
        client_ip = peer[0] if peer else "unknown"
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
                        "429 Too Many Requests for %s (Try again in %ss)",
                        client_ip,
                        retry_seconds,
                    )
                    self._record(429)
                    response = (
                        f"HTTP/1.1 429 Too Many Requests\r\n"
                        f"Retry-After: {retry_seconds}\r\n"
                        f"Content-Length: 17\r\n"
                        f"Connection: close\r\n\r\n"
                        f"Too Many Requests"
                    ).encode("latin-1")
                    client_writer.write(response)
                    await client_writer.drain()
                    return

            # L7 Path Routing (selecting the pool and the option for rewritting the path)
            original_path = request.path
            pool_name, rewritten_path = self.router.resolve(original_path)
            request.path = rewritten_path

            pool_nodes = self.pools.get(pool_name)
            if not pool_nodes:
                raise NoHealthyBackendsError(f"Pool {pool_name} doesn't have any backends!")

            # Choosing healthy backends depending on the chosen strategy
            node = self.strategies[pool_name].select(pool_nodes)
            node.active_connections += 1
            backend = node.config

            # Editing the header (L7 manipulation)
            existing_xff = request.headers.get("X-Forwarded-For")
            request.headers["X-Forwarded-For"] = (
                f"{existing_xff}, {client_ip}" if existing_xff else client_ip
            )
            request.headers["Connection"] = "close"

            route_info = (
                f"{original_path} ({rewritten_path})"
                if original_path != rewritten_path
                else original_path
            )

            logger.info(
                "%s | %s %s -> [%s] %s (%s:%s)",
                client_ip,
                request.method,
                route_info,
                pool_name,
                backend.name,
                backend.host,
                backend.port,
            )

            # Connect to the backend and send edited request
            backend_reader, backend_writer = await asyncio.open_connection(
                backend.host, backend.port
            )
            backend_writer.write(request.to_bytes())
            await backend_writer.drain()

            # Sending the feed from backend back to the client
            await _pipe(backend_reader, client_writer)
            self._record(200)

        except HttpParseError as exc:
            logger.warning("Unvalid HTTP request from %s: %s", client_ip, exc)
            self._record(400)
            client_writer.write(b"HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n")
            await client_writer.drain()
        except RouteNotFoundError as exc:
            logger.warning("404 Not Found: %s", exc)
            self._record(404)
            client_writer.write(b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n")
            await client_writer.drain()
        except NoHealthyBackendsError as exc:
            logger.error("503 Service Unavailable: %s", exc)
            self._record(503)
            client_writer.write(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\n")
            await client_writer.drain()
        except OSError as exc:
            logger.error("Backend unreachable: %s", exc)
            self._record(502)
            if node:
                node.healthy = False # Immediately selects the node as dead without waiting for another tick
            client_writer.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n")
            await client_writer.drain()
        finally:
            if node:
                node.active_connections -= 1
            if not client_writer.is_closing():
                client_writer.close()
                await client_writer.wait_closed()

    async def serve_forever(self) -> None:
        server = await asyncio.start_server(
            self.handle_client,
            host=self.config.host,
            port=self.config.port,
        )
        addr = server.sockets[0].getsockname()
        logger.info(
            "Fluxgate is listening on %s:%s (strategy: %s)",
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