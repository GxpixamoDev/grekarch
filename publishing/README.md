# Publishing a GreakArch release

Build the archive and HTTPS installer from a clean, committed checkout. Use the repository slug and a new version tag. For example, if the tag is `v1.0.0`:

```sh
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
version=v1.0.0
./tools/build-release "$repo" "$version" dist/release
gh release create "$version" --target "$(git rev-parse HEAD)" --title "$version" \
  --notes "GreakArch live ISO installer and desktop dotfiles." \
  dist/release/grekarch.tar.gz dist/release/grekarch.tar.gz.sha256 dist/release/install
```

The release assets include the install script and its version-specific payload. Publish the exact generated `dist/release/install` at the root of the GitHub Pages branch (`gh-pages`), alongside `.nojekyll` and the site's `CNAME` file. The public homepage source is in `publishing/site/`. Copy its contents to the same branch root when publishing design or gallery updates. The guide comes from the public README. Regenerate it with `python3 publishing/guide/build.py <published-revision>` and md4c’s `md2html`. Copy `publishing/guide/index.html` and `guide.css` into the main site’s `guide/` directory and the root of the `GxpixamoDev/grekarch-docs` Pages repository. Its custom domain is `docs.grekarch.playhelium.click`. Publish release assets first so the install endpoint always refers to an available archive. Use a new tag for each release.

GitHub Pages serves the extensionless file at `/install`. The custom domain is `grekarch.playhelium.click`. Its DNS-only CNAME at Cloudflare points to the repository owner's GitHub Pages hostname, `OWNER.github.io`. Once GitHub has issued the certificate, enable HTTPS enforcement in the repository's Pages settings. [GitHub Pages custom domains](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site)

Before switching the public endpoint, exercise `--preview` from a terminal and test the ISO path against a disposable disk. On the official ISO the default mode is the full installer. On an existing desktop it applies per-user files.
