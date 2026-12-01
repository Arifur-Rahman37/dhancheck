import pandas as pd
from ml.extend_splits import extend


def _row(path, cls, gid, excl=""):
    return {"path": path, "class": cls, "group_id": gid, "exclude_reason": excl}


def test_old_photos_never_move_and_new_groups_do_not_leak():
    old_rows, new_rows, old_sp = [], [], []
    for i in range(60):
        old_rows.append(_row(f"Blast/old{i}.jpg", "Blast", i)); old_sp.append("test" if i < 8 else "val" if i < 14 else "train")
    for i in range(80):
        new_rows.append(_row(f"Blast/new{i}.jpg", "Blast", 1000 + i // 2))   # pairs share a group
    # new photo that is a near-duplicate of an old TEST photo (group 0), of an old VAL photo (group 9) and of an old train photo (group 30)
    new_rows += [_row("Blast/dup_t.jpg", "Blast", 0), _row("Blast/dup_v.jpg", "Blast", 9), _row("Blast/dup_tr.jpg", "Blast", 30)]
    man = pd.DataFrame(old_rows + new_rows)
    old = pd.DataFrame({"path": [r["path"] for r in old_rows], "split": old_sp})
    out = extend(man, old)
    got = dict(zip(out["path"], out["split"]))
    assert all(got[r["path"]] == s for r, s in zip(old_rows, old_sp))
    assert "Blast/dup_t.jpg" not in got and got["Blast/dup_v.jpg"] == "val" and got["Blast/dup_tr.jpg"] == "train"
    assert out.attrs["dropped_for_test_leak"] == 1
    assert set(out[out["origin"] == "new"]["split"]) == {"train", "val", "test"}
    assert (out.groupby("group_id")["split"].nunique() == 1).all()


def test_excluded_rows_are_ignored():
    man = pd.DataFrame([_row("Blast/a.jpg", "Blast", 1), _row("Blast/b.jpg", "Blast", 2, "corrupt")])
    old = pd.DataFrame({"path": ["Blast/a.jpg"], "split": ["train"]})
    out = extend(man, old)
    assert list(out["path"]) == ["Blast/a.jpg"]
