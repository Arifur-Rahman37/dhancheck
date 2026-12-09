"""The own-field-photo tools: a wrong check here would silently weaken the one test set that is really ours."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from ml import primary_eval, primary_ingest
from ml.primary_ingest import check_sheet, nearest

ROOT = Path(__file__).resolve().parents[1]


def _img(path: Path, seed: int, size=(300, 400)):
    rng = np.random.default_rng(seed)
    Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)).save(path, "JPEG")


def _sheet(tmp_path, rows):
    raw = tmp_path / "raw"; raw.mkdir()
    for f, seed in rows.pop("_images"):
        _img(raw / f, seed)
    pd.DataFrame(rows).to_csv(raw / "labels.csv", index=False)
    return raw


def test_sheet_errors_are_caught(tmp_path):
    raw = tmp_path / "raw"; raw.mkdir(); _img(raw / "a.jpg", 1)
    df = pd.DataFrame({"file": ["a.jpg", "missing.jpg", "a.jpg"], "label": ["Blast", "Blastt", "Blast"], "field_id": ["F1", "", "F1"]})
    errors, _ = check_sheet(df, raw)
    text = " ".join(errors)
    assert "not found" in text and "not one of" in text and "field_id is empty" in text and "more than once" in text
    assert check_sheet(pd.DataFrame({"file": ["a.jpg"], "label": ["Blast"]}), raw)[0][0].startswith("column 'field_id'")


def test_nearest_counts_bits():
    ref = np.zeros((3, 32), dtype=np.uint8); ref[1, 0] = 0b00000111; ref[2, :] = 255
    h = np.zeros(32, dtype=np.uint8)
    assert nearest(h, ref) == (0, 0)
    h[0] = 0b00000111
    assert nearest(h, ref) == (0, 1)


def test_ingest_keeps_good_photos_excludes_duplicates_and_small_and_writes_manifest(tmp_path, monkeypatch):
    raw = tmp_path / "raw"; raw.mkdir()
    _img(raw / "a.jpg", 1); _img(raw / "b.jpg", 2); _img(raw / "c.jpg", 3, size=(100, 100))
    (raw / "dup.jpg").write_bytes((raw / "a.jpg").read_bytes())
    pd.DataFrame({"file": ["a.jpg", "b.jpg", "c.jpg", "dup.jpg"], "label": ["Blast", "Tungro", "Blast", "Blast"],
                  "field_id": ["F1", "F2", "F2", "F1"], "labeller": ["Officer A"] * 4, "labeller_confidence": ["sure", "unsure", "", "sure"]}).to_csv(raw / "labels.csv", index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["x", "--raw", str(raw), "--out", str(out)])
    primary_ingest.main()
    man = pd.read_csv(out / "manifest.csv", dtype=str).fillna("")
    assert dict(zip(man["source_file"], man["status"])) == {"a.jpg": "ok", "b.jpg": "ok", "c.jpg": "excluded", "dup.jpg": "excluded"}
    assert "too small" in man.loc[man.source_file == "c.jpg", "excluded_because"].iloc[0]
    assert "exact duplicate" in man.loc[man.source_file == "dup.jpg", "excluded_because"].iloc[0]
    kept = man[man.status == "ok"]
    assert all((out / p).is_file() for p in kept["path"])
    assert all(max(Image.open(out / p).size) <= 512 for p in kept["path"])
    assert man.loc[man.source_file == "c.jpg", "labeller_confidence"].iloc[0] == "sure"       # empty confidence defaults to 'sure'


def test_ingest_flags_a_copy_of_a_training_photo(tmp_path, monkeypatch):
    ref = tmp_path / "ref"; (ref / "Blast").mkdir(parents=True)
    _img(ref / "Blast" / "train1.jpg", 7, size=(300, 400))
    pd.DataFrame({"path": ["Blast/train1.jpg"]}).to_csv(tmp_path / "splits.csv", index=False)
    raw = tmp_path / "raw"; raw.mkdir()
    (raw / "copy.jpg").write_bytes((ref / "Blast" / "train1.jpg").read_bytes()); _img(raw / "new.jpg", 99, size=(300, 400))
    pd.DataFrame({"file": ["copy.jpg", "new.jpg"], "label": ["Blast", "Blast"], "field_id": ["F1", "F2"]}).to_csv(raw / "labels.csv", index=False)
    monkeypatch.setattr(sys, "argv", ["x", "--raw", str(raw), "--out", str(tmp_path / "out"), "--reference", str(ref), "--reference-splits", str(tmp_path / "splits.csv")])
    primary_ingest.main()
    man = pd.read_csv(tmp_path / "out" / "manifest.csv", dtype=str).fillna("")
    st = dict(zip(man["source_file"], man["status"]))
    assert st == {"copy.jpg": "excluded", "new.jpg": "ok"}


def test_ingest_stops_on_a_bad_sheet(tmp_path, monkeypatch):
    raw = tmp_path / "raw"; raw.mkdir(); _img(raw / "a.jpg", 1)
    pd.DataFrame({"file": ["a.jpg"], "label": ["Rust"], "field_id": ["F1"]}).to_csv(raw / "labels.csv", index=False)
    monkeypatch.setattr(sys, "argv", ["x", "--raw", str(raw), "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit):
        primary_ingest.main()
    assert not (tmp_path / "out" / "manifest.csv").exists()


def _rows():
    # 6 Blast photos in 3 fields: 3 answered right, 1 answered wrong (Tungro), 1 not sure (right class), 1 refused as non-rice
    # + 2 Normal_Leaf: 1 answered right, 1 not sure (wrong class) + 4 out of scope: 1 got a disease name
    R = lambda label, f, status, closest, conf="sure": {"label": label, "field_id": f, "status": status, "closest": closest, "labeller_confidence": conf}
    return pd.DataFrame([R("Blast", "F1", "ok", "Blast"), R("Blast", "F1", "ok", "Blast"), R("Blast", "F2", "ok", "Blast"), R("Blast", "F2", "ok", "Tungro"),
                         R("Blast", "F3", "not_sure", "Blast", "unsure"), R("Blast", "F3", "not_rice_leaf", None, "unsure"),
                         R("Normal_Leaf", "F4", "ok", "Normal_Leaf"), R("Normal_Leaf", "F4", "not_sure", "Blast"),
                         R("Not_Rice", "X1", "not_rice_leaf", None), R("Not_Rice", "X1", "not_sure", "Blast"), R("Other_Disease", "X2", "ok", "Brown_Spot"), R("Other_Disease", "X2", "not_sure", "Blast")])


def test_score_numbers_are_what_a_person_counting_would_get():
    s = primary_eval.score(_rows())
    assert s["n_in_scope"] == 8 and s["fields"] == 4 and s["n_out_of_scope"] == 4
    assert s["answered"] == pytest.approx(5 / 8)                         # ok: 3 Blast right + 1 Blast wrong + 1 Normal right
    assert s["confident_wrong"] == 1 and s["confident_wrong_rate"] == pytest.approx(1 / 8)
    assert s["accuracy_when_answered"] == pytest.approx(4 / 5)
    assert s["accuracy_top_class"] == pytest.approx(5 / 8)           # 4 right answered + 1 right-but-not-sure; the not-sure Normal leaf points to Blast = wrong
    assert s["refused_as_not_rice"] == 1 and s["not_sure"] == 2
    assert s["out_of_scope_named_a_disease"] == 1
    assert s["per_class"]["Blast"]["wrong_when_answered"] == 1
    assert s["confident_wrong_pairs"] == {"Blast -> Tungro": 1}
    assert s["sure_labels_only"]["n_in_scope"] == 6
    lo, hi = s["answered_ci_fields"]
    assert 0 <= lo <= s["answered"] <= hi <= 1


def test_cluster_bootstrap_needs_two_fields_and_covers_the_mean():
    v = np.array([1, 1, 0, 0, 1, 0, 1, 1, 0, 1], dtype=float); c = np.array(list("AABBCCDDEE"))
    lo, hi = primary_eval.cluster_bootstrap_ci(v, c)
    assert lo <= v.mean() <= hi and lo < hi
    assert np.isnan(primary_eval.cluster_bootstrap_ci(v, np.array(["A"] * 10))[0])


@pytest.mark.skipif(not (ROOT / "models/efficientnet_b0.pt").exists(), reason="model files not present")
def test_run_api_returns_a_valid_status_for_each_photo(tmp_path):
    d = tmp_path / "p"; (d / "images").mkdir(parents=True)
    rows = []
    for i in range(2):
        _img(d / "images" / f"x{i}.jpg", i, size=(300, 300)); rows.append({"path": f"images/x{i}.jpg", "label": "Blast", "field_id": f"F{i}", "labeller_confidence": "sure"})
    out = primary_eval.run_api(pd.DataFrame(rows), d, ROOT / "models/efficientnet_b0.pt", ROOT / "configs/efficientnet_b0_calibration.json", ROOT / "models/ood_ref.npz")
    assert set(out["status"]) <= {"ok", "not_sure", "not_rice_leaf", "bad_photo"} and len(out) == 2
