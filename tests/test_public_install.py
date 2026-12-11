"""Portable installer and hardware regressions. Run with python3 -m unittest discover -s tests."""
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]


class Installation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        scratch = Path(self.temp.name)
        self.home = scratch / "different user"
        self.config = self.home / "profile config"
        self.state = scratch / "state"
        self.runtime = scratch / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.env = {**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.config),
                    "XDG_STATE_HOME": str(self.state), "XDG_DATA_HOME": str(scratch / "data"),
                    "XDG_RUNTIME_DIR": str(self.runtime), "XDG_CACHE_HOME": str(scratch / "cache")}
        for var in ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
            self.env.pop(var, None)

    def command(self, *args):
        return subprocess.check_output(args, env=self.env, text=True, stderr=subprocess.STDOUT)

    def install(self, action):
        return self.command(REPO / "install.sh", action)

    def test_wallpaper_menu_opens_the_collection_in_files(self):
        self.install("--apply")
        commands = self.runtime / "bin"
        commands.mkdir()
        for name, body in {
            "rofi": "awk '/^Open wallpaper folder$/ { print NR - 1 }'",
            "cutefish-filemanager": 'printf "%s\\n" "$@"',
        }.items():
            script = commands / name
            script.write_text("#!/bin/sh\n" + body + "\n")
            script.chmod(0o755)
        self.env["PATH"] = str(commands) + os.pathsep + self.env["PATH"]
        current = self.config / "themes/current/wallpaper"
        before = current.resolve()
        folder = self.command(self.config / "hypr/wallpaper", "--menu").strip()
        self.assertEqual(folder, str(self.config / "wallpapers"))
        self.assertTrue((Path(folder) / "bundled").is_dir())
        self.assertEqual(current.resolve(), before)

    def test_start_learn_prefers_the_docs_host_and_falls_back_to_the_guide(self):
        self.install("--apply")
        commands = self.runtime / "bin"
        commands.mkdir()
        primary = "https://docs.grekarch.playhelium.click/"
        mirror = "https://grekarch.playhelium.click/guide/"
        scripts = {
            "rofi": "awk '/Learn$/ { print NR - 1 }'",
            "curl": 'printf "%s\\n" "$@" > "$XDG_RUNTIME_DIR/probe"\nexit "$PROBE_STATUS"',
            "xdg-open": 'printf "%s\\n" "$1"',
        }
        for name, body in scripts.items():
            executable = commands / name
            executable.write_text("#!/bin/sh\n" + body + "\n")
            executable.chmod(0o755)
        self.env["PATH"] = str(commands) + os.pathsep + self.env["PATH"]
        for status, url in [("0", primary), ("60", mirror)]:
            with self.subTest(status=status):
                self.env["PROBE_STATUS"] = status
                self.assertEqual(self.command(self.config / "hypr/desktop", "menu").strip(), url)
                self.assertIn(primary, (self.runtime / "probe").read_text().splitlines())

    def test_start_logo_follows_waybar_when_the_wallpaper_changes(self):
        self.install("--apply")
        previous = None
        for wallpaper in ("blue-hour", "ember"):
            self.command(self.config / "hypr/wallpaper", "--prepare", self.config / f"wallpapers/bundled/{wallpaper}.png")
            palette = (self.config / "themes/current/waybar.css").read_text()
            colors = dict(re.findall(r"@define-color (\w+) (#[a-f0-9]{6});", palette))
            path = Path(json.loads(self.command(self.config / "rofi/start-logo")))
            svg = ET.parse(path).getroot()
            peak = svg.find(".//*[@id='peak']")[0].get("fill")
            laurel = svg.find(".//*[@id='laurel']").get("fill")
            self.assertEqual((peak, laurel), (colors["accent"], colors["secondary"]))
            facet = svg.find(".//*[@class='warning']").get("fill")
            background = bytes.fromhex(colors["background"][1:])
            expected = bytes(round(.75 * a + .25 * b) for a, b in zip(bytes.fromhex(peak[1:]), background))
            self.assertEqual(facet, "#" + expected.hex())
            self.assertNotEqual(previous, (peak, laurel))
            previous = (peak, laurel)

    def test_preview_apply_update_restore(self):
        self.install("--dry-run")
        self.assertFalse(self.home.exists())
        self.assertFalse(self.state.exists())
        old = self.home / "old bar"
        old.mkdir(parents=True)
        (old / "my-style.css").write_text("old bar")
        self.config.mkdir()
        (self.config / "waybar").symlink_to(old)
        hypr = self.config / "hypr"
        hypr.mkdir()
        (hypr / "local.lua").write_text("-- personal overrides\n")
        (hypr / "hyprland.lua").write_text("-- previous config\n")
        self.install("--apply")
        self.assertIn("Already installed", self.install("--apply"))
        self.assertTrue((self.config / "themes/current/wallpaper").is_file())
        self.assertTrue(os.access(hypr / "desktop", os.X_OK))
        for path in self.config.rglob("*"):
            if path.is_symlink():
                self.assertTrue(path.resolve(strict=True).is_relative_to(self.config))
        if shutil.which("Hyprland"):
            checked = self.command("Hyprland", "--verify-config", "--config", hypr / "hyprland.lua")
            self.assertIn("config ok", checked)
        # Import from outside the config root, as a recipient would after downloading an image.
        photo = self.home / "my picture.png"
        shutil.copy2(self.config / "wallpapers/bundled/ember.png", photo)
        previous = (self.config / "themes/current/waybar.css").read_text()
        self.command(hypr / "wallpaper", "--prepare", photo)
        selected = (self.config / "themes/current/wallpaper").resolve()
        self.assertEqual(selected.parent, self.config / "wallpapers/custom")
        theme = self.config / "themes/current"
        css = theme / "waybar.css"
        palette = css.read_text()
        self.assertNotEqual(previous, palette)
        secondary = next(line.split()[1] for line in (theme / "kitty.conf").read_text().splitlines()
                         if line.startswith("color5 "))
        definition = f"@define-color secondary {secondary};\n"
        self.assertIn(definition, palette)
        css.write_text(palette.replace(definition, ""))  # Simulate an older cached theme.
        self.command(hypr / "wallpaper", "--prepare", selected)
        self.assertEqual(css.read_text(), palette)
        self.assertTrue((self.config / "waybar/greakarch-symbolic.svg").samefile(self.config / "grekarch/emblem-16.svg"))
        self.assertIn("Already installed", self.install("--apply"))
        self.assertEqual(selected, (self.config / "themes/current/wallpaper").resolve())
        (self.config / "kitty/kitty.conf").write_text("post-install edit")
        self.install("--restore")
        self.assertTrue((self.config / "waybar").is_symlink())
        self.assertEqual((hypr / "hyprland.lua").read_text(), "-- previous config\n")
        self.assertEqual((hypr / "local.lua").read_text(), "-- personal overrides\n")
        self.assertEqual((old / "my-style.css").read_text(), "old bar")
        self.assertTrue(selected.is_file())
        self.assertTrue(any(p.is_file() and not p.is_symlink() and p.read_bytes() == b"post-install edit"
                            for p in self.state.glob("hypr-desktop/*/*/after/*")))

    def test_rollback_multiple_installations(self):
        self.install("--apply")
        target = self.config / "kitty/kitty.conf"
        target.write_text("local changes")
        self.install("--apply")
        self.install("--restore")
        self.assertEqual(target.read_text(), "local changes")
        self.install("--restore")
        self.assertFalse(target.exists())

    @unittest.skipUnless(shutil.which("lua"), "Lua executable unavailable")
    def test_generic_monitor_and_per_display_scaling(self):
        self.install("--apply")
        (self.config / "hypr/desktop-preferences").write_text("scale:HDMI-A-2=1.5\nscale:eDP-2=1\n")
        # Record monitor rules emitted while the actual Lua profile loads.
        lua = """
        hl = setmetatable({dsp = {}}, {__index=function() return function() end end})
        local function stub() end
        hl.dsp = setmetatable({window=setmetatable({}, {__index=function() return stub end}),
                               workspace=setmetatable({}, {__index=function() return stub end})},
                               {__index=function() return stub end})
        hl.monitor = function(m) print(m.output .. '|' .. m.mode .. '|' .. m.scale) end
        dofile(os.getenv('XDG_CONFIG_HOME') .. '/hypr/hyprland.lua')
        """
        output = self.command("lua", "-e", lua)
        self.assertEqual(output.splitlines(), ["|preferred|auto", "HDMI-A-2|preferred|1.5", "eDP-2|preferred|1"])


