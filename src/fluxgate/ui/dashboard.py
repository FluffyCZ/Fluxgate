import asyncio
import time

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from fluxgate.network.server import ProxyServer
from fluxgate.telemetry.logger import PALETTE, ProxyMetrics


class LiveDashboard:
    def __init__(self, proxy: ProxyServer, metrics: ProxyMetrics) -> None:
        self.proxy = proxy
        self.metrics = metrics
        self.console = Console()

    def _build_header(self) -> Panel:
        uptime = int(time.monotonic() - self.metrics.start_time)
        mins, secs = divmod(uptime, 60)
        hrs, mins = divmod(mins, 60)

        grid = Table.grid(expand=True)
        grid.add_column(justify="left")
        grid.add_column(justify="center")
        grid.add_column(justify="right")

        scheme = "https 🔒" if self.proxy.config.tls.enabled else "http"
        title = Text("⚡ FLUXGATE L7 REVERSE PROXY", style=f"bold {PALETTE['mauve']}")
        endpoint = Text(
            f"{scheme}://{self.proxy.config.host}:{self.proxy.config.port}  •  Strategy: {self.proxy.config.strategy}",
            style=PALETTE["blue"],
        )
        uptime_txt = Text(f"Uptime: {hrs:02d}:{mins:02d}:{secs:02d}", style=PALETTE["teal"])

        grid.add_row(title, endpoint, uptime_txt)
        return Panel(grid, style=PALETTE["surface"], border_style=PALETTE["mauve"])

    def _build_stats(self) -> Panel:
        table = Table.grid(expand=True)
        for _ in range(5):
            table.add_column(justify="center", ratio=1)

        rps = self.metrics.get_rps()
        table.add_row(
            Text(f"TOTAL\n{self.metrics.total_requests}", style=f"bold {PALETTE['text']}"),
            Text(f"REQ / SEC\n{rps:.1f}", style=f"bold {PALETTE['blue']}"),
            Text(f"2xx OK\n{self.metrics.status_2xx}", style=f"bold {PALETTE['green']}"),
            Text(f"429 LIMITED\n{self.metrics.status_429}", style=f"bold {PALETTE['yellow']}"),
            Text(f"5xx ERRORS\n{self.metrics.status_5xx}", style=f"bold {PALETTE['red']}"),
        )
        return Panel(table, title="[bold]Traffic Metrics[/bold]", border_style=PALETTE['blue'])

    def _build_backends(self) -> Panel:
        table = Table(expand=True, box=None, header_style=f"bold {PALETTE['subtext']}")
        table.add_column("Backend")
        table.add_column("Pool")
        table.add_column("Address")
        table.add_column("Status")
        table.add_column("Active Conns", justify="right")

        for node in self.proxy.backends:
            status = (
                Text("● ONLINE", style=f"bold {PALETTE['green']}")
                if node.healthy
                else Text("✖ OFFLINE", style=f"bold {PALETTE['red']}")
            )
            table.add_row(
                Text(node.config.name, style=PALETTE["text"]),
                Text(node.config.pool, style=PALETTE["mauve"]),
                Text(f"{node.config.host}:{node.config.port}", style=PALETTE['subtext']),
                status,
                Text(str(node.active_connections), style=PALETTE["teal"]),
            )

        return Panel(table, title="[bold]Backend Pool[/bold]", border_style=PALETTE["teal"])

    def _build_logs(self) -> Panel:
        log_text = Text()
        if not self.metrics.recent_logs:
            log_text.append("Waiting for first request...", style=PALETTE["subtext"])
        else:
            for entry in self.metrics.recent_logs:
                log_text.append(f"{entry.timestamp} ", style=PALETTE['subtext'])
                log_text.append(f"{entry.level:<7} ", style=f"bold {entry.hex_color}")
                log_text.append(f"{entry.message}\n", style=PALETTE['text'])

        return Panel(log_text, title="[bold]Live Access & Health Log[/bold]", border_style=PALETTE["subtext"])

    def render(self) -> Layout:
        layout = Layout()
        layout.split_column(
            Layout(self._build_header(), size=3),
            Layout(self._build_stats(), size=5),
            Layout(self._build_backends(), size=len(self.proxy.backends) + 4),
            Layout(self._build_logs(), ratio=1),
        )

        return layout

    async def run_forever(self) -> None:
        with Live(self.render(), console=self.console, refresh_per_second=4, screen=True) as live:
            while True:
                live.update(self.render())
                await asyncio.sleep(0.25)