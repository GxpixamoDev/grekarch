"""Install ordinary, editable files in one user's XDG configuration directory."""
import argparse
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from ctypes.util import find_library
from pathlib import Path
from update_history import is_stock, load_history

SOURCE = Path(__file__).resolve().parents[1] / "config"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config").resolve()
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state").resolve()
# Different config profiles can share XDG_STATE_HOME.
BACKUPS = STATE / "hypr-desktop" / hashlib.sha256(os.fsencode(CONFIG)).hexdigest()[:12]


def present(path):
    return path.exists() or path.is_symlink()


def payload():
    for directory, subdirs, files in os.walk(SOURCE):
        subdirs.sort()
        for name in sorted(subdirs + files):
            path = Path(directory) / name
            if name == "__pycache__" or name.endswith(".pyc"):
                continue
            if path.is_symlink() and (path.readlink().is_absolute() or not path.resolve(strict=True).is_relative_to(SOURCE)):
                raise ValueError(f"Invalid distribution link {path}")
            yield path.relative_to(SOURCE)
        subdirs[:] = [d for d in subdirs if d != "__pycache__"]


def identical(src, dst):
    if src.is_symlink():
        return dst.is_symlink() and src.readlink() == dst.readlink()
    if dst.is_symlink():
        return False
    if src.is_dir():
        return dst.is_dir()
    return (dst.is_file() and src.stat().st_size == dst.stat().st_size
            and src.stat().st_mode & 0o111 == dst.stat().st_mode & 0o111
            and src.read_bytes() == dst.read_bytes())


def plan(stock=None):
    changed_dirs = set()
    kept_dirs = set()
    records = []
    for rel in payload():
        src, dst = SOURCE / rel, CONFIG / rel
        if any(parent in kept_dirs for parent in rel.parents):
            continue
        new_parent = any(parent in changed_dirs for parent in rel.parents)
        exists = not new_parent and present(dst)
        if exists:
            if rel == Path("themes/current") and dst.is_symlink() and dst.readlink().parent == Path("generated") and (dst / "wallpaper").is_file():
                continue
            if identical(src, dst):
                continue
            if stock is not None and not is_stock(dst, stock.get(str(rel), ())):
                print(f"Keeping local customization: {dst}")
                if src.is_dir() and not src.is_symlink():
                    kept_dirs.add(rel)
                continue
        directory = src.is_dir() and not src.is_symlink()
        if directory:
            changed_dirs.add(rel)
        records.append({"path": str(rel), "exists": exists, "dir": directory})
    records.sort(key=lambda item: item["path"] == "hypr/hyprland.lua")
    return records


def write_manifest(folder, doc):
    target = folder / "manifest.json"
    temp = folder / "manifest.tmp"
    temp.write_text(json.dumps(doc, indent=2) + "\n")
    temp.replace(target)


def snapshots():
    found = []
    for path in BACKUPS.glob("*/manifest.json"):
        doc = json.loads(path.read_text())
        if doc["config"] == str(CONFIG) and doc["status"] != "restored":
            found.append((doc["sequence"], path.parent, doc))
    return sorted(found, key=lambda entry: entry[0])


def restore(folder, doc):
    # The journal is updated before each move. Missing backups mean the
    # previous object is still in place if installation stopped mid-operation.
    doc["status"] = "restoring"
    write_manifest(folder, doc)
    while doc["started"]:
        index = doc["started"] - 1
        item = doc["entries"][index]
        dst = CONFIG / item["path"]
        if any(parent.is_symlink() for parent in dst.parents if parent.is_relative_to(CONFIG)):
            raise ValueError(f"Restore paused at a changed directory symlink: {dst.parent}")
        old = folder / "before" / str(index)
        after = folder / "after" / str(index)
        if not item["exists"] or present(old):
            if present(dst):
                if item["dir"] and dst.is_dir() and not dst.is_symlink() and not any(dst.iterdir()):
                    dst.rmdir()
                elif item["dir"] and dst.is_dir() and not dst.is_symlink() and not item["exists"]:
                    pass  # Preserve new files inside a directory created by installation.
                else:
                    shutil.move(dst, after)
            if present(old):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(old, dst)
        doc["started"] = index
        write_manifest(folder, doc)
    doc["status"] = "restored"
    write_manifest(folder, doc)
    print(f"Restored session {doc['sequence']}. Displaced files are in {folder / 'after'}.")


