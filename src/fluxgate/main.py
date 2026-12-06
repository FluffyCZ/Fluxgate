import argparse
import asyncio
import logging
import sys
import tomllib
from typing import Any

from fluxgate.config import load_config
from fluxgate.network.server import ProxyServer
from fluxgate.telemetry.logger import ProxyMetrics, setup_logging
from fluxgate.ui.dashboard import LiveDashboard

logger = logging.getLogger(__name__)



def _handle_loop_exception(loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
    message = context.get("message", "")

    if "_ProactorBasePipeTransport._call_connection_lost" in message:
        logger.debug("Ignored benign Windows Proactor socket close callback: %s", message)
        return

    exc = context.get("exception")
    if exc:
        logger.error("Asyncio event loop error: %s (%s)", message, exc)
    else:
        logger.error("Asyncio event loop error: %s", message)

async def _main_async(config_path: str, headless: bool) -> None:
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(_handle_loop_exception)
    
    metrics = ProxyMetrics()
    setup_logging(metrics=metrics, headless=headless)

    try:
        config = load_config(config_path)
    except (OSError, tomllib.TOMLDecodeError, KeyError, ValueError) as exc:
        logger.critical("Couldn't load config: %s", exc)
        sys.exit(1)

    proxy = ProxyServer(config, metrics=metrics)

    if headless:
        await proxy.serve_forever()
    else:
        dashboard = LiveDashboard(proxy=proxy, metrics=metrics)
        await asyncio.gather(
            proxy.serve_forever(),
            dashboard.run_forever(),
        )


def run() -> None:
    parser = argparse.ArgumentParser(description="Fluxgate L7 Reverse Proxy")
    parser.add_argument(
        "-c", "--config", default="config.toml", help="Path to the configuration file"
    )
    parser.add_argument(
        "--no-ui", action="store_true", help="Toggles off TUI dashboard and only prints out hex logs"
    )
    args = parser.parse_args()

    try:
        asyncio.run(_main_async(config_path=args.config, headless=args.no_ui))
    except KeyboardInterrupt:
        print("\nFluxgate closed.")


if __name__ == "__main__":
    run()