"""A keyboard-first Spotlight panel for Hyprland."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from search import ACTIONS, Result, recent_files, results, save_note

# Earlier GreakArch desktops bundle PyGObject alongside the wallpaper picker.
gi_spec = importlib.util.find_spec("gi")
runtime = Path.home() / ".local/opt/dotfiles-desktop/lib"
private_gi = runtime / f"python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
use_private = (not gi_spec or not gi_spec.loader) and (private_gi / "gi").is_dir()
try:
    if use_private:
        sys.path.insert(0, str(private_gi))
    import gi
    if use_private:
        gi.Repository.get_default().prepend_search_path(str(runtime / "girepository-1.0"))
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, Gio, GLib, Gtk, Pango
except (ImportError, AttributeError, ValueError):
    if __name__ == "__main__":
        os.execlp("rofi", "rofi", "-show", "combi", "-modi", "combi", "-combi-modes", "drun,window", "-display-combi", "Spotlight")
    raise

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
APP_ID = "local.grekarch.Spotlight"


def catalog():
    apps = sorted((app for app in Gio.AppInfo.get_all() if app.should_show()), key=lambda app: app.get_display_name().casefold())
    items = [Result(app.get_display_name(), "Application", app.get_icon() or "application-x-executable-symbolic",
                    "app", app, " ".join(app.get_keywords() or []) if hasattr(app, "get_keywords") else "") for app in apps]
    try:
        clients = json.loads(subprocess.check_output(["hyprctl", "-j", "clients"], timeout=0.6, stderr=subprocess.DEVNULL))
    except (OSError, ValueError, subprocess.SubprocessError):
        clients = []
    for client in sorted(clients, key=lambda win: win.get("focusHistoryID", 0)):
        address = client.get("address", "")
        if client.get("class") == APP_ID or not client.get("mapped") or not re.fullmatch(r"0x[0-9a-fA-F]+", address):
            continue
        title = client.get("title") or client.get("class") or "Window"
        items.append(Result(title, f"Window · {client.get('class', '')} · Workspace {client['workspace']['name']}",
                            "focus-windows-symbolic", "window", address))
    schema = Gio.SettingsSchemaSource.get_default()
    privacy = schema.lookup("org.gnome.desktop.privacy", True) if schema else None
    if privacy and privacy.has_key("remember-recent-files") and not Gio.Settings.new_full(privacy, None, None).get_boolean("remember-recent-files"):
        return ACTIONS + items
    return ACTIONS + items + recent_files(Path(GLib.get_user_data_dir()) / "recently-used.xbel")


def apply_style(display):
    colors = {"background": "#1b2028", "foreground": "#f2efe8", "accent": "#e5b550"}
    try:
        palette = (CONFIG / "themes/current/waybar.css").read_text()
        colors.update(re.findall(r"@define-color (background|foreground|accent) (#[a-fA-F0-9]{6});", palette))
    except OSError:
        pass
    css = (Path(__file__).with_name("spotlight.css")).read_text()
    for name, value in colors.items():
        css = css.replace("@" + name, value)
    provider = Gtk.CssProvider()
    provider.load_from_data(css.encode())
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


class Spotlight(Gtk.Application):
    def do_activate(self):
        if self.get_active_window():
            self.get_active_window().close()
            return
        win = Gtk.ApplicationWindow(application=self, title="Spotlight Search", decorated=False)
        win.add_css_class("spotlight")
        display = win.get_display()
        apply_style(display)
        geometry = display.get_monitors().get_item(0).get_geometry()
        win.set_default_size(min(650, max(220, geometry.width - 56)), -1)
        self.win = win
        self.catalog = list(ACTIONS)
        self.notes = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or Path.home() / "Documents") / "GreakArch Notes.md"
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.add_css_class("panel")
        win.set_child(panel)
        header = Gtk.Box(spacing=12)
        header.add_css_class("searchbar")
        panel.append(header)
        glass = Gtk.Image.new_from_icon_name("system-search-symbolic")
        glass.set_pixel_size(25)
        glass.add_css_class("glass")
        header.append(glass)
        self.entry = Gtk.Entry(placeholder_text="Spotlight Search", hexpand=True, has_frame=False)
        self.entry.set_max_length(1024)
        self.entry.set_accessible_role(Gtk.AccessibleRole.SEARCH_BOX)
        header.append(self.entry)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.listbox.add_css_class("results")
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(max(86, min(286, geometry.height - 170)))
        scroll.set_child(self.listbox)
        panel.append(scroll)
        self.footer = Gtk.Label(xalign=0)
        self.footer.add_css_class("footer")
        self.footer.set_ellipsize(Pango.EllipsizeMode.END)
        panel.append(self.footer)
        self.entry.connect("changed", lambda *_: self.refresh())
        self.entry.connect("activate", lambda *_: self.choose(self.listbox.get_selected_row()))
        self.listbox.connect("row-activated", lambda _, row: self.choose(row))
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        win.add_controller(keys)
        self.refresh()
        win.present()
        self.entry.grab_focus()
        GLib.idle_add(self.load_catalog)

    def load_catalog(self):
        self.catalog = catalog()
        self.refresh()
        return GLib.SOURCE_REMOVE

    def refresh(self):
        while row := self.listbox.get_first_child():
            self.listbox.remove(row)
        query = self.entry.get_text()
        rows = results(query, self.catalog)
        for item in rows:
            row = Gtk.ListBoxRow()
            row.item = item
            box = Gtk.Box(spacing=12)
            icon = Gtk.Image.new_from_icon_name(item.icon) if isinstance(item.icon, str) else Gtk.Image.new_from_gicon(item.icon)
            icon.set_pixel_size(24)
            icon.add_css_class("resulticon")
            box.append(icon)
            lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
            for value, style in ((item.title, "title"), (item.detail, "detail")):
                label = Gtk.Label(label=value, xalign=0, single_line_mode=True, ellipsize=Pango.EllipsizeMode.END)
                label.add_css_class(style)
                lines.append(label)
            box.append(lines)
            row.set_child(box)
            self.listbox.append(row)
        if rows:
            self.listbox.select_row(self.listbox.get_row_at_index(0))
            self.footer.set_text("↑ ↓  Choose      ↵  Select      esc  Close")
        elif query.lstrip().casefold().startswith("note "):
            self.footer.set_text("Write a note, then press Enter to save it.")
        elif query.lstrip().startswith("="):
            self.footer.set_text("Try  (48 + 12) / 4   or   5 km to mi")
        else:
            self.footer.set_text("No matches. Try an app, a recent filename, or a full path.")

    def key(self, _, key, code, state):
        if key == Gdk.KEY_Escape:
            self.win.close()
            return True
        if key in (Gdk.KEY_Up, Gdk.KEY_Down):
            curr = self.listbox.get_selected_row()
            if curr:
                index = curr.get_index() + (1 if key == Gdk.KEY_Down else -1)
                row = self.listbox.get_row_at_index(index) if index >= 0 else None
                if row:
                    self.listbox.select_row(row)
                    # Keep the entry focused so typing always refines the search.
                    area = self.listbox.get_parent().get_vadjustment()
                    area.clamp_page(row.get_allocation().y, row.get_allocation().y + row.get_height())
            return True
        return False

    def choose(self, row):
        if not row:
            return
        item = row.item
        try:
            if item.kind == "fill":
                self.entry.set_text(item.value)
                self.entry.grab_focus()
                self.entry.set_position(-1)
                return
            if item.kind == "copy":
                if not shutil.which("wl-copy"):
                    self.entry.set_text(item.value)
                    self.entry.select_region(0, -1)
                    self.footer.set_text("Press Ctrl+C to copy the selected result.")
                    return
                subprocess.run(["wl-copy", "--type", "text/plain"], input=item.value.encode(), check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif item.kind == "note":
                save_note(self.notes, item.value)
            elif item.kind in ("file", "notes"):
                path = self.notes if item.kind == "notes" else item.value
                if not path.exists():
                    self.footer.set_text("Save a quick note first." if item.kind == "notes" else "That file has moved or was deleted.")
                    return
                Gio.AppInfo.launch_default_for_uri(path.as_uri(), self.win.get_display().get_app_launch_context())
            elif item.kind == "app":
                item.value.launch([], self.win.get_display().get_app_launch_context())
            elif item.kind == "window":
                reply = subprocess.check_output(["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{item.value}" }})'], text=True)
                if reply.strip() != "ok":
                    self.footer.set_text("That window is no longer available.")
                    return
            elif item.kind == "desktop":
                args = {"screenshot": ["region"], "recorder": ["menu"]}.get(item.value, [])
                subprocess.Popen([CONFIG / "hypr/desktop", item.value, *args], start_new_session=True)
        except (GLib.Error, OSError, subprocess.SubprocessError) as exc:
            self.footer.set_text(str(exc).splitlines()[0])
            return
        self.win.close()


if __name__ == "__main__":
    raise SystemExit(Spotlight(application_id=APP_ID).run(sys.argv))
