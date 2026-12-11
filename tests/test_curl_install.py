"""Exercise the published shell entry point over HTTPS against a local release fixture."""
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QuietServer(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(all(shutil.which(c) for c in ("curl", "openssl", "tar", "sha256sum")), "HTTPS fixture needs curl, OpenSSL and tar")
class CurlInstallation(unittest.TestCase):
    def test_install_and_reject_damaged_release(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            site = base / "site"
            site.mkdir()
            archive = site / "grekarch.tar.gz"
            old_shortcuts = b"Previous release shortcuts\n"
            old_blob = hashlib.sha1(f"blob {len(old_shortcuts)}\0".encode() + old_shortcuts).hexdigest()
            (base / "tools").mkdir()
            (base / "installer").mkdir()
            full_desktop = base / "installer/desktop-install"
            full_desktop.write_text("#!/bin/sh\nprintf 'Full desktop selected\\n'\n")
            full_desktop.chmod(0o755)
            (base / "tools/update-history.json").write_text(json.dumps({"hypr/shortcuts.txt": ["100644:" + old_blob]}))
            subprocess.run(["tar", "-czf", archive, "--transform", "flags=r;s,^,grekarch/,",
                            "config", "tools/install.py", "tools/update_history.py", "install.sh",
                            "-C", base, "tools/update-history.json", "installer/desktop-install"], cwd=ROOT, check=True)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            cert, key = base / "cert.pem", base / "key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                            "-keyout", key, "-out", cert], check=True, capture_output=True)
            handler = functools.partial(QuietServer, directory=site)
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                tls.load_cert_chain(cert, key)
                server.socket = tls.wrap_socket(server.socket, server_side=True)
                origin = f"https://localhost:{server.server_port}"
                template = (ROOT / "publishing/install.in").read_text()
                (site / "install").write_text(template.replace("@ARCHIVE_URL@", origin + "/grekarch.tar.gz")
                                             .replace("@SHA256@", digest).replace("@VERSION@", "test"))
                serving = threading.Thread(target=server.serve_forever, daemon=True)
                serving.start()
                try:
                    home = base / "empty home"
                    home.mkdir()
                    env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
                           "XDG_STATE_HOME": str(home / ".state"), "CURL_CA_BUNDLE": str(cert), "NO_PROXY": "localhost"}
                    def launch(*options):
                        script = subprocess.check_output(["curl", "-qfsSL", origin + "/install"], env=env)
                        return subprocess.run(["sh", "-s", "--", *options], env=env, input=script, capture_output=True)
                    self.assertEqual(launch("--dry-run").returncode, 0)
                    self.assertFalse((home / ".config").exists())
                    self.assertEqual(launch("--desktop").stdout.strip(), b"Full desktop selected")
                    if Path("/etc/arch-release").exists() and os.uname().machine == "x86_64":
                        self.assertEqual(launch().stdout.strip(), b"Full desktop selected")
                    result = launch("--apply")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue((home / ".config/themes/current/wallpaper").is_file())
                    config = home / ".config"
                    shortcuts = config / "hypr/shortcuts.txt"
                    shortcuts.write_bytes(old_shortcuts)
                    css = config / "waybar/style.css"
                    css.write_text("/* Personal bar */\n")
                    # Point the launcher at the same TLS fixture as the release archive.
                    updater = base / "updatedots.sh"
                    updater.write_text((config / "grekarch/updatedots.sh").read_text().replace(
                        "https://github.com/GxpixamoDev/grekarch/releases/latest/download/install", origin + "/install"))
                    def update(*options):
                        return subprocess.check_output(["sh", updater, *options], env=env, text=True)
                    self.assertIn("1 pending dotfile changes", update("--dry-run"))
                    self.assertEqual(shortcuts.read_bytes(), old_shortcuts)
                    self.assertIn("Keeping local customization", update())
                    self.assertEqual(shortcuts.read_bytes(), (ROOT / "config/hypr/shortcuts.txt").read_bytes())
                    self.assertEqual(css.read_text(), "/* Personal bar */\n")
                    self.assertIn("No dotfile updates", update())
                    self.assertEqual(launch("--restore").returncode, 0)
                    self.assertEqual(shortcuts.read_bytes(), old_shortcuts)
                    self.assertEqual(launch("--restore").returncode, 0)
                    self.assertFalse((home / ".config/hypr/hyprland.lua").exists())
                    archive.write_bytes(b"damaged release")
                    error = launch()
                    self.assertNotEqual(error.returncode, 0)
                    self.assertIn(b"checksum", error.stderr.lower())
                    self.assertFalse((home / ".config/hypr/hyprland.lua").exists())
                finally:
                    server.shutdown()
                    serving.join()


if __name__ == "__main__":
    unittest.main()
