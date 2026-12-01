import numpy as np
from ml.calibrate import fit_temperature, pick_threshold
from ml.metrics import softmax


def test_temperature_fixes_overconfidence():
    rng = np.random.default_rng(0)
    n = 6000
    logits = rng.normal(0, 1.5, (n, 3))
    p = softmax(logits)
    y = np.array([rng.choice(3, p=row) for row in p])   # labels truly follow softmax(logits): T* = 1
    over = logits * 4                                   # model that is 4x too sure
    T = fit_temperature(over, y)
    assert 3.3 < T < 4.7                                # recovers ~4


def test_threshold_in_range():
    p = softmax(np.array([[5.0, 0, 0]] * 50 + [[0.2, 0.1, 0]] * 50))
    y = np.array([0] * 50 + [1] * 50)
    t = pick_threshold(p, y, 0.99)
    assert 0.3 <= t <= 0.999
