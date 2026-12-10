#!/usr/bin/env python3
"""On-demand Wayland recorder and wallpaper-themed desktop controls."""
import fcntl
import html
import json
import os
import re
import shutil
import signal
import subprocess as sp
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
RUNTIME = Path(os.environ["XDG_RUNTIME_DIR"]) / "dotfiles-recorder"
UNIT = "dotfiles-screen-recorder.service"
PREFS = CONFIG / "dotfiles-recorder/settings.json"
STATE = RUNTIME / "state.json"
SOCKET = RUNTIME / "control.sock"
PAUSED = RUNTIME / "paused"
REPLAY_RECORDING = RUNTIME / "replay-recording"
OPTIONS = {
    "audio": {"desktop": "Desktop audio", "mic": "Microphone", "mix": "Desktop + mic · mixed",
              "split": "Desktop + mic · separate tracks", "off": "No audio"},
    "fps": {"30": "30 FPS", "60": "60 FPS"},
    "quality": {"high": "High", "very_high": "Very high", "medium": "Medium"},
    "format": {"mkv": "MKV", "mp4": "MP4"},
    "cursor": {"yes": "Visible", "no": "Hidden"},
    "seconds": {"30": "30 seconds", "60": "60 seconds", "120": "120 seconds"},
}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f)
    Path(f.name).replace(path)


def read_json(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def preferences():
    data = read_json(PREFS)
    prefs = {key: data.get(key) if isinstance(data.get(key), str) and data[key] in opts
             else next(iter(opts)) for key, opts in OPTIONS.items()}
    for key in ("output", "input"):
        device = data.get(key, "")
        prefs[key] = device if isinstance(device, str) and re.fullmatch(r"[a-zA-Z0-9._:-]+", device) else ""
    camera = data.get("camera", "")
    prefs["camera"] = camera if isinstance(camera, str) and re.fullmatch(r"/dev/video\d+", camera) else ""
    return prefs


def binary(name):
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"Install gpu-screen-recorder with {name} to use this feature.")
    return found


def recordings():
    # Use the XDG Videos folder even on this minimal install without xdg-user-dir.
    videos = Path.home() / "Videos"
    dirs = CONFIG / "user-dirs.dirs"
    if dirs.exists():
        match = re.search(r'^XDG_VIDEOS_DIR="([^"\n]*)"$', dirs.read_text(), re.M)
        if match:
            value = Path(match[1].replace("$HOME", str(Path.home()), 1))
            if value.is_absolute():
                videos = value
    return videos / "Recordings"


def notify(title, detail=""):
    print(f"{title} {detail}", file=sys.stderr, flush=True)
    sp.run(["notify-send", "-a", "Screen Recorder", title, html.escape(detail)], check=False)


def refresh_bar():
    sp.run(["pkill", "-RTMIN+12", "-u", str(os.getuid()), "-x", "waybar"], check=False)


