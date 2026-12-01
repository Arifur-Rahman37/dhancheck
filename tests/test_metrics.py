import numpy as np
from ml.metrics import classification_report_dict, expected_calibration_error, softmax


def test_ece_perfect_and_overconfident():
    y = np.array([0, 1, 0, 1])
    perfect = np.array([[1, 0], [0, 1], [1, 0], [0, 1]], float)
    assert expected_calibration_error(perfect, y) == 0.0
    wrong = np.array([[0.99, 0.01]] * 4)  # always says class 0 with 99%, right half the time
    assert abs(expected_calibration_error(wrong, y) - 0.49) < 1e-6


def test_report():
    r = classification_report_dict(np.array([0, 1, 1]), np.array([0, 1, 0]), ["a", "b"])
    assert abs(r["accuracy"] - 2 / 3) < 1e-9
    assert r["confusion_matrix"] == [[1, 0], [1, 1]]
    assert np.allclose(softmax(np.array([[0.0, 0.0]])).sum(), 1)
