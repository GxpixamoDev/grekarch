"""Expose the wallpaper's nearest accent through Cutefish's FishUI interface."""

from pathlib import Path
import re

from gi.repository import Gio, GLib

THEMES = Path(__file__).resolve().parent.parent / "themes"
SERVICE = "com.cutefish.Settings"
INTERFACE = "com.cutefish.Theme"
OBJECT = "/Theme"
# FishUI's accent indices are blue, red, green, purple, pink, orange and grey.
ACCENTS = ["3385ff", "ff5c6d", "35bf56", "8266ff", "ca64ac", "fea042", "4f596b"]
DEFINITION = Gio.DBusNodeInfo.new_for_xml(f"""
<node><interface name="{INTERFACE}">
    <property name="isDarkMode" type="b" access="read"/>
    <property name="accentColor" type="i" access="read"/>
    <property name="systemFont" type="s" access="read"/>
    <property name="systemFontPointSize" type="d" access="read"/>
    <signal name="accentColorChanged"><arg type="i"/></signal>
</interface></node>
""")


def rgb(value):
    return bytes.fromhex(value)


def accent_index():
    try:
        css = (THEMES / "current/waybar.css").read_text()
    except OSError:
        return 0
    match = re.search(r"@define-color accent #([a-fA-F0-9]{6});", css)
    if not match:
        return 0
    requested = rgb(match[1])
    return min(range(len(ACCENTS)), key=lambda index: sum(
        (want - available) ** 2 for want, available in zip(requested, rgb(ACCENTS[index]))
    ))


class Theme:
    def __init__(self):
        self.accent = accent_index()
        self.fields = {
            "isDarkMode": GLib.Variant("b", True),
            "systemFont": GLib.Variant("s", "Adwaita Sans"),
            "systemFontPointSize": GLib.Variant("d", 10.0),
        }
        self.loop = GLib.MainLoop()
        self.monitor = Gio.File.new_for_path(str(THEMES)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect("changed", self.refresh)
        self.bus = None

    def get(self, _bus, _sender, _path, _interface, name):
        if name == "accentColor":
            return GLib.Variant("i", self.accent)
        return self.fields.get(name)

    def connect(self, connection, _name):
        self.bus = connection
        connection.register_object(OBJECT, DEFINITION.interfaces[0], None, self.get, None)

    def refresh(self, _monitor, path, other, _event):
        if all(item is None or item.get_basename() != "current" for item in (path, other)):
            return
        accent = accent_index()
        if accent != self.accent and self.bus is not None:
            self.accent = accent
            self.bus.emit_signal(None, OBJECT, INTERFACE, "accentColorChanged", GLib.Variant("(i)", (accent,)))

    def run(self):
        Gio.bus_own_name(
            Gio.BusType.SESSION, SERVICE, Gio.BusNameOwnerFlags.NONE, self.connect, None,
            lambda *_: self.loop.quit(),
        )
        self.loop.run()


if __name__ == "__main__":
    Theme().run()
