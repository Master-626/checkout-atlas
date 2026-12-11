"""Offline PEP 517 wheel backend and deterministic zipapp builder (standard library only).

The runtime manifest is deliberate: never archive the working directory, an
operator's SQLite database, repository metadata, demo media, or Python caches.
"""
import base64
import csv
import hashlib
import io
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZipInfo, ZIP_STORED

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'^__version__ = "([\d.]+)"', (ROOT / "atlas" / "__init__.py").read_text(), re.M)[1]
DIST = "checkout_atlas-" + VERSION
DI = DIST + ".dist-info/"
FILES = ("atlas/__init__.py", "atlas/__main__.py", "atlas/cli.py", "atlas/history.py",
         "atlas/report.py", "pathgate/__init__.py", "pathgate/__main__.py", "pathgate/cli.py", "pathgate/rules.py")


def read(name):
    return (ROOT / name).read_bytes().replace(b"\r\n", b"\n")


def write_archive(path, members):
    with ZipFile(path, "w", compression=ZIP_STORED) as z:
        for name, data in sorted(members.items()):
            item = ZipInfo(name, date_time=(2025, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, data)


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    members = {name: read(name) for name in FILES}
    members.update({
        DI+"WHEEL": b"Wheel-Version: 1.0\nGenerator: checkout-atlas\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        DI+"METADATA": (f"Metadata-Version: 2.4\nName: checkout-atlas\nVersion: {VERSION}\n"
                        "Summary: Track cross-platform checkout hazards across Git release history\n"
                        "Author: Master-626 and Checkout Atlas contributors\nRequires-Python: >=3.10\n"
                        "License-Expression: MIT\nLicense-File: LICENSE\n"
                        "Provides-Extra: dev\nRequires-Dist: pytest>=8.0; extra == \"dev\"\n"
                        "Requires-Dist: ruff>=0.8; extra == \"dev\"\n"
                        "Project-URL: Repository, https://github.com/Master-626/checkout-atlas\n"
                        "Description-Content-Type: text/markdown\n\n").encode()+read("README.md"),
        DI+"licenses/LICENSE": read("LICENSE"),
        DI+"entry_points.txt": b"[console_scripts]\ncheckout-atlas = atlas.cli:main\n",
    })
    record = io.StringIO(newline="")
    w = csv.writer(record, lineterminator="\n")
    for name, data in sorted(members.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        w.writerow([name, "sha256="+digest, len(data)])
    w.writerow([DI+"RECORD", "", ""])
    members[DI+"RECORD"] = record.getvalue().encode()
    name = DIST+"-py3-none-any.whl"
    write_archive(Path(wheel_directory) / name, members)
    return name


def release(directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    files = {n:read(n) for n in FILES}
    files.update({"__main__.py":b"from atlas.cli import main\nraise SystemExit(main())\n", "LICENSE":read("LICENSE")})
    app = "checkout-atlas.pyz"
    write_archive(out/app, files)
    whl = build_wheel(out)
    checks = "".join(f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}\n" for n in sorted((app, whl)))
    (out/"SHA256SUMS.txt").write_bytes(checks.encode("ascii"))
    print(checks, end="")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python tools/atlas_build.py OUTPUT_DIRECTORY")
    release(sys.argv[1])
