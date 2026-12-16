"""Launch installed apps with Rofi and handle explicit web queries."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from search import calculate, save_note, web_url

ROOT = Path(__file__).resolve().parents[2]
THEME = ROOT / "rofi/spotlight.rasi"

# Early GreakArch installations have a private copy of PyGObject.
gi_spec = importlib.util.find_spec("gi")
if not gi_spec or not gi_spec.loader:
    runtime = Path.home() / ".local/opt/dotfiles-desktop/lib"
    sys.path.insert(0, str(runtime / f"python{sys.version_info.major}.{sys.version_info.minor}/site-packages"))
try:
    from gi.repository import Gio, GLib
except ImportError:
    Gio = GLib = None


def app_row(app):
    icon = app.get_icon()
    if isinstance(icon, Gio.ThemedIcon):
        image = icon.get_names()[0]
    elif isinstance(icon, Gio.FileIcon):
        image = icon.get_file().get_path()
    else:
        image = None
    keywords = app.get_keywords() if hasattr(app, "get_keywords") else None
    # Rofi uses newlines and control characters to delimit rows and metadata.
    name, image, terms = (re.sub(r"[\x00-\x1f]", " ", value) for value in
                          (app.get_display_name(), image or "application-x-executable", " ".join(keywords or [])))
    return f"{name}\0icon\x1f{image}\x1fmeta\x1f{terms}"


def choose(apps, initial=""):
    rows = [app_row(app) for app in apps] if Gio else ["Browse applications"]
    menu = subprocess.run(
        ["rofi", "-dmenu", "-i", "-show-icons", "-no-auto-select", "-disable-history",
         "-theme", str(THEME), "-format", "i\tf", "-filter", initial],
        input="\n".join(rows), capture_output=True, text=True,
    )
    if menu.returncode == 1:
        return None
    menu.check_returncode()
    if not menu.stdout:
        return None
    index, query = menu.stdout.rstrip("\n").split("\t", 1)
    return int(index), query.strip()


def notify(text):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Spotlight", "--", text], check=False)
    else:
        print(text, file=sys.stderr)


def main():
    apps = sorted((app for app in Gio.AppInfo.get_all() if app.should_show()),
                  key=lambda app: app.get_display_name().casefold()) if Gio else []
    initial = ""
    while selection := choose(apps, initial):
        index, query = selection
        if query.casefold().startswith("search:"):
            url = web_url(query[7:])
            if url:
                subprocess.Popen(["xdg-open", url], start_new_session=True)
                return
            initial = "search: "
            continue
        if 0 <= index < len(apps):
            try:
                apps[index].launch([], None)
            except GLib.Error as error:
                raise OSError(error.message) from error
            return
        if query.casefold().startswith("note "):
            folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) if GLib else None
            save_note(Path(folder or Path.home() / "Documents") / "GreakArch Notes.md", query[5:].strip())
            notify("Quick note saved")
            return
        answer = calculate(query)
        if answer is not None:
            if shutil.which("wl-copy"):
                subprocess.run(["wl-copy", "--type", "text/plain"], input=answer, text=True, check=True)
                notify(f"{answer} copied")
            else:
                notify(answer)
            return
        if not Gio and index == 0:
            os.execlp("rofi", "rofi", "-show", "drun")
        if not query:
            return
        initial = query


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError) as error:
        notify(str(error).splitlines()[0])
        sys.exit(1)
