#!/usr/bin/env python3
"""Regenerate index.html with Python 3 and md4c's md2html: python build.py [git-ref]."""
import html
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJECT = "https://github.com/GxpixamoDev/grekarch/"
SITE = "https://grekarch.playhelium.click/"
IMAGES = {
    "config/grekarch/emblem.svg": SITE + "assets/greakarch.svg",
    "artwork/installer-preview.png": SITE + "assets/installer.png",
}


def main():
    revision = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    markdown = subprocess.check_output(["git", "show", f"{revision}:README.md"], cwd=ROOT)
    guide = subprocess.check_output(["md2html", "--gfm"], input=markdown).decode()
    contents = []
    seen = set()

    def heading(match):
        level, content = match.groups()
        title = html.unescape(re.sub(r"<[^>]+>", "", content))
        base = re.sub(r"[^\w -]", "", title.lower()).strip().replace(" ", "-")
        anchor = base
        number = 1
        while anchor in seen:
            anchor = f"{base}-{number}"
            number += 1
        seen.add(anchor)
        if level in ("2", "3"):
            contents.append(f'<li class="level-{level}"><a href="#{anchor}">{html.escape(title)}</a></li>')
        return f'<h{level} id="{anchor}">{content}</h{level}>'

    def resolve(match):
        attr, value = match.groups()
        path = html.unescape(value)
        if path.startswith("#") or urlsplit(path).scheme:
            return match[0]
        if attr == "src":
            url = IMAGES.get(path, urljoin("https://raw.githubusercontent.com/GxpixamoDev/grekarch/main/", path))
        else:
            url = urljoin(PROJECT + "blob/main/", path)
        return f'{attr}="{html.escape(url, quote=True)}"'

    guide = re.sub(r"<h([1-3])>(.*?)</h\1>", heading, guide)
    guide = re.sub(r'(src|href)="([^"]+)"', resolve, guide)
    guide = guide.replace("<pre><code", '<pre tabindex="0" aria-label="Shell commands"><code')
    page = (HERE / "shell.html").read_text()
    page = page.replace("{{contents}}", "\n".join(contents)).replace("{{guide}}", guide)
    (HERE / "index.html").write_text(page)


if __name__ == "__main__":
    main()
