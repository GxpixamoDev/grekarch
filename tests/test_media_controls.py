import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "config/hypr"))
import media_controls as media


class MediaControls(unittest.TestCase):
    def test_backlight_without_brightnessctl_and_minimum_above_zero(self):
        with tempfile.TemporaryDirectory() as temp:
            device = Path(temp) / "panel"
            device.mkdir()
            (device / "max_brightness").write_text("200")
            with patch.object(media, "backlight_device", return_value=device), \
                 patch("shutil.which", return_value=None), patch("subprocess.run") as call:
                for start, action, target in [(100, "up", 110), (199, "up", 200), (1, "down", 1)]:
                    (device / "brightness").write_text(str(start))
                    media.brightness(action)
                    self.assertEqual(call.call_args.args[0][-4:], ["ssu", "backlight", "panel", str(target)])

    def test_channel_and_mute_state_follow_wireplumber(self):
        with patch("subprocess.run") as change, patch("subprocess.check_output") as read:
            read.return_value = "Volume: 0.65\n"
            self.assertEqual(media.audio("volume", "up"), ("Volume  65%", 65))
            self.assertEqual(change.call_args.args[0], ["wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", "5%+"])
            read.return_value = "Volume: 0.95 [MUTED]\n"
            self.assertEqual(media.audio("mic", "mute"), ("Microphone muted", 0))
            self.assertEqual(change.call_args.args[0][-2:], ["@DEFAULT_AUDIO_SOURCE@", "toggle"])

    def test_meter_uses_current_wallpaper_and_replaces_previous_meter(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, XDG_CONFIG_HOME=temp):
            palette = Path(temp) / "themes/current/waybar.css"
            palette.parent.mkdir(parents=True)
            with patch("shutil.which", return_value="/bin/notify-send"), patch("subprocess.run") as run:
                for accent in ("#aabbcc", "#cc9955"):
                    palette.write_text(f"@define-color accent {accent};\n")
                    media.notify("Brightness  60%", 60)
                    arguments = run.call_args.args[0]
                    self.assertIn("int:value:60", arguments)
                    self.assertIn("string:x-dunst-stack-tag:grekarch-media", arguments)
                    self.assertIn("string:hlcolor:" + accent, arguments)

    def test_active_island_handles_supported_meters(self):
        with patch("subprocess.check_output", return_value=b'{"eDP":{"levels":{"2":[{"namespace":"tide-island"}]}}}'):
            with patch("shutil.which", return_value=None):
                self.assertTrue(media.island_shows_level("volume"))
                self.assertFalse(media.island_shows_level("brightness"))
            with patch("shutil.which", return_value="/usr/bin/brightnessctl"):
                self.assertTrue(media.island_shows_level("brightness"))
            self.assertFalse(media.island_shows_level("mic"))
