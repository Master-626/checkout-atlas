# Contributing and reproducible releases

Use Python 3.10+, Git 2.45+, and an isolated working directory. No package index or network is needed to run the core suite, build a wheel, install from source, or use the workbench. The optional real-browser test requires local Chromium and Node 22+. GitHub Actions runs the library on Linux, Windows and macOS, and exercises the composite action on a failing and a recovered candidate.

```sh
python -m unittest discover -s tests -v
python tools/atlas_build.py dist
python -m pip install --no-index --no-deps dist/checkout_atlas-1.0.0-py3-none-any.whl
python dist/checkout-atlas.pyz --version
```

For a local source install: `python -m pip install --no-index --no-deps .`. Both distributions are assembled from an explicit runtime allowlist; entries are sorted, uncompressed, LF-normalized and have fixed metadata. The release checksums cover both files. Rebuild to a second directory and compare its SHA256SUMS.txt byte-for-byte; compare official downloads against the release digest. This verifies the bytes, not trust in the publisher. The standalone app and wheel need an existing Git installation.

Tests create disposable Git repositories, including names the host cannot check out. Keep new fixtures synthetic, deterministic, and checkout-free. Report issues with a minimal reproducer or opted-in public URL; do not attach private Git metadata or entire SQLite indexes. For a rule change, include positive, negative, and baseline behavior. For a history change, cover incomplete history, merges and replay. Respect the MIT notices in LICENSE.
