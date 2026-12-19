from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services.scoring import Score, grade, is_overdue


def test_grade_counts_unanswered_and_checks_exact_option_set():
    score = grade([([2, 1], [1, 2]), ([1], [1, 2]), ([], [3]), ([3], [3])])
    assert (score.correct_count, score.incorrect_count, score.total_questions) == (
        2,
        2,
        4,
    )
    assert score.percent == Decimal("50.00")


def test_exact_threshold_not_rounded_display():
    score = Score(16000, 20001)
    assert score.percent == Decimal("80.00")
    assert not score.meets(Decimal(80))
    assert Score(4, 5).meets(Decimal(80))


def test_no_empty_assessment():
    with pytest.raises(ValueError):
        grade([])


def test_deadline_is_inclusive_and_optional():
    now = datetime(2026, 12, 18, tzinfo=UTC)
    delta = timedelta(microseconds=1)
    assert not is_overdue(now, None)
    assert not is_overdue(now - delta, now)
    assert not is_overdue(now, now)
    assert is_overdue(now + delta, now)
