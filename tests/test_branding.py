from pathlib import Path
import runpy
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
apply = runpy.run_path(str(REPO / "installer/brand-system"))["apply"]


class SystemBrand(unittest.TestCase):
    def test_brand_replaces_the_local_link_and_keeps_vendor_data(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            vendor = root / "usr/lib/os-release"
            vendor.parent.mkdir(parents=True)
            original = 'ID=arch\nNAME="Arch Linux"\nBUILD_ID=rolling\n'
            vendor.write_text(original)
            local = root / "etc/os-release"
            local.parent.mkdir()
            local.symlink_to("../usr/lib/os-release")
            emblem = REPO / "config/grekarch/emblem.svg"
            for _ in range(2):
                apply(root, emblem)
            self.assertFalse(local.is_symlink())
            self.assertEqual(vendor.read_text(), original)
            self.assertEqual(local.read_text().splitlines().count('PRETTY_NAME="GreakArch"'), 1)
            self.assertIn("ID=arch\n", local.read_text())
            self.assertEqual((root / "usr/local/share/icons/hicolor/scalable/apps/greakarch.svg").read_bytes(),
                             emblem.read_bytes())
