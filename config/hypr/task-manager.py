#!/usr/bin/env python3
"""Small keyboard-driven Linux task manager. Samples procfs only while open."""
import curses
from dataclasses import dataclass
import os
from pathlib import Path
import signal
import time

PROC = Path("/proc")
HZ = os.sysconf("SC_CLK_TCK")
PAGE = os.sysconf("SC_PAGE_SIZE")
MIB = 1024 ** 2


@dataclass
class Task:
    pid: int
    start: int
    name: str
    ticks: int
    rss: int
    cpu: float = 0

    @property
    def key(self):
        return self.pid, self.start


def read_task(directory):
    line = (directory / "stat").read_bytes()
    title, fields = line.rsplit(b") ", 1)
    name = title.split(b"(", 1)[1].decode(errors="replace")
    name = "".join(c if c.isprintable() else "?" for c in name)
    parts = fields.split()
    return Task(int(directory.name), int(parts[19]), name, int(parts[11]) + int(parts[12]),
                max(0, int(parts[21])) * PAGE)


def machine():
    with (PROC / "stat").open() as f:
        ticks = list(map(int, f.readline().split()[1:9]))
    mem = {}
    for line in (PROC / "meminfo").read_text().splitlines():
        key, values = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable"):
            mem[key] = int(values.split()[0]) * 1024
    return (sum(ticks), sum(ticks[3:5])), mem


def sample(previous, elapsed):
    tasks = {}
    for path in PROC.iterdir():
        if not path.name.isdecimal():
            continue
        try:
            task = read_task(path)
        except (OSError, ValueError, IndexError):
            continue
        old = previous.get(task.key)
        if old and elapsed > 0:
            task.cpu = max(0, task.ticks - old.ticks) * 100 / (HZ * elapsed)
        tasks[task.key] = task
    return tasks


def end_task(task):
    path = PROC / str(task.pid)
    if task.pid in (1, os.getpid(), os.getppid()):
        raise ValueError("This process is needed for the session.")
    # Pin the selected process before checking its identity and sending TERM.
    with os.fdopen(os.pidfd_open(task.pid), "rb", buffering=0) as handle:
        if read_task(path).key != task.key:
            raise ValueError("The selected process has exited.")
        if path.stat().st_uid != os.getuid():
            raise ValueError("You can end only your own processes.")
        signal.pidfd_send_signal(handle.fileno(), signal.SIGTERM)


def run(screen):
    curses.set_escdelay(35)
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    accent = curses.A_BOLD
    if curses.has_colors():
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLUE, -1)
        accent = curses.color_pair(1) | curses.A_BOLD
    tasks, prior, sampled = {}, None, 0.0
    selected, query, sorting = None, "", "CPU"
    editing, pending, message = False, None, ""
    while True:
        now = time.monotonic()
        if now - sampled >= 2 or not tasks:
            tasks = sample(tasks, now - sampled)
            cpu, mem = machine()
            busy = "…"
            if prior and cpu[0] > prior[0]:
                busy = f"{100 * (1 - (cpu[1] - prior[1]) / (cpu[0] - prior[0])):.0f}%"
            prior, sampled = cpu, now
        rows = sorted((p for p in tasks.values() if query.casefold() in p.name.casefold() or query == str(p.pid)),
                      key=lambda p: (-p.cpu, -p.rss, p.pid) if sorting == "CPU" else (-p.rss, -p.cpu, p.pid))
        index = next((i for i, p in enumerate(rows) if p.key == selected), 0)
        height, width = screen.getmaxyx()
        screen.erase()

        def line(y, text, style=0):
            if 0 <= y < height and width > 2:
                screen.addnstr(y, 1, text, width - 2, style)

        total = mem["MemTotal"]
        used = (total - mem["MemAvailable"]) / (1024 * MIB)
        line(0, "Task Manager", accent)
        line(1, f"CPU {busy}    RAM {used:.1f} / {total / (1024 * MIB):.1f} GiB    {len(tasks)} processes")
        if query or editing:
            line(2, "Find  " + query + ("_" if editing else ""), accent)
        else:
            line(2, "Sorted by " + sorting)
        line(4, f"{'PID':>7}  {'CPU %':>7}  {'RAM MiB':>8}  Process", accent)
        count = max(0, height - 8)
        first = max(0, min(index - count // 2, len(rows) - count))
        for y, p in enumerate(rows[first:first + count], 5):
            line(y, f"{p.pid:7}  {p.cpu:7.1f}  {p.rss / MIB:8.1f}  {p.name}", curses.A_REVERSE if p.key == rows[index].key else 0)
        if not rows:
            line(5, "No matching processes")
        if pending:
            line(height - 2, f"End {pending.name} (PID {pending.pid})?  y to confirm", accent)
            line(height - 1, "Any other key cancels")
        else:
            line(height - 2, message, accent)
            line(height - 1, "↑↓ Select  c CPU  m RAM  / Find  e End  q Quit")
        screen.refresh()
        screen.timeout(max(1, int((sampled + 2 - time.monotonic()) * 1000)))
        try:
            key = screen.get_wch()
        except curses.error:
            continue
        if key == curses.KEY_RESIZE:
            continue
        if pending:
            if key == "y":
                try:
                    end_task(pending)
                    message = f"Requested that {pending.name} exit."
                except (OSError, ValueError) as e:
                    message = str(e)
            else:
                message = "Cancelled."
            pending = None
        elif editing:
            if key in ("\n", "\r", curses.KEY_ENTER):
                editing = False
            elif key == "\x1b":
                query, editing = "", False
            elif key in (curses.KEY_BACKSPACE, "\x08", "\x7f"):
                query = query[:-1]
            elif isinstance(key, str) and key.isprintable():
                query += key
        elif key in ("q", "\x1b"):
            return
        elif key == "/":
            editing, message, selected = True, "", None
        elif key in ("c", "m"):
            sorting, selected = ("CPU" if key == "c" else "RAM"), None
        elif key in (curses.KEY_UP, curses.KEY_DOWN, "j", "k") and rows:
            step = 1 if key in (curses.KEY_DOWN, "j") else -1
            selected = rows[max(0, min(len(rows) - 1, index + step))].key
        elif key == "e" and rows:
            pending = rows[index]


if __name__ == "__main__":
    curses.wrapper(run)
