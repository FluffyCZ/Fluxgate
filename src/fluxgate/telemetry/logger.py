import logging
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar

# Color palette (Cattpuccin Moicha)
PALETTE = {
    "base": "#1e1e2e",
    "surface": "#313244",
    "text": "#cdd6f4",
    "subtext": "#a6adc8",
    "blue": "#89b4fa",
    "green": "#a6e3a1",
    "yellow": "#f9e2af",
    "red": "#f38ba8",
    "mauve": "#cba6f7",
    "teal": "#94e2d5",
}

def hex_to_ansi(hex_color: str, bold: bool = False) -> str:
    """Translates HEX code into 24-bit True Color ANSI sequence."""
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid HEX color format: {hex_color!r}")
    r, g, b = int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)
    prefix = "\x1b[1;" if bold else "\x1b["
    return f"{prefix}38;2;{r};{g};{b}m"


ANSI_RESET = "\x1b[0m"


@dataclass
class LogEntry:
    timestamp: str
    level: str
    message: str
    hex_color: str


@dataclass
class ProxyMetrics:
    """Connected state of metrics and logs between ProxyServer and Live Dashboard"""
    start_time: float = field(default_factory=time.monotonic)
    total_requests: int = 0
    status_2xx: int = 0
    status_429: int = 0
    status_5xx: int = 0
    status_counts: Counter[int] = field(default_factory=Counter)
    recent_logs: deque[LogEntry] = field(default_factory=lambda: deque(maxlen=14))
    _request_timestamps: deque[float] = field(default_factory=deque)

    def record_request(self, status_code: int) -> None:
        now = time.monotonic()
        self.total_requests += 1
        self.status_counts[status_code] += 1
        self._request_timestamps.append(now)

        if 200 <= status_code < 400:
            self.status_2xx += 1
        elif status_code == 429:
            self.status_429 += 1
        elif status_code >= 500:
            self.status_5xx += 1

    def get_rps(self) -> float:
        """Counts current count of requests/s in the last 5 seconds"""
        now = time.monotonic()
        cutoff = now - 5.0
        while self._request_timestamps and self._request_timestamps[0] < cutoff:
            self._request_timestamps.popleft()

        return len(self._request_timestamps) / 5.0


class HexStreamHandler(logging.Handler):
    """Custom log handler with True Color Hex colors and connecting to ProxyMetrics"""

    LEVEL_COLORS: ClassVar[dict[int, str]] = {
        logging.DEBUG: PALETTE["subtext"],
        logging.INFO: PALETTE["blue"],
        logging.WARNING: PALETTE["yellow"],
        logging.ERROR: PALETTE["red"],
        logging.CRITICAL: PALETTE["mauve"],
    }

    def __init__(self, metrics: ProxyMetrics, print_to_stdout: bool = True) -> None:
        super().__init__()
        self.metrics = metrics
        self.print_to_stdout = print_to_stdout

    def emit(self, record: logging.LogRecord) -> None:
        ts = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
        msg = record.getMessage()
        hex_color = self.LEVEL_COLORS.get(record.levelno, PALETTE["text"])

        # Save to buffer for Live Dashboard
        self.metrics.recent_logs.append(
            LogEntry(
                timestamp=ts,
                level=record.levelname,
                message=msg,
                hex_color=hex_color,
            )
        )

        # If the TUI dashboard is not running, print out colored line straight into the terminal
        if self.print_to_stdout:
            c_ts = hex_to_ansi(PALETTE["subtext"])
            c_lvl = hex_to_ansi(hex_color, bold=True)
            c_msg = hex_to_ansi(PALETTE["text"])
            line = f"{c_ts}{ts}{ANSI_RESET} | {c_lvl}{record.levelname:<7}{ANSI_RESET} | {c_msg}{msg}{ANSI_RESET}"
            print(line, flush=True)

def setup_logging(metrics: ProxyMetrics, headless: bool = False) -> None:
    """Root logger"""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    root.addHandler(HexStreamHandler(metrics=metrics, print_to_stdout=headless))