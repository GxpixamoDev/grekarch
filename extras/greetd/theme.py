#!/usr/bin/env python3
"""Share wallpaper data with greetd and render the root-owned greeter layout."""

import argparse
import os
import re
import stat
import subprocess as sp
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUNDLE = Path("/var/lib/dotfiles-greeter/theme/current.zip")
LIMIT = 64 * 1024 * 1024
DEFAULT_COLORS = {
    "Panel": "rgba(101725c9)", "Field": "rgba(192335ee)", "Outline": "rgba(9dc7fbbb)",
    "Accent": "rgb(9dc7fb)", "Text": "rgb(e3edf8)", "Hint": "rgb(b2c2d8)",
}


def publish(theme_dir, bundle):
    if not bundle.parent.is_dir():
        return
    theme_dir = theme_dir.resolve(strict=True)
    wallpaper = theme_dir / "wallpaper"
    if wallpaper.stat().st_size > LIMIT:
        raise ValueError("Wallpaper exceeds the greeter size limit")
    with tempfile.TemporaryDirectory(dir=bundle.parent) as directory:
        temporary = Path(directory) / "theme.zip"
        with zipfile.ZipFile(temporary, "w") as archive:
            archive.write(wallpaper, "wallpaper")
            archive.write(theme_dir / "hyprlock-colors.conf", "colors")
        temporary.chmod(0o640)
        temporary.replace(bundle)


def read_theme(bundle, runtime):
    colors = DEFAULT_COLORS.copy()
    wallpaper = HERE / "fallback.png"
    try:
        with os.fdopen(os.open(bundle, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT + 4096:
                raise ValueError("Invalid greeter theme bundle")
            with zipfile.ZipFile(source) as archive:
                image_entry = archive.getinfo("wallpaper")
                palette_entry = archive.getinfo("colors")
                if image_entry.file_size > LIMIT or palette_entry.file_size > 2048:
                    raise ValueError("Oversized greeter theme resource")
                palette = archive.read(palette_entry).decode("ascii")
                selected = {}
                for key, value in re.findall(r"(?m)^\$lock([A-Za-z]+) = ((?:rgb\([0-9a-f]{6}\)|rgba\([0-9a-f]{8}\)))$", palette):
                    if key in colors:
                        selected[key] = value
                if colors.keys() != selected.keys():
                    raise ValueError("Incomplete greeter palette")
                target = runtime / "wallpaper"
                target.write_bytes(archive.read(image_entry))
                wallpaper, colors = target, selected
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(f"Using default greeter theme: {error}", flush=True)
    return wallpaper, colors


def render(runtime, bundle, username, layout, avatar):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]*", username):
        raise ValueError("Invalid default login user")
    wallpaper, colors = read_theme(bundle, runtime)
    definitions = "".join(f"$lock{key} = {value}\n" for key, value in colors.items())
    greeter = f'''sessions:default_user = {username}
sessions:default_session = hyprland.desktop
sessions:remember_user = false
sessions:remember_session = false
general:exit_command = hyprctl eval 'hl.dispatch(hl.dsp.exit())'
'''
    text = layout.read_text()
    text = re.sub(r"(?m)^source = .*\n", "", text)
    text = text.replace("$XDG_CONFIG_HOME/themes/current/wallpaper", str(wallpaper))
    text = text.replace("$XDG_CONFIG_HOME/grekarch/emblem.png", str(avatar)).replace("$HOME/.config/hypr/avatar.png", str(avatar))
    text = text.replace("text = $USER", "text = $GREETD_USER")
    text = text.replace("placeholder_text = Enter password", "placeholder_text = Enter password\n    placeholder_text_username = Enter username")
    text = text.replace("$PAMFAIL$FPRINTFAIL", "$FAIL")
    text = text.replace("Press Enter to unlock", "Press Enter to log in")
    configuration = runtime / "hyprlogin.conf"
    configuration.write_text(definitions + greeter + text)
    return configuration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("publish", "run"))
    parser.add_argument("--bundle", type=Path, default=BUNDLE)
    parser.add_argument("--theme-dir", type=Path, default=HERE.parent / "themes/current")
    parser.add_argument("--layout", type=Path, default=HERE / "layout.conf")
    parser.add_argument("--avatar", type=Path, default=HERE / "avatar.png")
    parser.add_argument("--binary", type=Path, default=HERE / "hyprlogin")
    parser.add_argument("--username")
    args = parser.parse_args()
    if args.action == "publish":
        publish(args.theme_dir, args.bundle)
    else:
        username = args.username or (HERE / "login-user").read_text().strip()
        with tempfile.TemporaryDirectory(prefix="hyprlogin-", dir=os.environ["XDG_RUNTIME_DIR"]) as directory:
            config = render(Path(directory), args.bundle, username, args.layout, args.avatar)
            return sp.call([args.binary, "--config", config])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
