"""Present the wallpaper collection in a native, fullscreen WebKit window."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
from urllib.parse import urlsplit

import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk, WebKit

SCRIPTS = Path(__file__).resolve().parent
ASSETS = SCRIPTS / "carousel"
WALLPAPER = SCRIPTS / "wallpaper"
library = runpy.run_path(str(WALLPAPER))
MEDIA = {
    "index.html": "text/html",
    "style.css": "text/css",
    "app.js": "text/javascript",
}


PREVIEW_SIZES = {"sharp": (1440, 960), "soft": (624, 416)}
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "dotfiles/wallpaper-previews-v2"


def preview(image, kind):
    stat = image.stat()
    key = hashlib.sha256(f"{image}:{stat.st_mtime_ns}:{stat.st_size}:{kind}".encode()).hexdigest()
    target = CACHE / (key + ".jpg")
    if target.is_file():
        return target.read_bytes()

    width, height = PREVIEW_SIZES[kind]
    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(image), width, height, True)
    if kind == "soft":
        width, height = pixbuf.get_width(), pixbuf.get_height()
        reduced = pixbuf.scale_simple(max(1, width * 2 // 3), max(1, height * 2 // 3), GdkPixbuf.InterpType.BILINEAR)
        pixbuf = reduced.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
    _, content = pixbuf.save_to_bufferv("jpeg", ["quality"], ["86"])
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as temporary:
        temporary.write(content)
    Path(temporary.name).replace(target)
    return content


class WallpaperPicker(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="local.dotfiles.WallpaperPicker",
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.add_main_option("warm", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, "Prepare the picker", None)
        self.window = None
        self.ready = False
        self.catalog_version = 0
        self.after_trash = None
        self.trash_pending = False
        self.show_pending = False
        self.idle_timer = 0
        self.workers = ThreadPoolExecutor(max_workers=3)

    def do_command_line(self, command_line):
        if command_line.get_options_dict().contains("warm"):
            if self.window is None:
                self.update_catalog()
                self.initialize()
                self.schedule_idle_exit()
        else:
            self.activate()
        return 0

    def update_catalog(self):
        selected = (library["CURRENT"] / "wallpaper").resolve()
        images = library["collection"]()
        changed = not hasattr(self, "images") or images != self.images
        self.images = images
        if changed:
            self.catalog_version += 1
        self.catalog = self.make_catalog(selected)
        return changed

    def do_activate(self):
        if self.idle_timer:
            GLib.source_remove(self.idle_timer)
            self.idle_timer = 0
        if self.window and self.window.get_visible():
            self.window.present()
            return
        self.show_pending = True
        changed = self.update_catalog()
        if self.window is None:
            self.initialize()
        elif changed:
            self.ready = False
            self.view.reload_bypass_cache()
        elif self.ready:
            self.present()

    def initialize(self):
        self.hold()
        self.context = WebKit.WebContext.new()
        self.context.get_security_manager().register_uri_scheme_as_local("wallpaper")
        self.context.register_uri_scheme("wallpaper", self.serve)
        bridge = WebKit.UserContentManager()
        bridge.connect("script-message-received::picker", self.receive)
        bridge.register_script_message_handler("picker")
        self.view = WebKit.WebView(
            web_context=self.context,
            user_content_manager=bridge,
            default_content_security_policy=(
                "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self'; base-uri 'none'; frame-src 'none'"
            ),
        )
        self.view.get_settings().set_enable_write_console_messages_to_stdout(True)
        self.window = Gtk.ApplicationWindow(application=self, title="Wallpapers")
        self.window.set_decorated(False)
        self.window.set_child(self.view)
        self.window.connect("close-request", self.close_picker)
        self.view.connect("load-changed", self.loaded)
        self.view.load_uri("wallpaper://picker/index.html")

    def loaded(self, _view, event):
        if event == WebKit.LoadEvent.FINISHED:
            self.ready = True
            if self.show_pending:
                self.present()
            elif self.window.get_visible():
                self.refresh_selection()

    def refresh_selection(self):
        state = {k: self.catalog[k] for k in ("selected", "accent")}
        if self.after_trash is not None:
            state["cursor"] = min(self.after_trash, len(self.images) - 1)
            state["message"] = "Wallpaper moved to Trash."
            self.after_trash = None
        self.evaluate(f"window.preparePicker({json.dumps(state)})")

    def evaluate(self, script):
        self.view.evaluate_javascript(script, -1, None, None, None, None, None)

    def present(self):
        self.show_pending = False
        self.refresh_selection()
        self.window.fullscreen()
        self.window.present()
        self.view.grab_focus()

    def hide(self):
        self.show_pending = False
        self.window.set_visible(False)
        self.schedule_idle_exit()

    def schedule_idle_exit(self):
        if not self.idle_timer:
            self.idle_timer = GLib.timeout_add_seconds(90, self.exit_if_hidden)

    def exit_if_hidden(self):
        if self.trash_pending:
            return GLib.SOURCE_CONTINUE
        self.idle_timer = 0
        if not self.show_pending and not self.window.get_visible():
            self.quit()
        return GLib.SOURCE_REMOVE

    def close_picker(self, _window):
        self.hide()
        return True

    def make_catalog(self, selected):
        items = []
        custom = library["ROOT"] / "wallpapers/custom"
        for image in self.images:
            name = re.sub(r"^\d+-|-[0-9a-f]{8}$", "", image.stem).replace("-", " ").replace("_", " ").title()
            group = "Your wallpapers" if image.is_relative_to(custom) else "Starter wallpapers"
            items.append({"name": name, "collection": group, "current": image == selected, "removable": image.is_relative_to(custom)})
        css_path = library["CURRENT"] / "waybar.css"
        style = css_path.read_text() if css_path.is_file() else ""
        accent = re.search(r"@define-color accent (#[0-9a-fA-F]{6});", style)
        return {
            "items": items,
            "version": self.catalog_version,
            "selected": self.images.index(selected) if selected in self.images else 0,
            "accent": accent[1] if accent else None,
        }

    def serve(self, request):
        path = urlsplit(request.get_uri()).path.lstrip("/")
        try:
            if path in MEDIA:
                content = (ASSETS / path).read_bytes()
                mime = MEDIA[path]
            elif path == "catalog.js":
                content = ("window.wallpaperCatalog = " + json.dumps(self.catalog) + ";").encode()
                mime = "text/javascript"
            elif re.fullmatch(r"thumb/[0-9]+/[0-9]+/(sharp|soft)", path):
                _, version, index, kind = path.split("/")
                if int(version) != self.catalog_version:
                    raise FileNotFoundError(path)
                image = self.images[int(index)]
                task = self.workers.submit(preview, image, kind)
                task.add_done_callback(lambda result: GLib.idle_add(self.finish_preview, request, result))
                return
            else:
                raise FileNotFoundError(path)
        except (GLib.Error, OSError, IndexError) as error:
            request.finish_error(GLib.Error.new_literal(Gio.io_error_quark(), str(error), Gio.IOErrorEnum.NOT_FOUND))
            return
        self.finish(request, content, mime)

    def finish_preview(self, request, task):
        try:
            content = task.result()
        except (GLib.Error, OSError) as error:
            request.finish_error(GLib.Error.new_literal(Gio.io_error_quark(), str(error), Gio.IOErrorEnum.NOT_FOUND))
            return GLib.SOURCE_REMOVE
        self.finish(request, content, "image/jpeg")
        return GLib.SOURCE_REMOVE

    @staticmethod
    def finish(request, content, mime):
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(content))
        request.finish(stream, len(content), mime)

    def receive(self, _bridge, value):
        try:
            message = json.loads(value.to_string())
            action = message["action"]
        except (KeyError, TypeError, json.JSONDecodeError):
            return
        if action == "close":
            self.hide()
        elif action in {"apply", "trash"}:
            index = message.get("item")
            if self.trash_pending or type(index) is not int or not 0 <= index < len(self.images):
                return
            if action == "apply":
                self.apply(self.images[index])
            elif len(self.images) > 1:
                self.trash(index)
        elif action == "browse":
            self.browse()
        elif action == "open-folder":
            try:
                library["open_collection_folder"]()
            except OSError as error:
                self.evaluate(f"showStatus({json.dumps(str(error))})")
            else:
                self.hide()

    def trash(self, index):
        self.trash_pending = True
        operation = self.workers.submit(
            subprocess.run, [str(WALLPAPER), "--trash", str(self.images[index])],
            capture_output=True, text=True,
        )
        operation.add_done_callback(lambda result: GLib.idle_add(self.finish_trash, index, result))

    def finish_trash(self, index, task):
        self.trash_pending = False
        try:
            result = task.result()
            if result.returncode:
                raise ValueError(result.stderr.strip() or "Could not move the wallpaper to Trash.")
        except (OSError, ValueError) as error:
            self.evaluate(f"window.trashFailed({json.dumps(str(error))})")
        else:
            self.after_trash = index
            self.update_catalog()
            self.ready = False
            self.view.reload_bypass_cache()
        return GLib.SOURCE_REMOVE

    def browse(self):
        dialog = Gtk.FileDialog(title="Choose a wallpaper")
        pictures = Path.home() / "Pictures"
        dialog.set_initial_folder(Gio.File.new_for_path(str(pictures if pictures.is_dir() else Path.home())))
        images = Gtk.FileFilter(name="Images")
        for extension in sorted(library["EXTENSIONS"]):
            images.add_suffix(extension[1:])
        dialog.set_default_filter(images)
        dialog.open(self.window, None, self.import_file)

    def import_file(self, dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if file and file.get_path():
            self.apply(Path(file.get_path()))

    def apply(self, image):
        subprocess.Popen([str(WALLPAPER), str(image)], start_new_session=True)
        self.hide()


if __name__ == "__main__":
    raise SystemExit(WallpaperPicker().run())
