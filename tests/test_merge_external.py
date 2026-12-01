import numpy as np
from PIL import Image

from ml.merge_external import background_of, class_of


def test_class_from_folder_names_with_spelling_mistakes():
    assert class_of("Rice Blast/Field Background/IMG_1.jpg") == "Blast"
    assert class_of("Brown Spot/White Background/a.jpg") == "Brown_Spot"
    assert class_of("Narrow_Brown_Spot/a.jpg") == "Narrow_Brown_Spot"
    assert class_of("Leaf Scaled/Field/a.jpg") == "Leaf_Scald"
    assert class_of("Rice Turngo/a.jpg") == "Tungro"
    assert class_of("Steath Blight/a.jpg") == "Sheath_Blight"
    assert class_of("Normal_Leaf/a.jpg") == "Normal_Leaf"
    assert class_of("Bacterial leaf blight/orig/a.jpg") == "Bacterial_Leaf_Blight"
    assert class_of("brownspot/orig/a.jpg") == "Brown_Spot"
    assert class_of("blast/Orig/a.jpg") == "Blast"
    assert class_of("Sheath_Blight/a.jpg") == "Sheath_Blight"   # 'blight' alone must not become BLB


def test_unknown_folder_is_not_guessed_and_file_name_is_ignored():
    assert class_of("misc/blast_looking.jpg") is None      # only folder names count, never file names
    assert class_of("a.jpg") is None


def test_background():
    assert background_of("Rice Blast/Field Background/x.jpg") == "field"
    assert background_of("Rice Blast/White Background/x.jpg") == "white"
    assert background_of("Rice Blast/x.jpg") == "unknown"


def test_end_to_end_on_mock_folders(tmp_path, monkeypatch, capsys):
    import sys
    from ml import merge_external
    base = tmp_path / "RiceLeafBD"; ext = tmp_path / "ext"; out = tmp_path / "out"
    for d, n in [(base / "Blast", 2), (ext / "Brown Spot" / "Field Background", 2), (ext / "Rice Blast" / "White Background", 1), (ext / "zzz", 1)]:
        d.mkdir(parents=True)
        for i in range(n):
            Image.fromarray(np.random.default_rng(i).integers(0, 255, (800, 400, 3), dtype=np.uint8)).save(d / f"{i}.jpg")
    monkeypatch.setattr(sys, "argv", ["x", "--base", str(base), "--external", str(ext), "--out", str(out), "--max-side", "200"])
    merge_external.main()
    assert len(list((out / "Brown_Spot").glob("*.jpg"))) == 2
    assert len(list((out / "Blast").glob("*.jpg"))) == 3          # 2 base + 1 external
    assert max(Image.open(next((out / "Brown_Spot").glob("*.jpg"))).size) == 200
    assert "matched no class" in capsys.readouterr().out


def test_rotated_copies_are_skipped(tmp_path, monkeypatch):
    import sys
    from ml import merge_external
    base = tmp_path / "RiceLeafBD"; ext = tmp_path / "ext"; out = tmp_path / "out"
    for d in [base / "Blast", ext / "blast" / "orig", ext / "blast" / "rotated"]:
        d.mkdir(parents=True)
        Image.fromarray(np.zeros((50, 50, 3), np.uint8)).save(d / "a.jpg")
    monkeypatch.setattr(sys, "argv", ["x", "--base", str(base), "--external", str(ext), "--out", str(out)])
    merge_external.main()
    names = sorted(p.name for p in (out / "Blast").glob("*.jpg"))
    assert len(names) == 2          # 1 base + 1 orig, the 'rotated' copy is not used