class StartLayout(unittest.TestCase):
    def test_every_home_action_fits_and_the_centered_logo_is_pixel_aligned(self):
        layout = runpy.run_path(str(REPO / "config/rofi/start-logo"))["home_style"]
        for count in (10, 13):
            for width, height in ((1920, 1043), (854, 443), (319, 475)):
                with self.subTest(count=count, width=width):
                    theme = layout(count, (width, height), '"example.svg"')
                    lines, columns = map(int, re.search(r"lines: (\d+); columns: (\d+);", theme).groups())
                    panel = int(re.search(r"width: (\d+)px;", theme)[1])
                    self.assertGreaterEqual(lines * columns, count)
                    self.assertEqual(panel % 2, 0)
                    self.assertLess(panel, width)
                    if width == 854:
                        self.assertEqual(columns, 2)


class BarLayout(unittest.TestCase):
    def test_laptop_desktop_and_peripheral_batteries(self):
        layout = runpy.run_path(str(REPO / "config/waybar/launch"))["layout"]
        template = REPO / "config/waybar/config.jsonc"
        with tempfile.TemporaryDirectory() as folder:
            sys_class = Path(folder)
            desktop = layout(template, sys_class, False)
            self.assertNotIn("battery", desktop["modules-right"])
            self.assertEqual(desktop["modules-center"], ["clock"])
            compact = layout(template, sys_class, False, icons=False, compact=True)
            self.assertNotIn("cpu", compact["modules-right"])
            self.assertIn("clock", compact["modules-right"])
            self.assertEqual(compact["network"]["format-ethernet"], "LAN")
            self.assertEqual(compact["modules-left"][0], "custom/apps")
            self.assertEqual(compact["custom/apps"], desktop["custom/apps"])
            battery = sys_class / "power_supply/battery_1"
            battery.mkdir(parents=True)
            (battery / "type").write_text("Battery\n")
            (battery / "scope").write_text("Device\n")
            self.assertNotIn("battery", layout(template, sys_class, False)["modules-right"])
            (battery / "scope").write_text("System\n")
            laptop = layout(template, sys_class, True)
            self.assertIn("battery", laptop["modules-right"])
            self.assertFalse(laptop["modules-center"])
            self.assertEqual(laptop["bluetooth"]["format-no-controller"], "")


if __name__ == "__main__":
    unittest.main()
