import numpy as np
import pandas as pd
from PIL import Image

from ml.audit_data import run_audit
from ml.make_splits import make_splits


def _tex(seed, size=128):
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 255, (8, 8, 3), dtype=np.uint8)
    return Image.fromarray(small).resize((size, size), Image.BICUBIC)


def _build(root):
    classes = ["blast", "tungro", "healthy"]
    seed = 0
    for c in classes:
        (root / c).mkdir(parents=True)
        for i in range(12):
            _tex(seed).save(root / c / f"{i}.jpg", quality=92)
            seed += 1
    # near duplicate (resized + re-saved) within class
    _tex(0).resize((90, 90)).save(root / "blast" / "dup_of_0.jpg", quality=60)
    # exact duplicate
    (root / "tungro" / "exact.jpg").write_bytes((root / "tungro" / "0.jpg").read_bytes())
    # cross-class duplicate -> label conflict
    _tex(24).save(root / "blast" / "conflict.jpg", quality=92)  # image 24 lives in healthy
    # corrupt
    (root / "healthy" / "broken.jpg").write_bytes(b"not an image")


def test_audit_and_splits(tmp_path):
    data = tmp_path / "d"
    _build(data)
    out = tmp_path / "out"
    s = run_audit(data, out, threshold=20)
    assert s["corrupt_files"] == 1
    assert s["exact_duplicate_files"] >= 2
    assert s["cross_class_pairs_to_review"] >= 1
    assert s["excluded_images"]["exact_duplicate_copy"] == 1
    m = pd.read_csv(out / "manifest.csv")
    g = lambda p: m.loc[m["path"] == p, "group_id"].iloc[0]
    assert g("blast/0.jpg") == g("blast/dup_of_0.jpg")
    assert g("tungro/0.jpg") == g("tungro/exact.jpg")
    assert g("blast/1.jpg") != g("blast/2.jpg")
    assert m.loc[m["path"] == "healthy/broken.jpg", "corrupt"].iloc[0]

    sp = make_splits(m, seed=1, cv_folds=3)
    assert (sp.groupby("group_id")["split"].nunique() == 1).all()
    assert set(sp["split"]) == {"train", "val", "test"}
    assert "healthy/broken.jpg" not in set(sp["path"])
    assert "tungro/exact.jpg" not in set(sp["path"])
