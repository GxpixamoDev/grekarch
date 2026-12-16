import concurrent.futures
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "config/hypr/spotlight"))
import spotlight
from search import calculate, save_note, web_url


class SpotlightTest(unittest.TestCase):
    def test_closed_display_returns_no_selection(self):
        with patch.object(spotlight.subprocess, "run") as run:
            run.return_value = spotlight.subprocess.CompletedProcess(["rofi"], 0, stdout="")
            self.assertIsNone(spotlight.choose([]))

    def test_arithmetic_and_conversions(self):
        for query, expected in [("(48+12)/4", "15"), ("= 2^3", "8"), ("2×3−1", "5"),
                                ("5 km to mi", "3.10685596119 mi"), ("1 in in cm", "2.54 cm")]:
            with self.subTest(query=query):
                self.assertEqual(calculate(query), expected)
        for query in ("2/0", "3 kg to km", "2 ** 9999999", "__import__('os')", "1j", "3+"):
            self.assertIsNone(calculate(query))

    def test_web_destinations(self):
        self.assertIsNone(web_url("  "))
        self.assertEqual(web_url(" arch & C++ "), "https://www.google.com/search?q=arch+%26+C%2B%2B")
        for address in ("github.com", "docs.example.org/a?q=one&x=2#top", "127.0.0.1:3000", "localhost:8080"):
            self.assertEqual(web_url(address), "https://" + address)
        for address in ("http://localhost:8000/", "https://example.org/path"):
            self.assertEqual(web_url(address), address)
        for text in ("file:///tmp/file", "javascript:alert(1)", "example.org:badport", "https://[bad"):
            self.assertTrue(web_url(text).startswith("https://www.google.com/search?q="))

    def run_picker(self, *choices):
        app = Mock()
        app.get_display_name.return_value = "Music"
        hidden = Mock()
        hidden.should_show.return_value = False
        with (patch.object(spotlight, "Gio") as gio,
              patch.object(spotlight, "choose", side_effect=[*choices, None]) as choose,
              patch.object(spotlight.subprocess, "Popen") as browser):
            gio.AppInfo.get_all.return_value = [app, hidden]
            spotlight.main()
            self.assertEqual(choose.call_args_list[0].args[0], [app])
        return app, browser

    def test_only_app_results(self):
        app, browser = self.run_picker((0, "mus"))
        app.launch.assert_called_once_with([], None)
        browser.assert_not_called()
        app, browser = self.run_picker((-1, __file__), (-1, "recent.txt"), (-1, "github.com"))
        app.launch.assert_not_called()
        browser.assert_not_called()

    def test_explicit_search_overrides_app_selection(self):
        app, browser = self.run_picker((0, "search:"), (-1, "Search: arch linux"))
        app.launch.assert_not_called()
        browser.assert_called_once_with(["xdg-open", "https://www.google.com/search?q=arch+linux"],
                                        start_new_session=True)
        app, browser = self.run_picker((0, "search:example.com"))
        app.launch.assert_not_called()
        browser.assert_called_once_with(["xdg-open", "https://example.com"], start_new_session=True)

    def test_quick_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            notes = root / "Documents" / "GreakArch Notes.md"
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda i: save_note(notes, f"Entry {i}"), range(8)))
            self.assertEqual(notes.read_text().count("# Quick Notes"), 1)
            self.assertEqual(notes.read_text().count(" · Entry "), 8)
