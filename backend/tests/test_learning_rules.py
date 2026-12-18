from fractions import Fraction

import pytest

from app.services.learning import level, percentage


@pytest.mark.parametrize(
    ("correct", "total", "threshold", "expected"),
    [
        (495, 1000, 80, "low"),
        (50, 100, 80, "medium"),
        (7999, 10000, 80, "medium"),
        (79999, 100000, 80, "medium"),
        (4, 5, 80, "high"),
        (1, 2, 50, "high"),
        (4, 5, "80.01", "medium"),
        (1, 1, 100, "high"),
    ],
)
def test_exact_level(correct, total, threshold, expected):
    assert level(correct, total, threshold) == expected


def test_average():
    assert percentage((Fraction(1, 3) + Fraction(1, 4)) / 2) == 29.17
