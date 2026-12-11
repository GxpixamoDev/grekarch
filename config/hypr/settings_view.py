"""Keyboard navigation and wallpaper-colored presentation for desktop settings."""
import curses
from pathlib import Path
import re
import unicodedata


def clipped(text, width):
    chars = []
    for char in str(text):
        if not char.isprintable():
            char = " "
        cells = 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        if cells > width:
            break
        chars.append(char)
        width -= cells
    return "".join(chars)


def move(key, index, length, page):
    if not length:
        return 0
    if key in (curses.KEY_UP, curses.KEY_DOWN):
        return (index + (1 if key == curses.KEY_DOWN else -1)) % length
    if key in (curses.KEY_HOME, curses.KEY_END):
        return 0 if key == curses.KEY_HOME else length - 1
    step = {curses.KEY_NPAGE: page, curses.KEY_PPAGE: -page}.get(key, 0)
    return max(0, min(length - 1, index + step))


def device_status():
    def read(path):
        try:
            return path.read_text().strip()
        except OSError:
            return ""

    interfaces = [p for p in Path("/sys/class/net").glob("*") if (p / "wireless").is_dir()]
    wifi = "Connected" if any(read(p / "operstate") == "up" for p in interfaces) else "Disconnected"
    radios = [p for p in Path("/sys/class/rfkill").glob("*") if read(p / "type") == "bluetooth"]
    bluetooth = "On" if any(read(p / "soft") == "0" and read(p / "hard") == "0" for p in radios) else "Off"
    values = {"Wi-Fi": wifi if interfaces else "No adapter", "Bluetooth": bluetooth if radios else "No adapter"}
    for battery in sorted(Path("/sys/class/power_supply").glob("*")):
        capacity = read(battery / "capacity")
        if read(battery / "type") == "Battery" and read(battery / "scope") != "Device" and capacity.isdecimal():
            values["Battery"] = capacity + "%"
            break
    for light in Path("/sys/class/backlight").glob("*"):
        level, limit = read(light / "brightness"), read(light / "max_brightness")
        if level.isdecimal() and limit.isdecimal() and int(limit) > 0:
            values["Brightness"] = f"{round(100 * int(level) / int(limit))}%"
            break
    return values


