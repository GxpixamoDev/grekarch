"""Storage, release staging and GUI-independent live installation regressions."""
import os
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
