"""Terminal settings for this Hyprland desktop."""

import curses
import fcntl
import json
import os
import platform
import re
import shutil
import subprocess as sp
import sys
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile

import performance

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
DESKTOP = str(CONFIG / "hypr/desktop")
PREFERENCES = CONFIG / "hypr/desktop-preferences"


def output(*args):
    return sp.check_output(args, text=True, stderr=sp.PIPE).strip()


def json_output(*args):
    return json.loads(output(*args))


ARCH_LOGO = (
    "       /\\",
    "      /  \\",
    "     /    \\",
    "    /      \\",
    "   /   ,,   \\",
    "  /   |  |   \\",
    " /_-''    ''-_\\",
)
SEARCH_TERMS = {
    "Wi-Fi": "wireless network internet iwd impala",
    "Bluetooth": "headphones headset earbuds pair bluez bluetui",
    "Brightness": "backlight dim light",
    "Display scale": "scaling resolution zoom screen size",
    "Output device": "sound speaker headphones headset",
    "Microphone": "mic input recording",
    "App volume": "audio playback Chromium YouTube",
    "Full audio mixer": "pipewire pipe wire wireplumber profiles pavucontrol",
    "Wallpaper and colors": "theme background palette",
    "Toggle Do Not Disturb": "dnd silence mute alerts",
    "Power profile": "battery energy saver performance balanced ultimate game mode",
    "Suspend": "sleep standby",
    "Restart": "reboot",
    "Shut down": "shutdown poweroff",
    "System information": "fastfetch hardware specs about",
}


def search_text(text):
    return re.sub(r"\bwi[ -]?fi\b", "wifi", text.casefold())


def search_items(query, items):
    query = search_text(query.strip())
    terms = query.split()
    matches = []
    for label, action, section in items:
        haystack = search_text(f"{label} {section} {SEARCH_TERMS.get(label, '')}")
        if all(term in haystack for term in terms):
            matches.append((label, action, section))
    return sorted(matches, key=lambda item: not search_text(item[0]).startswith(query))


def system_overview():
    try:
        os_name = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        os_name = "Linux"
    host = platform.node()
    for name in ("product_version", "product_name"):
        try:
            value = (Path("/sys/class/dmi/id") / name).read_text().strip()
        except OSError:
            continue
        if value and value.casefold() not in ("none", "default string", "to be filled by o.e.m."):
            host = value
            break
    memory = "Unavailable"
    try:
        with Path("/proc/meminfo").open() as meminfo:
            values = {line.split(":")[0]: int(line.split()[1]) for line in meminfo}
        total = values["MemTotal"]
        used = total - values["MemAvailable"]
        memory = f"{used / 2**20:.1f} / {total / 2**20:.1f} GiB"
    except (OSError, ValueError, KeyError):
        pass
    cpu = platform.machine()
    try:
        with Path("/proc/cpuinfo").open() as cpuinfo:
            cpu = next((line.partition(":")[2].strip() for line in cpuinfo if line.startswith("model name")), cpu)
    except OSError:
        pass
    uptime = "Unavailable"
    try:
        minutes = int(float(Path("/proc/uptime").read_text().split()[0])) // 60
        hours, minutes = divmod(minutes, 60)
        uptime = f"{hours}h {minutes:02d}m"
    except (OSError, ValueError, IndexError):
        pass
    return [
        ("OS", os_name),
        ("Host", host),
        ("Kernel", platform.release()),
        ("Desktop", os.getenv("XDG_CURRENT_DESKTOP") or "Hyprland"),
        ("CPU", cpu),
        ("Memory", memory),
        ("Uptime", uptime),
    ]


