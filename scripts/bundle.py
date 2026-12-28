"""Rebuild the arXiv source ZIP from the article and the two generated graphics."""

from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
files = [
    root / "paper" / "source" / "main.tex",
    root / "results" / "paired.png",
    root / "results" / "break-even.png",
]
with ZipFile(root / "paper" / "source.zip", "w") as bundle:
    for path in files:
        if path.suffix == ".png":
            copyfile(path, root / "paper" / "source" / path.name)
        entry = ZipInfo(path.name, (2026, 1, 1, 0, 0, 0))
        entry.external_attr = 0o644 << 16
        bundle.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
