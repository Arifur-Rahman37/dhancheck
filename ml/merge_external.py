"""OPTIONAL: add a second rice-leaf dataset (e.g. Dhan-Shomadhan, DIU, CC BY 4.0) to RiceLeafBD.

WHY: RiceLeafBD has no brown spot / leaf scald and almost no field-background photos. Adding a dataset that has
them is the real fix for "my web photo of brown spot gets a wrong answer". The extra data has to be downloaded by
you (Mendeley Data, DOI 10.17632/znsxdctwtt.1); the server used to build this project could not reach that site.

    python -m ml.merge_external --base data/riceleafbd/RiceLeafBD --external data/dhan_shomadhan \
        --out data/merged --max-side 640

It copies (resized) photos into  <out>/<Class>/<source>__<name>.jpg  and prints what it did.
Class is decided from the folder names on the photo's path (spelling mistakes in the source are handled).
Photos whose folder name matches nothing are NOT used; they are listed so you can check.
Then run the normal steps on the merged folder:
    python -m ml.audit_data --data data/merged --out results/data_audit_merged
    python -m ml.make_splits --manifest results/data_audit_merged/manifest.csv --out results/splits_merged.csv
    python -m ml.train --data-root data/merged --splits results/splits_merged.csv --model efficientnet_b0 --robust ...
Check one thing by eye before training: that "field" photos of a class really are that class.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

EXT = {".jpg", ".jpeg", ".png", ".webp"}

# first match wins, so "narrow brown" is tested before plain "brown"
RULES = [
    ("Bacterial_Leaf_Blight", r"bacterial|\bblb\b|leaf.?blight"),
    ("Narrow_Brown_Spot", r"narrow"),
    ("Brown_Spot", r"brown|browon|bipolaris|cochliobolus"),
    ("Leaf_Scald", r"scal[de]|scald"),
    ("Blast", r"blast"),
    ("Tungro", r"tung|turng|turg|tungro"),
    ("Sheath_Blight", r"sheath|steath|shealth|shath"),
    ("Normal_Leaf", r"normal|healthy"),
]


def class_of(relpath: str) -> str | None:
    """Decide the class from the folder names (not the file name) on the path, nearest folder first."""
    parts = [p.lower() for p in Path(relpath).parts[:-1]]
    for part in reversed(parts):
        for cls, pat in RULES:
            if re.search(pat, part):
                return cls
    return None


def background_of(relpath: str) -> str:
    p = relpath.lower()
    return "field" if "field" in p else "white" if "white" in p else "unknown"


def shrink(src: Path, dst: Path, max_side: int) -> None:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        s = max(im.size)
        if s > max_side:
            k = max_side / s
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "JPEG", quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, required=True, help="RiceLeafBD folder (has class sub-folders)")
    ap.add_argument("--external", type=Path, required=True, help="the extra dataset folder (any depth)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-side", type=int, default=640)
    ap.add_argument("--name", default="ext", help="short source tag used in file names")
    ap.add_argument("--skip-folders", default="rotated",
                    help="comma-separated folder names to ignore (e.g. 'rotated' = augmented copies made by the dataset authors)")
    a = ap.parse_args()

    skip = {x.strip().lower() for x in a.skip_folders.split(",") if x.strip()}
    n_base, n_ext, skipped, bg = Counter(), Counter(), [], Counter()
    sidecar = []
    for f in sorted(a.base.rglob("*")):
        if f.suffix.lower() in EXT:
            cls = class_of(str(f.relative_to(a.base.parent)))
            if cls is None:
                continue
            dst = a.out / cls / f"rlbd__{f.name}"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)  # originals are copied byte-for-byte
            n_base[cls] += 1
    for f in sorted(a.external.rglob("*")):
        if f.suffix.lower() not in EXT:
            continue
        rel = str(f.relative_to(a.external))
        if skip & {part.lower() for part in Path(rel).parts[:-1]}:
            continue  # augmented copy (rotated), would leak into the test split
        cls = class_of(rel)
        if cls is None:
            skipped.append(rel)
            continue
        bgtag = background_of(rel)
        prefix = f"{a.name}-{bgtag}" if bgtag in ("field", "white") else a.name   # training treats "-field__" photos as real field photos
        dst = a.out / cls / f"{prefix}__{f.stem}.jpg"
        if dst.exists():  # same file name in another folder: keep both, never overwrite
            dst = a.out / cls / f"{prefix}__{f.stem}_{hashlib.sha1(rel.encode()).hexdigest()[:6]}.jpg"
        shrink(f, dst, a.max_side)
        n_ext[cls] += 1
        bg[(cls, background_of(rel))] += 1
        sidecar.append({"path": f"{cls}/{dst.name}", "class": cls, "background": background_of(rel), "source_path": rel})
    if sidecar:  # which photo came from which folder / background (used for the by-background report)
        with open(a.out / f"{a.name}_sources.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["path", "class", "background", "source_path"])
            w.writeheader()
            w.writerows(sidecar)
    print("RiceLeafBD photos copied:", dict(n_base))
    print("External photos added:   ", dict(n_ext))
    print("External by background:  ", {f"{c}/{b}": n for (c, b), n in sorted(bg.items())})
    if skipped:
        print(f"{len(skipped)} external photos matched no class and were NOT used, e.g. {skipped[:5]}")


if __name__ == "__main__":
    main()
