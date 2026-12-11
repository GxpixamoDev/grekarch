"""Archinstall hook. Stage this verified release in the mounted target before packages are configured."""
import os
from pathlib import Path
import shutil
import stat

__archinstall__version__ = 4.5
ROOT = Path(__file__).resolve().parents[1]


def copy_profiles(source, target, suffixes):
    if not source.is_dir():
        return
    for item in source.iterdir():
        if item.is_symlink() or not item.is_file() or item.suffix not in suffixes:
            continue
        target.mkdir(parents=True, exist_ok=True, mode=0o700)
        dest = target / item.name
        with item.open("rb") as src, open(dest, "wb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            os.fchmod(out.fileno(), 0o600)
            shutil.copyfileobj(src, out)


class Plugin:
    def on_install(self, installation):
        target = Path(installation.target)
        if target == Path("/") or not target.is_mount():
            raise RuntimeError("GreakArch needs a separately mounted installation target")
        dest = target / "usr/local/share/grekarch"
        dest.mkdir(parents=True, exist_ok=True)
        # Only project files from the verified release go in the shared desktop source.
        for name in ("config", "tools", "installer", "extras", "packages", "licenses"):
            shutil.copytree(ROOT / name, dest / name, symlinks=True, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("install.sh", "LICENSE", "LICENSE.omarchy", "CREDITS.md"):
            shutil.copy2(ROOT / name, dest / name)
        for path in (dest, *dest.rglob("*")):
            if not path.is_symlink():
                path.chmod(0o755 if path.is_dir() or path.stat().st_mode & stat.S_IXUSR else 0o644)
        # archinstall copies PSKs and wired .network files in ISO mode. Preserve other
        # iwd and NM profiles as root-only files on the destination machine as well.
        for live, persistent, extensions in (
                ("run/systemd/network", "etc/systemd/network", {".network", ".netdev", ".link"}),
                ("run/NetworkManager/system-connections", "etc/NetworkManager/system-connections", {".nmconnection"})):
            copy_profiles(Path("/") / live, target / persistent, extensions)
        for folder, suffixes in (("var/lib/iwd", {".open", ".psk", ".8021x"}),
                                  ("etc/iwd", {".conf"}),
                                  ("etc/systemd/network", {".network", ".netdev", ".link"}),
                                  ("etc/NetworkManager/system-connections", {".nmconnection"})):
            copy_profiles(Path("/") / folder, target / folder, suffixes)
        networkd = target / "etc/systemd/network"
        networkd.mkdir(parents=True, exist_ok=True)
        if not any(networkd.glob("*.network")):
            (networkd / "90-grekarch-dhcp.network").write_text("[Match]\nName=en* eth* wl*\n[Network]\nDHCP=yes\nIPv6AcceptRA=yes\n")
