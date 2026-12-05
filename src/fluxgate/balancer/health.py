import asyncio
import logging

from fluxgate.balancer.strategies import BackendNode

logger = logging.getLogger(__name__)


class HealthChecker:
    def __init__(self, backends: list[BackendNode], interval: int = 5) -> None:
        self.backends: list[BackendNode] = backends
        self.interval: int = interval

    async def check_one(self, node: BackendNode) -> None:
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(node.config.host, node.config.port),
                timeout=1.5,
            )
            writer.close()
            await writer.wait_closed()

            if not node.healthy:
                node.healthy = True
                logger.info("HealthCheck: %s (%s:%s) is ONLINE again", node.config.name, node.config.host, node.config.port)
        except (OSError, TimeoutError):
            if node.healthy:
                node.healthy = False
                logger.warning("HealthCheck: %s (%s:%s) is OFFLINE -> Eliminating from rotation", node.config.name, node.config.host, node.config.port)

    async def run_forever(self) -> None:
        while True:
            await asyncio.gather(*(self.check_one(b) for b in self.backends))
            await asyncio.sleep(self.interval)