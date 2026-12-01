import numpy as np
from PIL import Image

from ml.ood import green_fraction, knn_distance


def test_green_fraction_separates_leaf_colours_from_others():
    assert green_fraction(Image.new("RGB", (50, 50), (60, 140, 50))) > 0.9
    assert green_fraction(Image.new("RGB", (50, 50), (200, 30, 30))) < 0.01
    assert green_fraction(Image.new("RGB", (50, 50), (128, 128, 128))) < 0.01      # grey is not a leaf


def test_knn_distance_zero_for_a_known_feature_and_large_for_an_unknown_one():
    ref = np.eye(8, dtype=np.float32)
    assert knn_distance(ref[:1], ref, k=1)[0] < 1e-6
    far = np.full((1, 8), 1 / np.sqrt(8), dtype=np.float32)
    assert knn_distance(far, ref, k=1)[0] > 0.6
