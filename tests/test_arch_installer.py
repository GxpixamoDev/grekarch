"""Storage, release staging and GUI-independent live installation regressions."""
import json
import os
import shutil
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import archhelix
import arch_plugin
import tui


class Selection:
    def __init__(self, choice=0):
        self.choice = choice

    def menu(self, title, body, options, **kwargs):
        return self.choice if title == "Storage layout" else 0

    def field(self, *args):
        return "all"


class ArchInstallation(unittest.TestCase):
    def test_front_door_rejects_installed_system(self):
        if Path("/run/archiso").exists():
            self.skipTest("running on live media")
        for entry in ("installer/live", "publishing/install.in"):
            p = subprocess.run(["bash", str(ROOT / entry), "--arch"], capture_output=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(b"Arch", p.stderr)
            self.assertNotIn(b"Downloading", p.stderr)

    def test_storage(self):
        targets = [archhelix.storage(Selection(mode), True, True) for mode in range(4)]
        for idx, plan in enumerate(targets[:3]):
            disk = plan.config["device_modifications"][0]
            self.assertEqual(disk["wipe"], idx == 2)
            self.assertEqual(sum(p["mountpoint"] == "/" for p in disk["partitions"]), 1)
        self.assertEqual(targets[1].config["device_modifications"][0]["partitions"][1]["status"], "existing")
        self.assertIsNone(targets[3].config)
        disk = archhelix.demo_disk()
        disk["children"][0]["mountpoints"] = ["/run/archiso/bootmnt"]
        self.assertFalse(archhelix.eligible(disk))
        with patch.object(archhelix, "disks", return_value=[]), self.assertRaises(archhelix.Problem):
            archhelix.validate_selection(targets[2])

    def test_wallpaper_console_palette(self):
        palette = json.loads((ROOT / "installer/palette.json").read_text())
        values = [int(palette[key][1:], 16) for key in ("background", "accent", "foreground", "muted")]
        with patch.object(tui.curses, "COLORS", 1 << 24, create=True):
            self.assertEqual(tui.theme_colors(), values)
        with (patch.object(tui.curses, "COLORS", 8, create=True),
              patch.object(tui.curses, "can_change_color", return_value=True),
              patch.object(tui.curses, "tigetstr", return_value=b"reset"),
              patch.object(tui.curses, "init_color") as set_slot):
            slots = tui.theme_colors()
            self.assertEqual(len(set(slots)), 4)
            for call, color in zip(set_slot.call_args_list, values, strict=True):
                self.assertEqual(call.args[1:], tuple((v * 1000 + 254) // 255 for v in color.to_bytes(3, "big")))

    @unittest.skipUnless(shutil.which("gio"), "GIO desktop launcher required")
    def test_instagram_desktop_launcher(self):
        with tempfile.TemporaryDirectory(prefix="grekarch launcher ") as work:
            home = Path(work)
            config = home / "custom config"
            command = config / "grekarch/instagram"
            command.parent.mkdir(parents=True)
            command.write_text('#!/bin/sh\ntouch "$HOME/opened"\n')
            command.chmod(0o755)
            subprocess.run(["gio", "launch", str(ROOT / "installer/grekarch-instagram.desktop")],
                           env={**os.environ, "HOME": work, "XDG_CONFIG_HOME": str(config)}, check=True)
            for _ in range(40):
                if (home / "opened").exists():
                    break
                time.sleep(0.05)
            self.assertTrue((home / "opened").is_file())

    def test_network_profile_permissions(self):
        with tempfile.TemporaryDirectory() as work:
            source, dest = Path(work)/"live", Path(work)/"target"
            source.mkdir()
            (source/"example.psk").write_text("fixture")
            (source/"linked.psk").symlink_to(source/"example.psk")
            (source/"other.txt").touch()
            arch_plugin.copy_profiles(source, dest, {".psk"})
            self.assertEqual([p.name for p in dest.iterdir()], ["example.psk"])
            self.assertEqual((dest/"example.psk").stat().st_mode & 0o777, 0o600)
            self.assertEqual((dest/"example.psk").read_text(), "fixture")

    def test_archinstall_settings(self):
        import wizard
        plan = archhelix.storage(Selection(2), True, True)
        cfg = wizard.configuration("demo", "grekarch", "UTC", {}, plan, "a"*32)
        self.assertEqual(cfg["network_config"], {"type": "iso"})
        self.assertTrue({"iwd", "systemd-networkd", "systemd-resolved", "greetd"} <= set(cfg["services"]))
        nm = wizard.configuration("demo", "grekarch", "UTC", {}, plan, "a"*32, True)
        self.assertEqual(nm["network_config"], {"type": "nm"})
        self.assertNotIn("systemd-networkd", nm["services"])
        self.assertEqual(len(cfg["packages"]), len(set(cfg["packages"])))
        self.assertTrue({"hyprland", "waybar", "webkitgtk-6.0", "npm", "greetd"} <= set(cfg["packages"]))
        self.assertIn("installer/finish demo ", cfg["custom_commands"][0])


if __name__ == "__main__":
    unittest.main()
