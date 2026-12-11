"""The centered panels and keyboard controls from ArchHelix."""
import curses
from itertools import product
import json
from pathlib import Path
import subprocess
import textwrap
import unicodedata

from archhelix import Back, clean


def centered_line(value, width):
    """Keep wide SSIDs and labels inside their terminal row."""
    used = 0
    visible = []
    for char in clean(value):
        cells = 2 if unicodedata.east_asian_width(char) in ("F", "W") else 1
        if unicodedata.combining(char):
            cells = 0
        if used + cells > width:
            break
        visible.append(char)
        used += cells
    left = (width - used) // 2
    return " " * left + "".join(visible) + " " * (width - used - left)


def theme_colors():
    # RGB, fixed xterm-256 approximation, ANSI slot for the live console.
    data = json.loads(Path(__file__).with_name("palette.json").read_text())
    palette = []
    levels = [0, 95, 135, 175, 215, 255]
    indexed_colors = list(product(levels, repeat=3)) + [(v, v, v) for v in range(8, 239, 10)]
    for name, ansi in (("background", curses.COLOR_BLACK), ("accent", curses.COLOR_YELLOW),
                       ("foreground", curses.COLOR_WHITE), ("muted", curses.COLOR_CYAN)):
        rgb = int(data[name][1:], 16)
        triplet = rgb.to_bytes(3, "big")
        indexed = min(range(len(indexed_colors)), key=lambda i: sum(
            (a - b) ** 2 for a, b in zip(triplet, indexed_colors[i])))
        palette.append((rgb, indexed + 16, ansi))
    if curses.COLORS >= 1 << 24:
        return [rgb for rgb, _, _ in palette]

    mutable = curses.can_change_color() and curses.tigetstr("oc")
    slots = []
    for rgb, indexed, ansi in palette:
        slot = indexed if curses.COLORS >= 256 else ansi
        if mutable:
            # terminfo converts 0..1000 back to bytes using integer division.
            channels = [(byte * 1000 + 254) // 255 for byte in rgb.to_bytes(3, "big")]
            curses.init_color(slot, *channels)
        slots.append(slot)
    if not mutable and curses.COLORS < 256:
        slots[3] = curses.COLOR_WHITE
    return slots


class Screen:
    def __init__(self, window, preview):
        self.win = window
        self.brand = "G R E A K A R C H" + ("   /   PREVIEW" if preview else "")
        self.text = curses.A_NORMAL
        self.accent = curses.A_BOLD
        self.muted = curses.A_DIM
        self.focus = curses.A_REVERSE
        if curses.has_colors():
            curses.start_color()
            if curses.COLORS >= 8 and curses.COLOR_PAIRS >= 5:
                base, accent, text, muted = theme_colors()
                for number, (fg, bg) in enumerate(
                    [(text, base), (accent, base), (muted, base), (base, accent)], start=1
                ):
                    curses.init_pair(number, fg, bg)
                self.text, self.accent, self.muted, self.focus = map(curses.color_pair, range(1, 5))
        self.win.bkgd(" ", self.text)
        self.win.attrset(self.text)
        curses.set_escdelay(35)
        try:
            curses.curs_set(0)
        except curses.error:
            pass

    def panel(self, title, body, count, footer):
        while True:
            h, w = self.win.getmaxyx()
            width = min(w - 4, 82)
            lines = []
            for paragraph in body.splitlines():
                lines.extend(textwrap.wrap(clean(paragraph), max(1, width - 6)) or [""])
            visible = min(count, h - len(lines) - 9)
            if w >= 62 and h >= 19 and visible >= 1:
                break
            self.win.erase()
            self.win.addnstr(0, 0, "Enlarge the terminal to continue. Esc goes back.", max(0, w - 1))
            self.win.refresh()
            if self.win.get_wch() == "\x1b":
                raise Back()
        height = len(lines) + visible + 8
        self.win.erase()
        self.win.noutrefresh()
        box = self.win.derwin(height, width, (h - height) // 2, (w - width) // 2)
        box.bkgdset(" ", self.text)
        box.attrset(self.accent)
        box.box()
        box.attrset(self.text)
        for y, content, style in [(1, self.brand, self.accent), (3, title, self.accent),
                                  (height - 2, footer, self.muted)]:
            content = content[:width - 4]
            box.addstr(y, (width - len(content)) // 2, content, style)
        for y, line in enumerate(lines, 4):
            box.addstr(y, 2, centered_line(line, width - 4))
        return box, 5 + len(lines), visible

    def menu(self, title, body, options, *, start=0, checks=None):
        cursor = start
        chosen = set(checks or [])
        multi = checks is not None
        hint = "Up/Down  Move   Space  Toggle   Enter  Done   Esc  Back" if multi else "Up/Down  Move    Enter  Select    Esc  Back"
        while True:
            box, y, visible = self.panel(title, body, len(options), hint)
            first = max(0, min(cursor - visible // 2, len(options) - visible))
            width = box.getmaxyx()[1]
            for offset, label in enumerate(options[first:first + visible]):
                i = first + offset
                mark = ("[x] " if i in chosen else "[ ] ") if multi else ""
                style = self.focus if i == cursor else self.text
                if multi and i in chosen and i != cursor:
                    style = self.accent
                box.addstr(y + offset, 2, centered_line(mark + label, width - 4), style)
            if len(options) > visible:
                box.addstr(0, width - 13, f" {cursor + 1}/{len(options)} ")
            box.refresh()
            key = self.win.get_wch()
            if key in (curses.KEY_DOWN, "j"):
                cursor = (cursor + 1) % len(options)
            elif key in (curses.KEY_UP, "k"):
                cursor = (cursor - 1) % len(options)
            elif key == curses.KEY_NPAGE:
                cursor = min(len(options) - 1, cursor + visible)
            elif key == curses.KEY_PPAGE:
                cursor = max(0, cursor - visible)
            elif key == " " and multi:
                chosen.symmetric_difference_update({cursor})
            elif key in ("\n", "\r", curses.KEY_ENTER):
                return sorted(chosen) if multi else cursor
            elif key == "\x1b":
                raise Back()

    def field(self, title, body, default="", secret=False):
        value = default
        while True:
            box, y, _ = self.panel(title, body, 1, "Enter  Continue    Ctrl-U  Clear    Esc  Back")
            width = box.getmaxyx()[1] - 6
            shown = "*" * len(value) if secret else clean(value)
            box.addstr(y, 3, centered_line(shown[-(width - 1):] + "_", width), self.focus)
            box.refresh()
            key = self.win.get_wch()
            if key in ("\n", "\r", curses.KEY_ENTER):
                return value
            if key in ("\x7f", "\b", curses.KEY_BACKSPACE):
                value = value[:-1]
            elif key == "\x15":
                value = ""
            elif key == "\x1b":
                raise Back()
            elif isinstance(key, str) and key.isprintable() and len(value) < 255:
                value += key

    def notice(self, title, body):
        self.menu(title, body, ["Continue"])

    def status(self, title, body):
        box, _, _ = self.panel(title, body, 1, "Working...")
        box.refresh()

    def external(self, args):
        curses.def_prog_mode()
        curses.endwin()
        try:
            return subprocess.run(args).returncode
        finally:
            curses.reset_prog_mode()
            self.win.clear()
            self.win.refresh()
