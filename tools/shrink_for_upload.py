"""Make a SMALL copy of a photo dataset so it can be uploaded to the chat (the original is too big).

What it does
  * walks through the dataset folder (any depth, keeps the folder names - they tell the disease and background),
  * skips folders named "rotated" (augmented copies made by the dataset authors; they are not new photos),
  * shrinks every photo (longest side 512 px, JPEG) - the model trains on small crops anyway,
  * packs the result into several zip files, each below --part-mb (default 18 MB), so every file can be uploaded.

Usage (Windows, from any folder):
    python shrink_for_upload.py "D:\\Downloads\\Dhan-Shomadhan"
Result: a folder  upload_parts  (next to this script) with  dhan_part1.zip, dhan_part2.zip, ...
Upload those zip files to the chat (several files can go in one message).

Needs Python 3 and Pillow (already installed if DhanCheck runs; otherwise: pip install pillow).
Nothing is deleted or changed in your original folder.
"""
from __future__ import annotations

import argparse
import io
import sys
import zipfile
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def shrink_bytes(src: Path, max_side: int, quality: int) -> bytes:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        s = max(im.size)
        if s > max_side:
            k = max_side / s
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path, help="the dataset folder (e.g. the unzipped Dhan-Shomadhan folder)")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "upload_parts")
    ap.add_argument("--prefix", default="dhan", help="zip file name prefix")
    ap.add_argument("--max-side", type=int, default=512)
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--part-mb", type=float, default=18.0)
    ap.add_argument("--skip-folders", default="rotated")
    a = ap.parse_args()

    if not a.dataset.is_dir():
        print(f"[ERROR] folder not found: {a.dataset}")
        return 1
    skip = {x.strip().lower() for x in a.skip_folders.split(",") if x.strip()}
    files = [f for f in sorted(a.dataset.rglob("*")) if f.is_file() and f.suffix.lower() in EXT]
    if not files:
        print("[ERROR] no photos found in that folder. Did you unzip the dataset first?")
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    for old in a.out.glob(f"{a.prefix}_part*.zip"):
        old.unlink()

    limit = int(a.part_mb * 1024 * 1024)
    part, size, zf = 0, 0, None
    n_ok, n_skip, n_bad = 0, 0, 0
    per_folder: Counter = Counter()
    total = 0

    def open_part():
        nonlocal part, size, zf
        if zf:
            zf.close()
        part += 1
        size = 0
        zf = zipfile.ZipFile(a.out / f"{a.prefix}_part{part}.zip", "w", zipfile.ZIP_STORED)

    open_part()
    for i, f in enumerate(files, 1):
        rel = f.relative_to(a.dataset)
        if skip & {p.lower() for p in rel.parts[:-1]}:
            n_skip += 1
            continue
        try:
            data = shrink_bytes(f, a.max_side, a.quality)
        except Exception as e:  # unreadable photo: report, go on
            n_bad += 1
            print(f"  [skip, cannot read] {rel}: {e}")
            continue
        if size + len(data) > limit and size > 0:
            open_part()
        # keep the original folder names; only the extension becomes .jpg
        arc = Path(a.dataset.name) / rel.with_suffix(".jpg")
        zf.writestr(arc.as_posix(), data)
        size += len(data)
        total += len(data)
        n_ok += 1
        per_folder[rel.parts[:-1][-1] if len(rel.parts) > 1 else "."] += 1
        if i % 100 == 0:
            print(f"  {i}/{len(files)} photos processed...")
    zf.close()

    print()
    print(f"Done. {n_ok} photos packed into {part} zip file(s), {total / 1024 / 1024:.1f} MB in total.")
    print(f"Skipped as 'rotated' copies: {n_skip}. Could not read: {n_bad}.")
    print("Photos per folder:")
    for k, v in sorted(per_folder.items()):
        print(f"   {k}: {v}")
    print()
    print(f"Upload these file(s) to the chat:  {a.out}")
    for z in sorted(a.out.glob(f"{a.prefix}_part*.zip")):
        print(f"   {z.name}  ({z.stat().st_size / 1024 / 1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