def install(records, sequence):
    folder = Path(tempfile.mkdtemp(prefix=f"{sequence:04d}-", dir=BACKUPS))
    (folder / "before").mkdir()
    (folder / "after").mkdir()
    doc = dict(sequence=sequence, config=str(CONFIG), status="installing", started=0, entries=records)
    write_manifest(folder, doc)
    try:
        CONFIG.mkdir(parents=True, exist_ok=True)
        for i, item in enumerate(records):
            dst, src = CONFIG / item["path"], SOURCE / item["path"]
            doc["started"] = i + 1
            write_manifest(folder, doc)
            if item["exists"]:
                shutil.move(dst, folder / "before" / str(i))
            if item["dir"]:
                dst.mkdir()
            elif src.is_symlink():
                dst.symlink_to(src.readlink())
            else:
                # Replace atomically so hot-reloading applications see complete files.
                with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as temp:
                    temp_path = Path(temp.name)
                try:
                    shutil.copy2(src, temp_path)
                    temp_path.replace(dst)
                finally:
                    temp_path.unlink(missing_ok=True)
        doc["status"] = "installed"
        write_manifest(folder, doc)
    except BaseException:
        restore(folder, doc)
        raise
    print(f"Installed {len(records)} entries in {CONFIG}. Backup and restore journal: {folder}")


def doctor():
    os.environ["PATH"] = os.environ.get("PATH", os.defpath) + os.pathsep + str(Path.home() / ".local/bin")
    required = {
        "Desktop": ["Hyprland", "hyprctl", "kitty", "rofi", "waybar", "dunst", "dunstctl", "notify-send"],
        "Session tools": ["bash", "flock", "pgrep", "pkill", "xdg-open", "systemctl"],
        "Wallpaper": [],
    }
    optional = {
        "Screenshots": ["grim", "slurp", "wl-copy"],
        "Sound": ["wpctl", "pactl", "pavucontrol"],
        "Lock and idle": ["hyprlock", "hypridle"],
        "Recording": ["gpu-screen-recorder", "gsr-cli", "systemd-run"],
        "Desktop apps": ["fastfetch", "cliamp", "nvim", "obs", "tide-island", "chromium", "codex", "cutefish-filemanager", "ark"],
    }
    ok = True
    for name, commands in {**required, **optional}.items():
        missing = [c for c in commands if not shutil.which(c)]
        if name == "Wallpaper":
            missing = [] if shutil.which("swaybg") or all(shutil.which(c) for c in ("awww", "awww-daemon")) else ["swaybg or awww + awww-daemon"]
            if not find_library("gdk_pixbuf-2.0") or not find_library("gobject-2.0"):
                missing.append("GdkPixbuf / GLib")
        print(f"{name} ({'core' if name in required else 'optional'}): " + (", ".join(missing) + " missing" if missing else "available"))
        if missing and name in required:
            ok = False
    if shutil.which("Hyprland"):
        output = subprocess.run(["Hyprland", "--version"], capture_output=True, text=True)
        version = re.search(r"\bv?(\d+)\.(\d+)\.(\d+)", output.stdout + output.stderr)
        compatible = version and tuple(map(int, version.groups())) >= (0, 57, 0)
        print("Hyprland 0.57+ Lua configuration:", version[0] if compatible else "compatible version required")
        ok = ok and compatible
    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    for flag, help_text in (("--check", "check desktop dependencies"), ("--dry-run", "preview file changes (default)"),
                            ("--apply", "install configuration files"), ("--restore", "undo the latest installation"),
                            ("--update", "update stock dotfiles and keep local customizations"),
                            ("--update-preview", "preview a dotfiles update")):
        actions.add_argument(flag, action="store_true", help=help_text)
    args = parser.parse_args()
    if platform.system() != "Linux" or sys.version_info < (3, 11):
        parser.error("Linux and Python 3.11 or newer are required")
    if args.check:
        return doctor()
    if CONFIG.is_relative_to(SOURCE) or SOURCE.is_relative_to(CONFIG) or BACKUPS.is_relative_to(CONFIG):
        parser.error("Use separate distribution, config and backup directories")
    stock = load_history() if args.update or args.update_preview else None
    if not args.apply and not args.restore and not args.update:
        changes = plan(stock)
        for item in changes:
            print(("Back up and replace " if item["exists"] else "Install ") + str(CONFIG / item["path"]))
        if args.update_preview:
            print(f"{len(changes)} pending dotfile changes.")
        else:
            print(f"{len(changes)} changes. Run with --apply to install.")
        return 0
    if os.geteuid() == 0:
        parser.error("Run as the desktop user")
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (BACKUPS / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = snapshots()
        if args.restore:
            if previous:
                _, folder, doc = previous[-1]
                restore(folder, doc)
            else:
                print("No installation to restore for this configuration directory.")
            return 0
        if previous and previous[-1][2]["status"] in {"installing", "restoring"}:
            _, folder, doc = previous.pop()
            restore(folder, doc)
        changes = plan(stock)
        if changes:
            install(changes, previous[-1][0] + 1 if previous else 1)
        else:
            print("No dotfile updates to apply." if args.update else "Already installed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
