from __future__ import annotations
import time
import threading
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.text import Text


class Dashboard:
    def __init__(self, window_name: str, level_getter):
        self.window_name = window_name
        self.level_getter = level_getter
        self.console = Console()
        self.start_time = time.time()
        self._live: Live | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _render(self) -> Panel:
        elapsed = int(time.time() - self.start_time)
        mm, ss = divmod(elapsed, 60)
        hh, mm = divmod(mm, 60)
        t = f"{hh:02d}:{mm:02d}:{ss:02d}"
        lv = min(1.0, self.level_getter() * 5)
        bars = int(lv * 20)
        meter = "█" * bars + "░" * (20 - bars)
        body = Text.assemble(
            ("🔴 録音中  ", "bold red"),
            (f"{t}   ", "bold"),
            (f"[{meter}]  ", "green"),
            (f"対象: {self.window_name}", "dim"),
        )
        return Panel(body, title="議事録生成ツール", border_style="cyan")

    def start(self):
        self._live = Live(self._render(), refresh_per_second=4, console=self.console)
        self._live.start()

        def _loop():
            while not self._stop.is_set():
                try:
                    self._live.update(self._render())
                except Exception:
                    pass
                time.sleep(0.25)

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def print_utterance(self, ts: str, text: str):
        self.console.print(f"[dim][{ts}][/dim] {text}")

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        if self._live:
            self._live.stop()
