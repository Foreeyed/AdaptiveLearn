"""Pure assessment calculations; callers validate and persist attempt state."""

from collections.abc import Collection, Hashable, Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True, slots=True)
class Score:
    correct_count: int
    total_questions: int

    def __post_init__(self) -> None:
        if self.total_questions <= 0 or not 0 <= self.correct_count <= self.total_questions:
            raise ValueError("An assessed attempt must have a valid, nonempty question set")

    @property
    def incorrect_count(self) -> int:
        return self.total_questions - self.correct_count

    @property
    def percent(self) -> Decimal:
        return (Decimal(100 * self.correct_count) / self.total_questions).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    def meets(self, threshold: Decimal) -> bool:
        return 100 * self.correct_count >= threshold * self.total_questions


def grade(
    answers: Iterable[tuple[Collection[Hashable], Collection[Hashable]]],
) -> Score:
    """Grade (selected, correct) pairs from immutable question snapshots."""
    correct = total = 0
    for selected, expected in answers:
        total += 1
        correct += bool(selected) and set(selected) == set(expected)
    return Score(correct, total)


def is_overdue(now: datetime, deadline: datetime | None) -> bool:
    return deadline is not None and now > deadline
