import argparse
import asyncio
import logging
import sys
import tomllib

from fluxgate.config import load_config
from fluxgate.network.server import ProxyServer
from fluxgate.telemetry.logger import ProxyMetrics, setup_logging
from fluxgate.ui.dashboard import LiveDashboard

logger = logging.getLogger(__name__)


async def _main_async(config_path: str, headless: bool) -> None:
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