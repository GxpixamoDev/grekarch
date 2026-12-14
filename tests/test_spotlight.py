import concurrent.futures
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "config/hypr/spotlight"))
from search import ACTIONS, Result, calculate, recent_files, results, save_note


class SpotlightTest(unittest.TestCase):
    def test_arithmetic_and_conversions(self):
        for query, expected in [("(48+12)/4", "15"), ("= 2^3", "8"), ("2×3−1", "5"),
                                ("5 km to mi", "3.10685596119 mi"), ("1 in in cm", "2.54 cm")]:
            with self.subTest(query=query):
                self.assertEqual(calculate(query), expected)
        for query in ("2/0", "3 kg to km", "2 ** 9999999", "__import__('os')", "1j", "3+"):
            self.assertIsNone(calculate(query))

    def test_search_and_capture(self):
        app = Result("Music", "Application", None, "app", None)
        window = Result("Morning playlist", "Window · Music", None, "window", "0x1")
        catalog = [*ACTIONS, window, app]
        self.assertEqual(results("music", catalog), [app, window])
        self.assertEqual(results("music playlist", catalog), [window])
        self.assertEqual(results("note Bring USB-C", catalog)[0].value, "Bring USB-C")
        self.assertEqual(results("note ", catalog), [])
        self.assertEqual(results("5 + 4", catalog)[0].kind, "copy")
        self.assertEqual(results("Open Notes", catalog)[0].kind, "notes")

    def test_file_results_and_quick_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            notes = root / "Documents" / "GreakArch Notes.md"
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda i: save_note(notes, f"Entry {i}"), range(8)))
            self.assertEqual(notes.read_text().count("# Quick Notes"), 1)
            self.assertEqual(notes.read_text().count(" · Entry "), 8)
            self.assertEqual(results(str(notes), [])[0].value, notes)
            bookmarks = root / "recent.xbel"
            bookmarks.write_text('<xbel><bookmark href="https://example.org/" /><bookmark href="file:///home/u/.hidden"/>'
                                 '<bookmark href="file:///home/u/My%20Document" /></xbel>')
            self.assertEqual([r.title for r in recent_files(bookmarks)], ["My Document"])
            bookmarks.write_text("<broken")
            self.assertEqual(recent_files(bookmarks), [])