class Settings:
    def __init__(self, screen):
        self.screen = screen
        self.message = ""
        self.trail = []
        self.catalog = []
        self.system = system_overview()
        self.logo = ARCH_LOGO if "arch" in self.system[0][1].lower() else (
            "   ┌───────┐", "   │       │", "   │  >_   │", "   │       │", "   └───┬───┘", "       │", "     ──┴──",
        )
        curses.set_escdelay(35)
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        if curses.has_colors():
            curses.use_default_colors()
            # Kitty loads these ANSI colors from the wallpaper palette.
            curses.init_pair(1, curses.COLOR_BLUE, -1)
            curses.init_pair(2, curses.COLOR_MAGENTA, -1)
            curses.init_pair(3, curses.COLOR_BLACK, curses.COLOR_BLUE)
            curses.init_pair(4, curses.COLOR_RED, -1)
            curses.init_pair(5, -1, curses.COLOR_BLACK)
            curses.init_pair(6, curses.COLOR_BLUE, curses.COLOR_BLACK)
            self.accent, self.secondary, self.highlight, self.notice, self.field, self.field_label = (
                curses.color_pair(pair) for pair in range(1, 7)
            )
        else:
            self.accent = curses.A_BOLD
            self.secondary = curses.A_DIM
            self.highlight = curses.A_REVERSE
            self.notice = curses.A_BOLD
            self.field = curses.A_NORMAL
            self.field_label = curses.A_BOLD

    def draw(self, rows, selected, query):
        screen = self.screen
        height, width = screen.getmaxyx()
        left, content = 3, width - 6
        row = 1
        screen.erase()
        if height >= 20 and width >= 58:
            for index, (key, value) in enumerate(self.system):
                screen.addstr(row + index, left, self.logo[index], self.accent | curses.A_BOLD)
                screen.addstr(row + index, left + 17, f"{key:<8}", self.secondary | curses.A_BOLD)
                screen.addnstr(row + index, left + 25, value, content - 25)
            row += len(self.system) + 1

        heading = "  ›  ".join(self.trail)
        screen.addnstr(row, left, heading, content, self.accent | curses.A_BOLD)
        row += 1
        screen.addnstr(row, left, "─" * content, content, self.secondary)
        row += 1
        screen.addstr(row, left, " " * content, self.field)
        screen.addstr(row, left, " Search  ", self.field_label | curses.A_BOLD)
        if query:
            screen.addnstr(row, left + 9, query[-(content - 11):] + "▏", content - 9, self.field)
        else:
            screen.addnstr(row, left + 9, "Type to find a setting…", content - 9, self.field | curses.A_DIM)
        row += 2

        visible = height - row - 2
        first = min(max(0, selected - visible + 1), max(0, len(rows) - visible))
        for index in range(first, min(first + visible, len(rows))):
            label, _, section = rows[index]
            active = index == selected
            prefix = " › " if active else "   "
            line = prefix + label
            if section and len(line) + len(section) + 3 <= content:
                line = line.ljust(content - len(section) - 1) + section
            style = self.highlight | curses.A_BOLD if active else curses.A_NORMAL
            screen.addnstr(row + index - first, left, line.ljust(content), content, style)
        if not rows:
            screen.addnstr(row, left, "No matching settings", content, curses.A_DIM)

        screen.addnstr(height - 2, left, self.message, content, self.notice)
        footer = "↑ ↓ Navigate   Enter Open   Esc Clear" if query else "↑ ↓ Navigate   Enter Open   Esc Back"
        screen.addnstr(height - 1, left, footer, content, self.secondary)

    def choose(self, items, selected, query):
        current = [(label, action, "") for label, action in items]
        local_labels = set(self.trail) | {label for label, _, _ in current}
        choices = current + [item for item in self.catalog if item[0] not in local_labels]
        while True:
            height, width = self.screen.getmaxyx()
            if height < 10 or width < 24:
                self.screen.erase()
                if width > 1:
                    self.screen.addnstr(0, 0, "Enlarge terminal", width - 1)
                if self.screen.get_wch() == "\x1b":
                    return None, selected, query
                continue
            rows = search_items(query, choices) if query.strip() else current
            selected = min(selected, max(0, len(rows) - 1))
            self.draw(rows, selected, query)
            key = self.screen.get_wch()
            if key == "\x1b":
                if not query:
                    return None, selected, query
                query, selected = "", 0
            elif key == "\x15":
                query, selected = "", 0
            elif key in ("\x08", "\x7f", curses.KEY_BACKSPACE):
                query, selected = query[:-1], 0
            elif key in ("\n", "\r", curses.KEY_ENTER, curses.KEY_RIGHT) and rows:
                return rows[selected][1], selected, query
            elif key == curses.KEY_UP and rows:
                selected = (selected - 1) % len(rows)
            elif key == curses.KEY_DOWN and rows:
                selected = (selected + 1) % len(rows)
            elif key == curses.KEY_HOME:
                selected = 0
            elif key == curses.KEY_END and rows:
                selected = len(rows) - 1
            elif isinstance(key, str) and key.isprintable():
                query, selected = query + key, 0

    def menu(self, title, items):
        self.trail.append(title)
        selected, query = 0, ""
        try:
            while True:
                action, selected, query = self.choose(items() if callable(items) else items, selected, query)
                self.message = ""
                if action is None:
                    break
                self.perform(action)
        finally:
            self.trail.pop()

    def perform(self, action):
        try:
            action()
        except sp.CalledProcessError as error:
            detail = (error.stderr or "").strip()
            self.message = detail.splitlines()[0] if detail else str(error)
        except (OSError, ValueError, KeyError) as error:
            self.message = str(error)
        self.message = self.message.replace("\n", " ")

    def terminal(self, *args, pause=False, confirm=False, package=False):
        curses.def_prog_mode()
        curses.endwin()
        try:
            if confirm and input("Continue? [y/N] ").strip().lower() != "y":
                return
            if package:
                name = input("Package name (Enter cancels): ").strip()
                if not name:
                    return
                if not re.fullmatch(r"[a-zA-Z0-9@_+][a-zA-Z0-9@_.+-]*", name):
                    print("Enter one package name.")
                    input("Press Enter to return.")
                    return
                args += ("--", name)
            result = sp.run(args, check=False)
            if pause or result.returncode:
                input("\nPress Enter to return.")
        except (EOFError, KeyboardInterrupt):
            pass
        finally:
            curses.reset_prog_mode()
            self.screen.refresh()

    def run(self, *args):
        self.message = output(*args) or "Applied"

    def launch(self, *args):
        sp.Popen(args, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL, start_new_session=True)
        self.message = "Opened"

    def edit(self, path):
        self.terminal(shutil.which("nvim") or shutil.which("vi") or "nano", str(CONFIG / path))

    def device_picker(self, kind):
        items = [
            (device["description"], partial(self.run, "pactl", f"set-default-{kind}", device["name"]))
            for device in json_output("pactl", "--format=json", "list", f"{kind}s")
            if not device["name"].endswith(".monitor")
        ]
        self.menu("Output" if kind == "sink" else "Microphone", items or [("No devices found", lambda: None)])

    def playback(self):
        streams = json_output("pactl", "--format=json", "list", "sink-inputs")
        items = []
        for stream in streams:
            app = stream["properties"].get("application.name", str(stream["index"]))
            levels = [(f"{value}%", partial(self.run, "pactl", "set-sink-input-volume", str(stream["index"]), f"{value}%"))
                      for value in (25, 50, 75, 100)]
            items.append((app, partial(self.menu, app, levels)))
        self.menu("App volume", items or [("Play audio in an app to adjust its volume", lambda: None)])

    def audio_actions(self):
        return [
            ("Output device", partial(self.device_picker, "sink")),
            ("Microphone", partial(self.device_picker, "source")),
            ("Raise output volume", partial(self.run, "wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", "5%+")),
            ("Lower output volume", partial(self.run, "wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-")),
            ("Toggle output mute", partial(self.run, "wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle")),
            ("Toggle microphone mute", partial(self.run, "wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle")),
            ("App volume", self.playback),
            ("Full audio mixer", partial(self.launch, DESKTOP, "sound")),
        ]

    def preference(self, key, value):
        with PREFERENCES.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lines = PREFERENCES.read_text().splitlines() if PREFERENCES.exists() else []
            values = dict(line.split("=", 1) for line in lines if "=" in line)
            values[key] = value
            with NamedTemporaryFile(mode="w", dir=PREFERENCES.parent, delete=False) as temp:
                temp.writelines(f"{name}={setting}\n" for name, setting in sorted(values.items()))
            Path(temp.name).replace(PREFERENCES)
        self.run("hyprctl", "reload")

    def brightness(self):
        backlight = next(iter(sorted(Path("/sys/class/backlight").iterdir())), None)
        if backlight is None:
            raise ValueError("No adjustable backlight found")
        maximum = int((backlight / "max_brightness").read_text())
        self.menu("Brightness", [
            (f"{level}%", partial(self.run, "busctl", "--system", "call", "org.freedesktop.login1",
                                  "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session",
                                  "SetBrightness", "ssu", "backlight", backlight.name, str(max(1, round(maximum * level / 100)))))
            for level in (10, 20, 35, 50, 65, 80, 100)
        ])

    def display_actions(self):
        actions = [
            ("Display scale", self.display_scale),
            ("Connected displays and modes", partial(self.terminal, "hyprctl", "monitors", "all", pause=True)),
            ("Edit monitor configuration", partial(self.edit, "hypr/local.lua")),
        ]
        if any(Path("/sys/class/backlight").glob("*/brightness")):
            actions.insert(0, ("Brightness", self.brightness))
        return actions

    def display_scale(self):
        def sizes(name):
            self.menu(name, [(label, partial(self.preference, "scale:" + name, value))
                             for label, value in (("Automatic", "auto"), ("100%", "1"), ("125%", "1.25"),
                                                  ("150%", "1.5"), ("200%", "2"))])
        self.menu("Choose a display", [(m["name"], partial(sizes, m["name"]))
                                       for m in json_output("hyprctl", "-j", "monitors")])

    def input_devices_actions(self):
        return [
            ("Natural scroll on", partial(self.preference, "natural_scroll", "true")),
            ("Natural scroll off", partial(self.preference, "natural_scroll", "false")),
            ("Tap to click on", partial(self.preference, "tap_to_click", "true")),
            ("Tap to click off", partial(self.preference, "tap_to_click", "false")),
            ("Edit keyboard layout, shortcuts and mouse settings", partial(self.edit, "hypr/local.lua")),
            ("Show keyboard shortcuts", partial(self.terminal, "cat", str(CONFIG / "hypr/shortcuts.txt"), pause=True)),
        ]

    def appearance_actions(self):
        return [
            ("Wallpaper and colors", partial(self.launch, DESKTOP, "wallpaper")),
            ("Edit Waybar layout", partial(self.edit, "waybar/config.jsonc")),
            ("Edit Waybar style", partial(self.edit, "waybar/style.css")),
            ("Reload Waybar", partial(self.run, "pkill", "-USR2", "-u", str(os.getuid()), "-x", "waybar")),
            ("Edit Rofi", partial(self.edit, "rofi/config.rasi")),
            ("Edit Kitty", partial(self.edit, "kitty/kitty.conf")),
            ("Edit Hyprland effects and layout", partial(self.edit, "hypr/local.lua")),
        ]

    def notifications_actions(self):
        actions = [
            ("Toggle Do Not Disturb", partial(self.run, "dunstctl", "set-paused", "toggle")),
            ("Show previous notification", partial(self.run, "dunstctl", "history-pop")),
            ("Dismiss visible notifications", partial(self.run, "dunstctl", "close-all")),
        ]
        if shutil.which("tide-island-config-app"):
            actions.append(("Tide Island settings", partial(self.launch, "tide-island-config-app")))
        return actions

    def power_profiles(self):
        self.menu("Power profile", self.power_options)

    def power_options(self):
        game = performance.PLAN.exists()
        label = "Turn off Ultimate Game Mode" if game else "Ultimate Game Mode"
        options = [(label, partial(self.power_plan, "restore" if game else "game"))]
        try:
            options.extend((name, partial(self.power_plan, name)) for name in performance.profiles())
        except (RuntimeError, OSError):
            pass
        return options

    def power_plan(self, name):
        try:
            self.message = performance.select_plan(name)
        except RuntimeError as error:
            self.message = str(error)

    def session_actions(self):
        return [
            ("Power profile", self.power_profiles),
            ("Edit idle and sleep timers", partial(self.edit, "hypr/hypridle.conf")),
            ("Edit lock screen", partial(self.edit, "hypr/hyprlock.conf")),
            ("Lock screen", partial(self.launch, DESKTOP, "lock")),
            ("Log out", partial(self.launch, DESKTOP, "session")),
            ("Suspend", partial(self.terminal, "systemctl", "suspend", confirm=True)),
            ("Restart", partial(self.terminal, "systemctl", "reboot", confirm=True)),
            ("Shut down", partial(self.terminal, "systemctl", "poweroff", confirm=True)),
        ]

    def system_actions(self):
        # Use the host distribution's native manager. A second manager may be installed for containers.
        release = platform.freedesktop_os_release()
        families = [release.get("ID", ""), *release.get("ID_LIKE", "").split()]
        managers = {"arch": ("pacman", ["-S", "--needed"], ["-R"], ["-Syu"], ["-Q"]),
                    "debian": ("apt", ["install"], ["remove"], ["upgrade"], ["list", "--installed"]),
                    "fedora": ("dnf", ["install"], ["remove"], ["upgrade"], ["list", "--installed"]),
                    "rhel": ("dnf", ["install"], ["remove"], ["upgrade"], ["list", "--installed"]),
                    "suse": ("zypper", ["install"], ["remove"], ["update"], ["search", "--installed-only"])}
        actions = []
        manager = next((managers[f] for f in families if f in managers and shutil.which(managers[f][0])), None)
        if manager:
            cmd, install, remove, update, query = manager
            if shutil.which("sudo"):
                actions.extend([
                    ("Install package", partial(self.terminal, "sudo", cmd, *install, package=True, pause=True)),
                    ("Remove package", partial(self.terminal, "sudo", cmd, *remove, package=True, pause=True)),
                    ("Update system", partial(self.terminal, "sudo", cmd, *update, confirm=True, pause=True)),
                ])
            actions.append(("Installed packages", partial(self.terminal, cmd, *query, pause=True)))
        info = ["fastfetch"] if shutil.which("fastfetch") else ["uname", "-a"]
        return actions + [
            ("Task Manager", partial(self.terminal, sys.executable, str(Path(__file__).with_name("task-manager.py")))),
            ("System information", partial(self.terminal, *info, pause=True)),
            ("Date and time status", partial(self.terminal, "timedatectl", "status", pause=True)),
            ("Storage usage", partial(self.terminal, "df", "-hT", "-x", "tmpfs", "-x", "devtmpfs", pause=True)),
        ]

    def start(self, destination):
        system = self.system_actions()
        sections = [
            ("Sound", self.audio_actions()),
            ("Display", self.display_actions()),
            ("Appearance", self.appearance_actions()),
            ("Keyboard and touchpad", self.input_devices_actions()),
            ("Notifications", self.notifications_actions()),
            ("Power and session", self.session_actions()),
            ("System and packages", system),
        ]
        categories = [
            ("Wi-Fi", partial(self.launch, DESKTOP, "wifi")),
            ("Bluetooth", partial(self.launch, DESKTOP, "bluetooth")),
            *((title, partial(self.menu, title, items)) for title, items in sections),
        ]
        self.catalog = [(label, action, "") for label, action in categories]
        self.catalog.extend((label, action, title) for title, items in sections for label, action in items)
        action = dict(categories + system).get(destination)
        if action is not None:
            self.perform(action)
        self.menu("Settings", categories)


if __name__ == "__main__":
    curses.wrapper(lambda screen: Settings(screen).start(sys.argv[1] if len(sys.argv) > 1 else ""))