def status():
    state = read_json(STATE)
    if not state:
        return {}
    # The kernel releases this lock even if the service crashes.
    with (RUNTIME / "session.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return state
    return {}


def indicator():
    state = status()
    if not state:
        return {"text": ""}
    phase = state["phase"]
    if phase == "select":
        return {"text": "◌ Select", "class": "pending", "tooltip": "Choose what to share · Click for controls"}
    if PAUSED.exists():
        return {"text": "Ⅱ Paused", "class": "paused", "tooltip": "Recording paused · Click for controls"}
    replay = state["mode"] == "replay"
    if replay and REPLAY_RECORDING.exists():
        return {"text": "● REC + Replay", "class": "recording", "tooltip": "Recording and buffering replays · Click for controls"}
    return {"text": "↺ Replay" if replay else "● REC", "class": "recording",
            "tooltip": "Replay buffer active · Click to save a clip" if replay else "Recording · Click to pause or save"}


def capture_command(mode, prefs, path):
    target = "portal"
    if prefs["camera"]:
        if not Path(prefs["camera"]).is_char_device():
            raise RuntimeError("The selected camera is disconnected. Choose another camera or turn it off.")
        target += f'|v4l2:{prefs["camera"]};width=22%;height=22%;x=76%;y=76%'
    args = [binary("gpu-screen-recorder"), "-w", target, "-ipc", str(SOCKET), "-f", prefs["fps"],
            "-k", "h264", "-encoder", "gpu", "-fallback-cpu-encoding", "yes", "-fm", "content", "-v", "no",
            "-cursor", prefs["cursor"], "-c", prefs["format"], "-ac", "aac",
            "-restore-portal-session", "no", "-portal-session-token-filepath", str(RUNTIME / "portal-token")]
    output = "device:" + prefs["output"] if prefs["output"] else "default_output"
    mic = "device:" + prefs["input"] if prefs["input"] else "default_input"
    for source in {"desktop": [output], "mic": [mic],
                   "mix": [output + "|" + mic], "split": [output, mic],
                   "off": []}[prefs["audio"]]:
        args.extend(["-a", source])
    if mode == "replay":
        # A bounded bitrate keeps the optional in-memory replay buffer predictable.
        args += ["-r", prefs["seconds"], "-ro", str(path), "-bm", "cbr", "-q",
                 str({"medium": 4000, "high": 8000, "very_high": 12000}[prefs["quality"]] * int(prefs["fps"]) // 30)]
    else:
        args += ["-q", prefs["quality"]]
    return args + ["-o", str(path)]


def worker(mode):
    prefs = preferences()
    path = recordings()
    path.mkdir(parents=True, exist_ok=True)
    if mode == "record":
        path /= datetime.now().strftime("Recording %Y-%m-%d %H-%M-%S.%f.") + prefs["format"]
    with (RUNTIME / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        PAUSED.unlink(missing_ok=True)
        REPLAY_RECORDING.unlink(missing_ok=True)
        (RUNTIME / "cancel").unlink(missing_ok=True)
        record = {"mode": mode, "phase": "select"}
        write_json(STATE, record)
        refresh_bar()
        ready = canceled = False
        error = ""
        try:
            with sp.Popen(capture_command(mode, prefs, path), stderr=sp.PIPE, text=True, errors="replace") as proc:
                # systemd sends SIGINT to the entire unit, including the encoder.
                # Keep the supervisor alive to report the result and clear the bar.
                signal.signal(signal.SIGINT, lambda *_: None)
                for line in proc.stderr:
                    print(line, end="", file=sys.stderr, flush=True)
                    if not ready and 'new state: "streaming"' in line:
                        ready = True
                        record["phase"] = "active"
                        write_json(STATE, record)
                        refresh_bar()
                    if "canceled by the user" in line.lower():
                        canceled = True
                    if "error" in line.lower() and "(error: none)" not in line:
                        error = line.strip()
                result = proc.wait()
            canceled = canceled or (RUNTIME / "cancel").exists()
            if result and not canceled:
                raise RuntimeError(error or f"Capture exited with code {result}. See journalctl --user -u {UNIT}")
            if mode == "record" and ready and not canceled and path.is_file() and path.stat().st_size:
                notify("Recording saved", str(path))
        finally:
            if mode == "record" and path.is_file() and (canceled or not path.stat().st_size):
                path.unlink()
            for file in (STATE, PAUSED, REPLAY_RECORDING, RUNTIME / "cancel", RUNTIME / "portal-token"):
                file.unlink(missing_ok=True)
            refresh_bar()


def start(mode):
    binary("gpu-screen-recorder")
    binary("gsr-cli")
    # A named transient unit serializes starts and owns every capture process.
    cmd = ["systemd-run", "--user", "--collect", "--quiet", "--service-type=exec",
           "--unit=" + UNIT, "-p", "KillSignal=SIGINT", "-p", "TimeoutStopSec=15s",
           "-p", "UMask=0077", "-p", "PartOf=graphical-session.target"]
    for key in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "XDG_CONFIG_HOME", "PATH"):
        if key in os.environ:
            cmd.append("--setenv=" + key)
    sp.run(cmd + [str(HERE), "worker", mode], check=True)


def ipc(*args):
    reply = sp.run([binary("gsr-cli"), "-ipc", str(SOCKET), *args], capture_output=True, text=True, timeout=30)
    if reply.returncode:
        raise RuntimeError(reply.stderr.strip() or "Recorder control failed")
    return reply.stdout.strip()


def action(command):
    # Serializes pause toggles and stops even when a hotkey and Waybar are used together.
    with (RUNTIME / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = status()
        if not state:
            if command == "toggle":
                start("record")
            return
        if command == "toggle":
            command = "record-during-replay" if state["mode"] == "replay" and state["phase"] == "active" else "stop"
        if state["phase"] == "select":
            if command == "stop":
                (RUNTIME / "cancel").touch()
                sp.run(["systemctl", "--user", "stop", UNIT], check=True)
            return
        if command == "pause" and state["mode"] != "record":
            return
        if command == "clip" and state["mode"] != "replay":
            return
        if command == "record-during-replay":
            if REPLAY_RECORDING.exists():
                saved = ipc("stop-replay-recording")
                REPLAY_RECORDING.unlink(missing_ok=True)
                notify("Recording saved", saved)
            else:
                ipc("start-replay-recording")
                REPLAY_RECORDING.touch()
            refresh_bar()
            return
        if command == "stop" and REPLAY_RECORDING.exists():
            saved = ipc("stop-replay-recording")
            REPLAY_RECORDING.unlink(missing_ok=True)
            notify("Recording saved", saved)
        args = {"stop": ["stop"], "clip": ["save-replay"],
                "pause": ["set-paused", "false" if PAUSED.exists() else "true"]}[command]
        saved = ipc(*args)
        if command == "pause":
            if args[-1] == "true":
                PAUSED.touch()
            else:
                PAUSED.unlink(missing_ok=True)
            refresh_bar()
        if command == "clip":
            notify("Replay saved", saved)


def choose(title, items, message=""):
    command = ["rofi", "-dmenu", "-sync", "-no-custom", "-format", "i", "-p", title,
               "-theme", str(ROOT / "rofi/omarchy.rasi")]
    if message:
        command += ["-mesg", message]
    result = sp.run(command, input="\n".join(items) + "\n", text=True, stdout=sp.PIPE)
    if result.returncode == 0:
        return list(items)[int(result.stdout)]


def cameras():
    result = sp.run([binary("gpu-screen-recorder"), "--list-v4l2-devices"], capture_output=True, text=True, check=True)
    options = {"": "Off"}
    for device in re.findall(r"^(/dev/video\d+)\|", result.stdout, re.M):
        if device not in options:
            name = Path("/sys/class/video4linux") / Path(device).name / "name"
            options[device] = f"{name.read_text().strip()} ({device})" if name.exists() else device
    return options


def audio_devices(kind):
    result = sp.run([binary("gpu-screen-recorder"), "--list-audio-devices"], text=True, capture_output=True, check=True)
    devices = {"": "Follow system default"}
    for line in result.stdout.splitlines():
        name, sep, label = line.partition("|")
        if sep and not name.startswith("default_") and name.endswith(".monitor") == (kind == "output"):
            devices[name] = f"{label}  ·  {name}"
    return devices


def menu():
    with (RUNTIME / "menu.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        while True:
            state = status()
            if state:
                if state["phase"] == "select":
                    rows = {"Cancel capture": "stop"}
                    title = "Choose a source in the share picker"
                elif state["mode"] == "record":
                    rows = {"Stop and save": "stop", "Resume" if PAUSED.exists() else "Pause": "pause"}
                    title = "Recording paused" if PAUSED.exists() else "Recording in progress"
                else:
                    recording = REPLAY_RECORDING.exists()
                    rows = {"Save replay clip": "clip",
                            "Save recording · keep replay on" if recording else "Start recording too": "toggle",
                            "Save recording and turn off replay" if recording else "Turn off replay buffer": "stop"}
                    title = "Replay buffer is on"
                selection = choose("Recorder", rows, title)
                if selection:
                    action(rows[selection])
                return
            prefs = preferences()
            rows = {"Start recording": "record", "Start replay buffer": "replay"}
            labels = {"audio": "Audio", "fps": "Frame rate", "quality": "Quality", "format": "File type",
                      "cursor": "Pointer", "seconds": "Replay length", "camera": "Camera overlay"}
            for key, label in labels.items():
                value = OPTIONS[key][prefs[key]] if key in OPTIONS else (prefs[key] or "Off")
                rows[f"{label}    {value}"] = key
            if prefs["audio"] in ("desktop", "mix", "split"):
                rows["Desktop source    " + (prefs["output"] or "System default")] = "output"
            if prefs["audio"] in ("mic", "mix", "split"):
                rows["Microphone source    " + (prefs["input"] or "System default")] = "input"
            labels.update(output="Desktop audio source", input="Microphone source")
            rows["Open recordings folder"] = "folder"
            if shutil.which("obs"):
                rows["OBS Studio · scenes, filters and streaming"] = "obs"
            selection = choose("Recorder", rows, "Choose a display, window or region after starting.")
            if not selection:
                return
            key = rows[selection]
            if key in ("record", "replay"):
                start(key)
                return
            if key == "folder":
                folder = recordings()
                folder.mkdir(parents=True, exist_ok=True)
                sp.Popen(["xdg-open", str(folder)], start_new_session=True)
                return
            if key == "obs":
                if sp.run(["pgrep", "-u", str(os.getuid()), "-x", "obs"], stdout=sp.DEVNULL).returncode:
                    sp.run([str(HERE.with_name("obs-theme.py")), "--select"], check=True)
                os.execlp("obs", "obs", "--studio-mode")
            if key in ("input", "output"):
                choices = audio_devices(key)
            else:
                choices = cameras() if key == "camera" else OPTIONS[key]
            selection = choose(labels[key], choices.values())
            if selection:
                prefs[key] = next(k for k, value in choices.items() if value == selection)
                write_json(PREFS, prefs)


def main(args):
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    match args:
        case [] | ["menu"]: menu()
        case ["indicator"]: print(json.dumps(indicator()))
        case ["worker", ("record" | "replay") as mode]: worker(mode)
        case ["start", ("record" | "replay") as mode]: start(mode)
        case [("toggle" | "pause" | "clip" | "stop") as cmd]: action(cmd)
        case _: raise RuntimeError("Use menu, toggle, pause, clip, stop, or start record|replay.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, RuntimeError, sp.SubprocessError) as exc:
        notify("Screen Recorder", str(exc))
        sys.exit(1)