class SettingsView:
    def __init__(self, screen, overview):
        self.screen = screen
        self.system = dict(overview)
        self.status = device_status()
        icon = Path(__file__).resolve().parents[1] / "grekarch/emblem-small.txt"
        self.logo = icon.read_text().splitlines()
        self.message = ""
        self.trail = []
        self.catalog = []
        curses.set_escdelay(35)
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        self.accent = curses.A_BOLD
        self.second = curses.A_BOLD
        self.highlight = curses.A_REVERSE
        self.field = curses.A_NORMAL
        self.subtle = curses.A_DIM
        if curses.has_colors():
            curses.use_default_colors()
            for i, (fg, bg) in enumerate(((curses.COLOR_BLUE, -1), (curses.COLOR_MAGENTA, -1),
                                         (curses.COLOR_BLACK, curses.COLOR_BLUE), (-1, curses.COLOR_BLACK)), 1):
                curses.init_pair(i, fg, bg)
            self.accent, self.second, self.highlight, self.field = map(curses.color_pair, range(1, 5))

    def put(self, y, x, text, style=0, width=None):
        height, cols = self.screen.getmaxyx()
        room = cols - x - 1
        if width is not None:
            room = min(width, room)
        if 0 <= y < height and x >= 0 and room > 0:
            self.screen.addstr(y, x, clipped(text, room), style)

    def header(self, query, context):
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        if height >= 23 and width >= 55:
            for y, line in enumerate(self.logo, 1):
                x, color = 2, self.accent
                for token in re.split(r"(\$[12])", line):
                    if token in ("$1", "$2"):
                        color = self.accent if token == "$1" else self.second
                    else:
                        self.put(y, x, token, color)
                        x += len(token)
            self.put(1, 21, "GreakArch", self.accent | curses.A_BOLD)
            self.put(2, 21, "System settings", curses.A_BOLD)
            self.put(4, 21, self.system["Host"])
            self.put(5, 21, self.system["Kernel"], self.subtle)
            self.put(6, 21, self.system["Desktop"] + "  ·  " + self.system["Memory"] + " RAM", self.subtle)
            if width >= 82:
                self.put(2, width - 20, "Uptime", self.second)
                self.put(3, width - 20, self.system["Uptime"])
                if "Battery" in self.status:
                    self.put(5, width - 20, "Battery", self.second)
                    self.put(6, width - 20, self.status["Battery"])
            search_y = 9
        else:
            self.put(0, 2, "GreakArch  /  Settings", self.accent | curses.A_BOLD)
            search_y = 2
        if height >= 18:
            self.put(search_y - 1, 2, "╭" + "─" * (width - 6) + "╮", self.subtle)
            self.put(search_y + 1, 2, "╰" + "─" * (width - 6) + "╯", self.subtle)
        self.put(search_y, 2, "│" + " " * (width - 6) + "│", self.field)
        self.put(search_y, 4, "Search", self.accent | curses.A_BOLD)
        tail = query[-max(1, width - 14):] + "▏" if query else context
        self.put(search_y, 12, tail, self.field if query else self.field | self.subtle, width - 14)
        return search_y + (3 if height >= 18 else 2)

    def listing(self, title, rows, index, y, x, width, focused):
        height = self.screen.getmaxyx()[0]
        page = height - y - 4
        self.put(y, x, title, self.second | curses.A_BOLD, width)
        if not rows:
            self.put(y + 2, x, "No matches", self.subtle, width)
            return
        first = max(0, min(index - page + 1, len(rows) - page))
        if len(rows) > page and width >= 16:
            counter = f"{index + 1}/{len(rows)}"
            self.put(y, x + width - len(counter), counter, self.subtle)
        for i, (label, _, section) in enumerate(rows[first:first + page], first):
            active = i == index
            style = self.highlight | curses.A_BOLD if active and focused else self.accent if active else 0
            row = y + 2 + i - first
            if active and focused:
                self.put(row, x, " " * width, style, width)
            text = ("› " if active and focused else "  ") + label
            self.put(row, x, text, style, width)
            detail = section or self.status.get(label, "")
            if detail and len(text) + len(detail) + 3 <= width:
                self.put(row, x + width - len(detail) - 1, detail, style if active else self.subtle)

    def footer(self, hint):
        height = self.screen.getmaxyx()[0]
        self.put(height - 2, 2, self.message, self.second)
        self.put(height - 1, 2, hint, self.subtle)
        self.screen.refresh()

    def small(self):
        height, width = self.screen.getmaxyx()
        if height >= 12 and width >= 28:
            return False
        self.screen.erase()
        self.put(0, 0, "Enlarge window · Esc to close")
        self.screen.refresh()
        return True

    def choose(self, items, selected, query):
        current = [(name, action, "") for name, action in items]
        labels = set(self.trail) | {name for name, _, _ in current}
        choices = current + [entry for entry in self.catalog if entry[0] not in labels]
        while True:
            if self.small():
                if self.screen.get_wch() == "\x1b":
                    return None, 0, ""
                continue
            y = self.header(query, "Type to filter")
            height, width = self.screen.getmaxyx()
            rows = self.search(query, choices) if query.strip() else current
            selected = min(selected, max(0, len(rows) - 1))
            self.listing(" › ".join(self.trail), rows, selected, y, 2, width - 4, True)
            self.footer("↑↓ Select   Enter Apply   Esc Back")
            key = self.screen.get_wch()
            if key in (curses.KEY_LEFT, "\x1b") and not query:
                return None, selected, ""
            if key in ("\n", "\r", curses.KEY_ENTER, curses.KEY_RIGHT) and rows:
                return rows[selected][1], selected, query
            new = self.edit_query(query, key)
            selected = 0 if new != query else move(key, selected, len(rows), height - y - 4)
            query = new

    @staticmethod
    def edit_query(query, key):
        if key in ("\x15", "\x1b"):
            return ""
        if key in ("\b", "\x7f", curses.KEY_BACKSPACE):
            return query[:-1]
        if isinstance(key, str) and key.isprintable():
            return query + key
        return query

    def dashboard(self, sections, destination):
        groups = [(label, None, "") for label, _ in sections]
        index, selected, query, focus = 0, 0, "", False
        self.catalog = [(name, action, group) for group, items in sections for name, action in items]
        for i, (group, items) in enumerate(sections):
            if destination == group:
                index, focus = i, True
                break
            action = dict(items).get(destination)
            if action is not None:
                index, focus = i, True
                self.perform(action)
                break
        while True:
            if self.small():
                if self.screen.get_wch() == "\x1b":
                    return
                continue
            height, width = self.screen.getmaxyx()
            y = self.header(query, "Find a setting")
            group, items = sections[index]
            rows = self.search(query, self.catalog) if query else [(name, action, "") for name, action in items]
            selected = min(selected, max(0, len(rows) - 1))
            if query:
                self.listing("Search results", rows, selected, y, 2, width - 4, True)
            elif width >= 74:
                split = 29
                self.listing("Categories", groups, index, y, 2, split - 4, not focus)
                for line in range(y, height - 2):
                    self.put(line, split, "│", self.subtle)
                self.listing(group, rows, selected, y, split + 3, width - split - 5, focus)
            elif focus:
                self.listing(group, rows, selected, y, 2, width - 4, True)
            else:
                self.listing("Categories", groups, index, y, 2, width - 4, True)
            self.footer("↑↓ Select   Enter Open   Esc Clear" if query else "↑↓ Select   Tab Switch   Enter Open   Esc Back")
            key = self.screen.get_wch()
            self.message = ""
            if key == "\x1b" and not query:
                if not focus:
                    return
                focus = False
            elif key in ("\t", curses.KEY_BTAB, curses.KEY_LEFT, curses.KEY_RIGHT) and not query:
                focus = not focus if key in ("\t", curses.KEY_BTAB) else key == curses.KEY_RIGHT
            elif key in ("\n", "\r", curses.KEY_ENTER):
                if focus or query:
                    if rows:
                        self.perform(rows[selected][1])
                        self.status = device_status()
                else:
                    focus = True
            else:
                new = self.edit_query(query, key)
                if new != query:
                    query, selected = new, 0
                elif focus or query:
                    selected = move(key, selected, len(rows), height - y - 4)
                else:
                    target = move(key, index, len(sections), height - y - 4)
                    if target != index:
                        index, selected = target, 0
