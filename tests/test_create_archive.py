from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile


archive = runpy.run_path(str(Path(__file__).resolve().parents[1] / "config/hypr/create-archive"))


@unittest.skipUnless(shutil.which("bsdtar"), "requires libarchive")
class CreateArchiveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "-test file.txt"
        self.source.write_text("hello")

    def choose(self, paths, *answers):
        prompt = Mock(side_effect=answers)
        main = archive["main"]
        with (patch.dict(main.__globals__, prompt=prompt),
              patch.object(shutil, "which", return_value=None)):
            main(paths)
        return prompt

    def test_automatic_extension_and_no_overwrite(self):
        old = self.folder / "-test file.zip"
        old.write_text("keep")
        prompt = self.choose([self.source], "0", "../other", "-test file.zip", "new name.ZIP")
        self.assertEqual(prompt.call_args_list[1].kwargs["initial"], "-test file (2)")
        self.assertEqual(old.read_text(), "keep")
        with zipfile.ZipFile(self.folder / "new name.zip") as result:
            self.assertEqual(result.read("./-test file.txt"), b"hello")

    def test_formats_with_mixed_selection(self):
        directory = self.folder / "@project"
        directory.mkdir()
        (directory / ".hidden").touch()
        for i, ext in enumerate(archive["FORMATS"]):
            with self.subTest(ext=ext):
                self.choose([directory, self.source], str(i), "Archive")
                names = subprocess.check_output(["bsdtar", "-tf", self.folder / ("Archive" + ext)], text=True)
                self.assertIn("@project/.hidden", names)
                self.assertIn(self.source.name, names)

    def test_cancel_and_failed_compression_leave_no_output(self):
        self.choose([self.source], None)
        self.choose([self.source], "0", None)
        with self.assertRaises(subprocess.CalledProcessError):
            self.choose([self.folder / "missing"], "0", "Bad")
        self.assertEqual(list(self.folder.iterdir()), [self.source])
