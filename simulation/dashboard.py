"""
Luna Bay Port - Live Simulation Dashboard
Terminal monitor menggunakan Rich library.
Update setiap detik, menampilkan semua aktivitas secara real-time.
"""
import threading
import time
from datetime import datetime
from collections import deque

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box
from rich.columns import Columns
from rich.align import Align

console = Console()

# Warna per operation type
OP_COLORS = {
    'GATE_IN':    'bright_green',
    'GATE_OUT':   'bright_red',
    'LOADING':    'bright_yellow',
    'DISCHARGING':'bright_cyan',
    'YARD_MOVE':  'bright_blue',
    'VESSEL':     'magenta',
    'IDLE':       'dim white',
    'VESSEL_MGR': 'magenta',
    'ERROR':      'bold red',
}

STATUS_ICONS = {
    'GATE_IN':    '⬇ ',
    'GATE_OUT':   '⬆ ',
    'LOADING':    '🚢',
    'DISCHARGING':'🏗 ',
    'YARD_MOVE':  '↔ ',
    'IDLE':       '💤',
    'VESSEL_MGR': '⚓',
    'ERROR':      '❌',
}


def _color(text: str, op: str) -> Text:
    t = Text(text)
    t.stylize(OP_COLORS.get(op, 'white'))
    return t


