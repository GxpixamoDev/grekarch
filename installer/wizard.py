#!/usr/bin/env python3
"""GreakArch live installer. All disk operations belong to Arch Linux archinstall."""
import argparse
import curses
import fcntl
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile

from archhelix import (Back, Problem, account, disk_label, edit_zone, region_defaults,
                       setup_network, storage, validate_selection, GEO_MIRROR)


ROOT = Path(__file__).resolve().parents[1]
STAGED = "/usr/local/share/grekarch"


def configuration(user, host, zone, mirrors, plan, token, nm=False):
    packages = []
    for manifest in ("arch.txt", "desktop-arch.txt"):
        packages.extend((ROOT / "packages" / manifest).read_text().split())
    urls = [url for group in mirrors.values() for url in group] + [GEO_MIRROR]
    network = "nm" if nm else "iso"
    services = ["bluetooth", "greetd"] + (["NetworkManager"] if nm else ["iwd", "systemd-networkd", "systemd-resolved"])
    config = {
        "hostname": host, "timezone": zone, "ntp": True, "kernels": ["linux"],
        "mirror_config": {"custom_servers": [{"url": url} for url in dict.fromkeys(urls)]},
        "network_config": {"type": network}, "audio_config": {"audio": "pipewire"},
        "bootloader_config": {"bootloader": plan.boot, "uki": False, "removable": False},
        "profile_config": {"profile": {"main": "Desktop", "details": ["Hyprland"]},
                           "gfx_driver": "All open-source", "greeter": None},
        "packages": list(dict.fromkeys(packages)), "services": services,
        "custom_commands": [shlex.join(["bash", STAGED + "/installer/finish", user, token])],
        "swap": {"enabled": True, "algorithm": "zstd"},
    }
    if plan.config:
        config["disk_config"] = plan.config
    return config


def launch(ui, user, host, password_hash, zone, mirrors, plan, dry_run):
    token = secrets.token_hex(16)
    nm = subprocess.run(["systemctl", "is-active", "--quiet", "NetworkManager.service"]).returncode == 0
    config = configuration(user, host, zone, mirrors, plan, token, nm)
    validate_selection(plan)
    with tempfile.TemporaryDirectory(prefix="grekarch-", dir="/run") as temp:
        run = Path(temp)
        for name, data in [("config", config), ("credentials", {"users": [{"username": user, "sudo": True,
                               "groups": [], "enc_password": password_hash}]})]:
            with open(run / name, "x", opener=lambda p, f: os.open(p, f, 0o600)) as file:
                json.dump(data, file)
        # archinstall leaves the target mounted. It must live outside the auto-cleaned directory.
        mount = Path(tempfile.mkdtemp(prefix="grekarch-target-", dir="/run"))
        args = ["archinstall", "--config", str(run / "config"), "--creds", str(run / "credentials"),
                "--plugin", str(ROOT / "installer/arch_plugin.py"), "--mountpoint", str(mount), "--advanced"]
        if plan.config:
            args.append("--silent")
        if dry_run:
            args.append("--dry-run")
        try:
            rc = ui.external(args)
            if rc:
                raise Problem(f"archinstall exited with status {rc}. Check /var/log/archinstall/install.log.")
            if not dry_run:
                marker = mount / "var/lib/grekarch/installed"
                if not marker.is_file() or marker.read_text().strip() != token or not (mount / "etc/fstab").is_file():
                    raise Problem("Installation was cancelled or the desktop setup did not finish. Check /var/log/archinstall/install.log before rebooting.")
        finally:
            # Keep a mounted target intact for inspection and the live ISO's shutdown.
            if not mount.is_mount() and not any(mount.iterdir()):
                mount.rmdir()


def wizard(ui, preview, dry_run):
    user, host, hashed = "", "grekarch", ""
    plan, zone, mirrors = None, "", {}
    stage = 0
    while True:
        try:
            if stage == 0:
                ui.notice("Set up GreakArch", "Install Arch Linux with the Aegean desktop. The new system will reuse the live ISO’s network settings." +
                          (" This preview uses a sample disk." if preview else " You will review storage before any disk changes."))
                setup_network(ui, preview)
            elif stage == 1:
                user, host, hashed = account(ui, (user, host, hashed))
            elif stage == 2:
                if not zone:
                    ui.status("Installation region", "Checking the time zone and Arch mirrors…")
                    zone, mirrors = region_defaults(preview)
                choice = ui.menu("Installation region", f"Time zone: {zone}\nPackage mirror: {next(iter(mirrors), 'Arch geographic mirror')}",
                                 ["Use these settings", "Change time zone", "Use Arch geographic mirror"])
                if choice == 1:
                    zone = edit_zone(ui, zone)
                    continue
                if choice == 2:
                    mirrors = {}
                    continue
            elif stage == 3:
                plan = storage(ui, preview, preview or Path("/sys/firmware/efi").is_dir())
            else:
                action = "Finish preview" if preview else ("Simulate installation" if dry_run else
                          ("Install GreakArch" if plan.config else "Open Arch storage editor"))
                details = [f"{user} @ {host}  |  {zone}", "Hyprland, wallpaper themes and ISO networking."]
                if plan.disk:
                    details.append(disk_label(plan.disk))
                details.append(plan.description)
                choice = ui.menu("Review installation", "\n".join(details), [action, "Edit storage", "Exit"])
                if choice == 2:
                    return
                if choice == 1:
                    stage = 3
                    continue
                if preview:
                    ui.notice("Preview complete", "The live installer would now apply these settings and install the GreakArch desktop.")
                    return
                if plan.config and not dry_run:
                    device = plan.disk["path"]
                    answer = ui.field("Confirm storage changes", plan.description + f"\nType {device} to start installing.")
                    if answer != device:
                        continue
                launch(ui, user, host, hashed, zone, mirrors, plan, dry_run)
                ui.notice("Simulation complete" if dry_run else "GreakArch is installed",
                          "The Arch installer finished its dry run." if dry_run else
                          "Close the wizard, remove the installation medium and reboot. Sign in with the account you just created.")
                return
            stage += 1
        except Back:
            if stage == 0:
                return
            stage -= 1
        except (OSError, ValueError, subprocess.SubprocessError, Problem) as exc:
            ui.notice("Installation needs attention", str(exc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--preview", action="store_true")
    group.add_argument("--arch", action="store_true")
    group.add_argument("--arch-dry-run", action="store_true")
    args = parser.parse_args()
    lock = None
    if not args.preview:
        if os.geteuid() or not Path("/run/archiso").is_dir() or os.uname().machine != "x86_64":
            parser.error("Boot the official Arch Linux x86_64 ISO to install, or choose --preview.")
        if not shutil.which("archinstall"):
            parser.error("archinstall is required on the ISO.")
        lock = open("/run/grekarch-installer.lock", "a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Another GreakArch installer is running.")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error("Open GreakArch in an interactive terminal.")
    from tui import Screen
    try:
        curses.wrapper(lambda window: wizard(Screen(window, args.preview), args.preview, args.arch_dry_run))
    except (Back, KeyboardInterrupt):
        pass
    finally:
        if lock:
            lock.close()


if __name__ == "__main__":
    main()
