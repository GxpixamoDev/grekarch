"""GreakArch power plans and on-demand maintenance for the current desktop."""
import argparse
import errno
import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "grekarch"
PLAN = STATE / "ultimate-game-mode.json"
PPD = "org.freedesktop.UPower.PowerProfiles"
BUS = [PPD, "/org/freedesktop/UPower/PowerProfiles", PPD]
MIB = 1024 ** 2


def command(*args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or f"{args[0]} failed")
    return result.stdout.strip()


def property_value(name):
    return json.loads(command("busctl", "--system", "--json=short", "get-property", *BUS, name))["data"]


def profiles():
    return [item["Profile"]["data"] for item in property_value("Profiles")]


def set_profile(profile):
    command("busctl", "--system", "set-property", *BUS, "ActiveProfile", "s", profile)
    if property_value("ActiveProfile") != profile:
        raise RuntimeError(f"The power service did not activate {profile}.")


def save_plan(previous):
    with NamedTemporaryFile(mode="w", dir=STATE, delete=False) as f:
        json.dump({"previous": previous}, f)
    os.replace(f.name, PLAN)


def refresh_desktop():
    if os.getenv("HYPRLAND_INSTANCE_SIGNATURE"):
        command("hyprctl", "reload", "config-only")


def restore(requested=None):
    previous = json.loads(PLAN.read_text())["previous"] if PLAN.exists() else None
    if requested:
        set_profile(requested)
    elif previous and property_value("ActiveProfile") == "performance":
        set_profile(previous)
    had_plan = PLAN.exists()
    PLAN.unlink(missing_ok=True)
    try:
        refresh_desktop()
    except (OSError, RuntimeError):
        if had_plan:
            save_plan(previous)
        raise


def select_plan(selection):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "power.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if selection == "restore":
            if PLAN.exists():
                restore()
            return "Ultimate Game Mode is off."
        if selection != "game":
            if selection not in profiles():
                raise ValueError(f"The system does not offer the {selection} profile.")
            restore(selection)
            return f"Power profile set to {selection}."
        try:
            supported = "performance" in profiles()
        except (RuntimeError, OSError):
            supported = False
        if not supported and not os.getenv("HYPRLAND_INSTANCE_SIGNATURE"):
            raise ValueError("This session has neither a hardware performance profile nor Hyprland effects to tune.")
        active = property_value("ActiveProfile") if supported else None
        created = not PLAN.exists()
        if created:
            # Save the original selection before changing anything, including across a reboot.
            save_plan(active if active != "performance" else None)
        elif supported and active != "performance":
            # The daemon or the user selected a different profile since the last activation.
            save_plan(active)
        try:
            if supported and active != "performance":
                set_profile("performance")
            refresh_desktop()
        except (RuntimeError, OSError):
            if created:
                # Remove the pending override even if the compositor is unreachable.
                if active and active != "performance" and property_value("ActiveProfile") == "performance":
                    set_profile(active)
                PLAN.unlink(missing_ok=True)
            raise
        result = ("Hardware performance profile selected." if supported else
                  "Hardware performance profile unavailable. Applied the desktop settings only.")
        if os.getenv("HYPRLAND_INSTANCE_SIGNATURE"):
            result += " Animations, blur and shadows disabled."
        return result


def reclaim(group):
    stats = dict(line.split() for line in (group / "memory.stat").read_text().splitlines())
    before = int(stats["inactive_file"])
    amount = min(256 * MIB, before // 2)
    if amount < MIB:
        return "There is less than 2 MiB of inactive file cache. Nothing to reclaim."
    try:
        (group / "memory.reclaim").write_text(f"{amount} swappiness=0\n")
    except PermissionError:
        raise ValueError("Your session has no delegated permission to reclaim its cache.") from None
    except OSError as error:
        if error.errno == errno.EINVAL:
            raise ValueError("This kernel does not support file-cache reclaim with swappiness=0.") from None
        if error.errno != errno.EAGAIN:
            raise
    after = dict(line.split() for line in (group / "memory.stat").read_text().splitlines())
    difference = max(0, before - int(after["inactive_file"])) // MIB
    return f"Requested {amount // MIB} MiB. Inactive file cache decreased by {difference} MiB during the request."


def clean_memory():
    path = command("systemctl", "--user", "show", "--property=ControlGroup", "--value")
    if not path.startswith("/") or Path(path).name != f"user@{os.getuid()}.service":
        raise ValueError("Could not find your systemd user session.")
    group = Path("/sys/fs/cgroup") / path.lstrip("/")
    if not (group / "memory.reclaim").exists():
        raise ValueError("Your session does not provide cgroup v2 memory reclaim.")
    return reclaim(group)


def trim_ssd():
    command("systemctl", "start", "fstrim.service")
    return "SSD trim request completed for supported mounted filesystems."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["game", "restore", "balanced", "power-saver", "performance", "reclaim", "trim"])
    args = parser.parse_args()
    try:
        if args.action == "reclaim":
            print(clean_memory())
        elif args.action == "trim":
            print(trim_ssd())
        else:
            print(select_plan(args.action))
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
