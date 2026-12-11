"""Identify stock configurations from earlier revisions when updating an existing desktop."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def history(root, revision):
    raw = subprocess.check_output(
        ["git", "log", "--first-parent", "--diff-merges=first-parent", "--format=", "--raw",
         "--root", "--no-abbrev", "--no-renames", "-z", revision, "--", "config/"], cwd=root)
    fields = raw.split(b"\0")
    versions = {}
    for header, path in zip(fields[0:-1:2], fields[1::2]):
        old_mode, new_mode, old_id, new_id, _ = header.lstrip(b"\n:").decode().split()
        known = versions.setdefault(os.fsdecode(path).removeprefix("config/"), set())
        for mode, blob in ((old_mode, old_id), (new_mode, new_id)):
            if mode in ("100644", "100755", "120000"):
                known.add(f"{mode}:{blob}")
    return {path: sorted(values) for path, values in versions.items()}


def load_history():
    catalog = Path(__file__).with_name("update-history.json")
    if catalog.is_file():
        return json.loads(catalog.read_text())
    root = Path(__file__).resolve().parents[1]
    if (root / ".git").exists():
        return history(root, "HEAD")
    raise ValueError("This source snapshot has no update history. Run updatedots.sh to fetch the published release.")


def is_stock(path, versions):
    if not versions:
        return False
    # Compare like Git: a link is identified by its target text, never by its contents.
    if path.is_symlink():
        data = os.fsencode(os.readlink(path))
        digest = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        mode = "120000"
    elif path.is_file():
        stat = path.stat()
        blob = hashlib.sha1(f"blob {stat.st_size}\0".encode())
        with path.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                blob.update(chunk)
        digest = blob.hexdigest()
        mode = "100755" if stat.st_mode & 0o100 else "100644"
    else:
        return False
    return f"{mode}:{digest}" in versions


if __name__ == "__main__":
    print(json.dumps(history(Path.cwd(), sys.argv[1]), separators=(",", ":"), sort_keys=True))
