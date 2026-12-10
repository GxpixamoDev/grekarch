#!/usr/bin/env python3
"""Publish the current wallpaper palette as a native OBS Yami variant."""
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
OBS = CONFIG / "obs-studio"
THEME_ID = "local.dotfiles.Wallpaper"


def publish(path, content):
    if path.exists() and path.read_text() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        file.write(content)
    Path(file.name).replace(path)


def blend(color, dest, weight):
    values = (round(int(color[i:i+2], 16) * (1 - weight) + int(dest[i:i+2], 16) * weight)
              for i in (1, 3, 5))
    return "#" + "".join(f"{value:02x}" for value in values)


def sync():
    palette = (CONFIG / "themes/current/rofi.rasi").read_text()
    colors = dict(re.findall(r"(\w+):\s*(#[0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?;", palette))
    bg, surface, fg, muted, accent = (colors[k] for k in ("canvas", "surface", "foreground", "muted", "accent"))
    values = {"white1": fg, "white5": muted, "highlight_color": accent, "input_border_focus": accent}
    # Darken accent fills so light button labels remain legible.
    for i, amount in enumerate((.16, .29, .55, .66, .75, .85), 1):
        values[f"blue{i}"] = blend(accent, bg, amount)
    for i, amount in enumerate((.30, .24, .19, .13, .07), 1):
        values[f"grey{i}"] = blend(surface, fg, amount)
    values.update(grey6=surface, grey7=bg, grey8=blend(bg, "#000000", .28))
    content = f"""@OBSThemeMeta {{
    name: 'Wallpaper';
    id: '{THEME_ID}';
    extends: 'com.obsproject.Yami';
    dark: 'true';
}}
@OBSThemeVars {{
"""
    content += "".join(f"    --{key}: {value};\n" for key, value in values.items()) + "}\n"
    publish(OBS / "themes/Wallpaper.ovt", content)


def select():
    path = OBS / "user.ini"
    previous = path.read_text() if path.exists() else ""
    match = re.search(r"(?ms)^\[Appearance\][^\n]*\n(.*?)(?=^\[|\Z)", previous)
    body = match[1] if match else ""
    for key, value in {"Theme": THEME_ID, "AutoReload": "true"}.items():
        pattern = rf"(?m)^{key}=.*$"
        if re.search(pattern, body):
            body = re.sub(pattern, f"{key}={value}", body)
        else:
            body = f"{key}={value}\n" + body
    new = previous[:match.start(1)] + body + previous[match.end(1):] if match else previous + "\n[Appearance]\n" + body
    publish(path, new)


if __name__ == "__main__" and shutil.which("obs"):
    sync()
    if sys.argv[1:] == ["--select"]:
        select()
