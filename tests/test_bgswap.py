import numpy as np
from PIL import Image

from ml.bgswap import field_shift, leaf_mask, swap_background
from ml.infer import tta_views
from ml.train import make_transforms


def paper_with_leaf(size=300):
    a = np.full((size, size, 3), 245, np.uint8)            # white paper
    a[120:180, 20:280] = (40, 140, 40)                      # green leaf strip
    a[140:160, 100:140] = (235, 235, 225)                   # whitish lesion INSIDE the leaf
    return Image.fromarray(a)


def test_leaf_mask_finds_leaf_and_keeps_inner_lesion():
    m = leaf_mask(np.asarray(paper_with_leaf()))
    assert m is not None
    assert m[150, 50] and not m[10, 10]
    assert m[150, 120], "a whitish lesion inside the leaf must stay part of the leaf"


def test_swap_changes_background_but_not_leaf():
    im = paper_with_leaf()
    out = swap_background(im, np.random.default_rng(0))
    a, b = np.asarray(im).astype(int), np.asarray(out).astype(int)
    assert out.size == im.size
    assert np.abs(a[130:170, 40:90] - b[130:170, 40:90]).mean() < 8      # leaf (inside) almost unchanged
    assert np.abs(a[0:60, :] - b[0:60, :]).mean() > 15                    # paper replaced


def test_swap_returns_image_unchanged_when_no_leaf_found():
    blank = Image.fromarray(np.full((200, 200, 3), 250, np.uint8))
    assert np.array_equal(np.asarray(swap_background(blank, np.random.default_rng(0))), np.asarray(blank))


def test_field_shift_is_repeatable_for_same_seed():
    im = paper_with_leaf()
    a = np.asarray(field_shift(im, np.random.default_rng(5)))
    b = np.asarray(field_shift(im, np.random.default_rng(5)))
    assert np.array_equal(a, b) and a.shape == (300, 300, 3)


def test_robust_transform_outputs_model_input():
    tr, _ = make_transforms(224, robust=True)
    x = tr(paper_with_leaf())
    assert tuple(x.shape) == (3, 224, 224)


def test_tta_views():
    assert len(tta_views(Image.new("RGB", (300, 300)))) == 1            # square: unchanged behaviour
    assert len(tta_views(Image.new("RGB", (300, 330)))) == 1
    assert len(tta_views(Image.new("RGB", (240, 330)))) == 2            # a bit tall: + centre square
    v = tta_views(Image.new("RGB", (230, 450)))                         # very tall: + top and bottom squares
    assert len(v) == 4 and all(x.size in {(230, 450), (230, 230)} for x in v)