class SimulatorDashboard:
    """
    Dashboard terminal untuk memantau simulasi secara live.
    Dijalankan di thread terpisah, update setiap detik.
    """

    def __init__(self, state):
        self.state = state
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        """Jalankan dashboard dengan Rich Live."""
        with Live(
            self._build_layout(),
            console=console,
            refresh_per_second=1,
            screen=True
        ) as live:
            while not self._stop_event.is_set():
                live.update(self._build_layout())
                time.sleep(1)

    # ------------------------------------------------------------------ #
    # Layout builder
    # ------------------------------------------------------------------ #

    def _build_layout(self) -> Layout:
        layout = Layout()
        layout.split_column(
            Layout(name="header",   size=3),
            Layout(name="main",     ratio=1),
            Layout(name="events",   size=14),
            Layout(name="footer",   size=3),
        )

        layout["main"].split_row(
            Layout(name="stats",    ratio=2),
            Layout(name="workers",  ratio=3),
            Layout(name="vessels",  ratio=2),
        )

        layout["header"].update(self._header())
        layout["stats"].update(self._stats_panel())
        layout["workers"].update(self._workers_panel())
        layout["vessels"].update(self._vessels_panel())
        layout["events"].update(self._events_panel())
        layout["footer"].update(self._footer())

        return layout

    # ------------------------------------------------------------------ #
    # Panel builders
    # ------------------------------------------------------------------ #

    def _header(self) -> Panel:
        now = datetime.now().strftime('%Y-%m-%d  %H:%M:%S')
        elapsed = self.state.elapsed_str()
        title = Text(justify="center")
        title.append("⚓  LUNA BAY PORT  —  LIVE SIMULATION MONITOR  ⚓", style="bold bright_white on blue")
        subtitle = Text(f"  {now}    Uptime: {elapsed}  ", justify="center", style="dim")
        return Panel(Align.center(title), style="blue")

    def _stats_panel(self) -> Panel:
        s = self.state.stats
        # Baca dari snapshot yang di-push oleh StatsRefresherWorker (bukan query DB)
        in_yard = self.state.get_in_yard_count()
        total_events = sum(s.values())

        table = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        table.add_column("Metric", style="dim", width=20)
        table.add_column("Value",  style="bold", justify="right", width=7)

        table.add_row("GATE IN  (hari ini)",     Text(str(s.get('gate_in_today', 0)),     style="bright_green"))
        table.add_row("DISCHARGING (hari ini)",  Text(str(s.get('discharging_today', 0)), style="bright_cyan"))
        table.add_row("LOADING  (hari ini)",     Text(str(s.get('loading_today', 0)),     style="bright_yellow"))
        table.add_row("GATE OUT (hari ini)",     Text(str(s.get('gate_out_today', 0)),    style="bright_red"))
        table.add_row("YARD MOVE (hari ini)",    Text(str(s.get('yard_move_today', 0)),   style="bright_blue"))
        table.add_row("─" * 20, "─" * 7)
        table.add_row("TOTAL EVENTS",            Text(str(total_events),  style="bold white"))
        table.add_row("IN YARD (sekarang)",      Text(str(in_yard),       style="bold cyan"))
        table.add_row("ERROR (hari ini)",        Text(str(self.state.get_error_count()), style="bold red"))

        return Panel(table, title="[bold]📊 STATISTIK[/bold]", border_style="cyan", padding=(0, 1))

    def _workers_panel(self) -> Panel:
        table = Table(box=box.SIMPLE_HEAD, show_header=True, padding=(0, 1))
        table.add_column("Worker",      style="bold",       width=22)
        table.add_column("User",        style="dim",        width=12)
        table.add_column("Status",      width=14)
        table.add_column("Detail",      style="dim",        width=28)

        workers = self.state.get_worker_statuses()
        for w in workers:
            op = w.get('status', 'IDLE')
            icon = STATUS_ICONS.get(op, ' ')
            color = OP_COLORS.get(op, 'white')
            status_text = Text(f"{icon} {op}", style=color)
            table.add_row(
                w.get('worker', ''),
                w.get('user', ''),
                status_text,
                w.get('detail', '')[:28]
            )

        return Panel(table, title="[bold]👷 ACTIVE WORKERS[/bold]", border_style="yellow", padding=(0, 1))

    def _vessels_panel(self) -> Panel:
        table = Table(box=box.SIMPLE, show_header=True, padding=(0, 1))
        table.add_column("Vessel",  style="bold",    width=20)
        table.add_column("Status",  width=10)
        table.add_column("Lo",      justify="right", width=4)
        table.add_column("Di",      justify="right", width=4)

        vessel_colors = {
            'BERTHING':  'bright_yellow',
            'ARRIVED':   'bright_green',
            'SCHEDULED': 'white',
            'DEPARTED':  'dim',
        }

        # Baca dari snapshot state — tidak query DB dari sini
        vessels = self.state.get_vessel_snapshots()

        for v in vessels:
            status = v.get('status', '')
            color  = vessel_colors.get(status, 'white')
            table.add_row(
                v.get('name', '')[:20],
                Text(status, style=color),
                str(v.get('load', 0)),
                str(v.get('disc', 0)),
            )

        if not vessels:
            table.add_row("Memuat...", Text("─", style="dim"), "─", "─")

        return Panel(table, title="[bold]🚢 VESSEL STATUS[/bold]", border_style="magenta", padding=(0, 1))

    def _events_panel(self) -> Panel:
        events = self.state.get_recent_events(20)
        table = Table(box=None, show_header=False, padding=(0, 0))
        table.add_column("Time",   style="dim",    width=10)
        table.add_column("Event",  style="white",  width=80)

        for ts, msg in reversed(events):
            time_str = ts.strftime('%H:%M:%S')
            # Deteksi tipe operasi dari pesan untuk pewarnaan
            op = 'IDLE'
            upper = msg.upper()
            if 'GATE_IN' in upper or 'GATE IN' in upper:
                op = 'GATE_IN'
            elif 'GATE_OUT' in upper or 'GATE OUT' in upper:
                op = 'GATE_OUT'
            elif 'LOADING' in upper:
                op = 'LOADING'
            elif 'DISCHARG' in upper:
                op = 'DISCHARGING'
            elif 'YARD_MOV' in upper or 'YARD MOV' in upper:
                op = 'YARD_MOVE'
            elif 'VESSEL' in upper:
                op = 'VESSEL'
            elif 'ERROR' in upper or 'GAGAL' in upper or 'PENUH' in upper:
                op = 'ERROR'

            event_text = Text(msg[:80], style=OP_COLORS.get(op, 'white'))
            table.add_row(time_str, event_text)

        return Panel(table, title="[bold]📋 RECENT EVENTS (live)[/bold]", border_style="green", padding=(0, 1))

    def _footer(self) -> Panel:
        last_err = self.state.get_last_error_msg()
        err_count = self.state.get_error_count()
        status_text = Text()
        status_text.append("  Tekan ", style="dim")
        status_text.append("Ctrl+C", style="bold yellow")
        status_text.append(" untuk menghentikan simulator  |  ", style="dim")
        status_text.append(f"Errors hari ini: {err_count}", style="bold red" if err_count > 0 else "dim")
        if last_err:
            status_text.append(f"  |  Last error: {last_err[:50]}", style="red")
        return Panel(status_text, style="dim blue")


