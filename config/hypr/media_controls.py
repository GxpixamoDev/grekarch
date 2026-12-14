"""Adjust the current desktop's media controls and show one short-lived meter."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def backlight_device():
    devices = sorted(path.parent for path in Path("/sys/class/backlight").glob("*/brightness"))
    if not devices:
        raise ValueError("No adjustable display backlight found")
    return devices[0]


def set_brightness(device, value):
    # brightnessctl can use its udev permissions. Logind also works on minimal installs.
    if shutil.which("brightnessctl"):
        result = subprocess.run(["brightnessctl", "--device", device.name, "--quiet", "set", str(value)],
                                capture_output=True)
        if result.returncode == 0:
            return
    subprocess.run(["busctl", "--system", "call", "org.freedesktop.login1",
                    "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session",
                    "SetBrightness", "ssu", "backlight", device.name, str(value)],
                   check=True, capture_output=True, text=True)


def brightness(action):
    device = backlight_device()
    maximum = int((device / "max_brightness").read_text())
    current = int((device / "brightness").read_text())
    if maximum < 1:
        raise ValueError("The display has no usable brightness range")
    step = max(1, round(maximum * 0.05))
    target = min(maximum, max(1, current + (step if action == "up" else -step)))
    set_brightness(device, target)
    percent = max(1, round(100 * target / maximum))
    return f"Brightness  {percent}%", percent


def audio(control, action):
    microphone = control == "mic"
    node = "@DEFAULT_AUDIO_SOURCE@" if microphone else "@DEFAULT_AUDIO_SINK@"
    if action == "mute":
        command = ["set-mute", node, "toggle"]
    elif action == "up":
        command = ["set-volume", "-l", "1", node, "5%+"]
    else:
        command = ["set-volume", node, "5%-"]
    subprocess.run(["wpctl", *command], check=True, capture_output=True, text=True)
    result = subprocess.check_output(["wpctl", "get-volume", node], text=True,
                                     stderr=subprocess.PIPE, env={**os.environ, "LC_ALL": "C"})
    match = re.fullmatch(r"Volume:\s*([0-9]+(?:\.[0-9]+)?)(\s+\[MUTED\])?\s*", result)
    if not match:
        raise ValueError("Could not read the current audio level")
    label = "Microphone" if microphone else "Volume"
    if match[2]:
        return f"{label} muted", 0
    percent = round(float(match[1]) * 100)
    return f"{label}  {percent}%", min(percent, 100)


def island_shows_level(control):
    # Tide watches output volume and uses brightnessctl for its backlight indicator.
    if control == "mic" or (control == "brightness" and not shutil.which("brightnessctl")):
        return False
    try:
        layers = json.loads(subprocess.check_output(["hyprctl", "-j", "layers"], timeout=0.25,
                                                    stderr=subprocess.DEVNULL))
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return any(layer.get("namespace") == "tide-island" for output in layers.values()
               for group in output["levels"].values() for layer in group)


def notify(title, level=None):
    if not shutil.which("notify-send"):
        return
    hints = ["-h", "string:x-dunst-stack-tag:grekarch-media"]
    if level is not None:
        hints += ["-h", f"int:value:{level}"]
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        try:
            palette = (config / "themes/current/waybar.css").read_text()
        except OSError:
            palette = ""
        accent = re.search(r"@define-color\s+accent\s+(#[0-9a-fA-F]{6});", palette)
        if accent:
            hints += ["-h", f"string:hlcolor:{accent[1]}"]
    subprocess.run(["notify-send", "-a", "GreakArch", "-u", "low", "-t", "1200",
                    "-h", "boolean:transient:true", *hints, "--", title], check=False)


def main(args):
    if len(args) != 2:
        return 2
    control, action = args
    supported = {"volume": ("up", "down", "mute"), "mic": ("mute",), "brightness": ("up", "down")}
    if action not in supported.get(control, ()):
        return 2
    try:
        title, level = brightness(action) if control == "brightness" else audio(control, action)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(getattr(error, "stderr", None) or str(error), file=sys.stderr)
        notify(f"{control.capitalize()} control unavailable")
        return 1
    if not island_shows_level(control):
        notify(title, level)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
