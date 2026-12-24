"""Spaced repetition, based on SM-2 with the four grades Anki uses."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

Grade = Literal["again", "hard", "good", "easy"]
MIN_EASE = 1.3
MAX_INTERVAL = 365.0
_EASE_CHANGE: dict[Grade, float] = {"again": -0.2, "hard": -0.15, "good": 0.0, "easy": 0.15}


@dataclass(frozen=True)
class State:
    interval_days: float = 0.0
    ease: float = 2.5
    repetitions: int = 0
    lapses: int = 0


def review(state: State, grade: Grade) -> State:
    ease = max(MIN_EASE, state.ease + _EASE_CHANGE[grade])
    if grade == "again":
        # Back in ten minutes, and the card starts over.
        lapses = state.lapses + (1 if state.repetitions else 0)
        return replace(state, interval_days=10 / 1440, ease=ease, repetitions=0, lapses=lapses)
    if state.repetitions == 0:
        interval = {"hard": 1.0, "good": 1.0, "easy": 4.0}[grade]
    elif state.repetitions == 1:
        interval = {"hard": 3.0, "good": 6.0, "easy": 9.0}[grade]
    else:
        factor = {"hard": 1.2, "good": state.ease, "easy": state.ease * 1.3}[grade]
        interval = state.interval_days * factor
    return replace(
        state,
        interval_days=min(interval, MAX_INTERVAL),
        ease=ease,
        repetitions=state.repetitions + 1,
    )


def due_after(state: State, now: datetime) -> datetime:
    return now + timedelta(days=state.interval_days)
