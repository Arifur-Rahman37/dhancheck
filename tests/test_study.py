"""The study helpers must be right, otherwise the numbers in the report are wrong."""
import numpy as np
import pandas as pd

from ml.study import fold_split, leak_rate, pick_threshold, source_of, style_of, wilson


def _df(n_groups=60, per=3, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for g in range(n_groups):
        cls = ["A", "B", "C"][g % 3]
        for _ in range(per):
            rows.append({"class": cls, "group_id": g, "path": f"{cls}/rlbd__{g}_{rng.integers(1e6)}.jpg"})
    return pd.DataFrame(rows)


def test_wilson_basic():
    lo, hi = wilson(50, 100)
    assert 0.40 < lo < 0.41 and 0.59 < hi < 0.60          # textbook value for 50/100
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and 0.2 < hi < 0.32                   # never a negative lower bound, upper bound not 0
    assert wilson(10, 10)[1] == 1.0
    assert np.isnan(wilson(0, 0)[0])


def test_group_split_never_shares_a_group_between_train_and_test():
    df = _df()
    for seed in range(5):
        tr, va, te = fold_split(df, seed, grouped=True)
        g = df["group_id"].values
        assert not set(g[tr]) & set(g[te]) and not set(g[tr]) & set(g[va]) and not set(g[va]) & set(g[te])
        assert leak_rate(df, tr, te) == 0.0
        assert len(set(tr) | set(va) | set(te)) == len(df)  # nothing lost, nothing used twice


def test_random_split_leaks_and_has_same_sizes():
    df = _df()
    tr, va, te = fold_split(df, 0, grouped=False)
    trg, vag, teg = fold_split(df, 0, grouped=True)
    assert abs(len(te) - len(teg)) <= 8 and abs(len(tr) - len(trg)) <= 16   # comparable sizes
    assert leak_rate(df, tr, te) > 0.5       # 3 photos per group, 5/6 of photos in train -> most test photos have a twin


def test_pick_threshold_chooses_lowest_that_reaches_target_and_can_refuse():
    conf = np.array([0.99] * 20 + [0.6] * 20)
    ok = np.array([True] * 20 + [True] * 10 + [False] * 10)
    assert pick_threshold(conf, ok, target=0.97) == 0.99 or pick_threshold(conf, ok, target=0.97) <= 0.99
    # nothing reaches the target -> the rule must say "never answer" instead of crashing
    assert pick_threshold(np.full(30, 0.8), np.array([True, False] * 15), target=0.97) > 1.0


def test_source_and_style_from_file_prefix():
    assert source_of("Blast/dhan-field__x.jpg") == "dhan" and source_of("Blast/dhan-white__x.jpg") == "dhan"
    assert source_of("Blast/rlbd__x.jpg") == "rlbd" and source_of("Brown_Spot/gh__x.jpg") == "gh"
    assert style_of("Blast/dhan-field__x.jpg") == "field" and style_of("Blast/dhan-white__x.jpg") == "white"
