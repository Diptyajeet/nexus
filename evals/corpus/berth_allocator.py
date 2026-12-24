"""Assigns arriving vessels to berths. Used by the harbour group's planning screen."""

from dataclasses import dataclass, field

UNDER_KEEL_CLEARANCE_M = 0.6
MAX_WAIT_MINUTES = 180


@dataclass
class Vessel:
    name: str
    length_m: float
    draught_m: float
    hazardous: bool = False
    priority: int = 0


@dataclass
class Berth:
    number: int
    length_m: float
    depth_m: float
    near_passengers: bool = False
    occupied_by: str | None = None
    history: list[str] = field(default_factory=list)


def fits(vessel: Vessel, berth: Berth, tide_m: float) -> bool:
    """A vessel needs 10 percent spare length, and clearance under the keel at the current tide."""
    if berth.occupied_by is not None:
        return False
    if vessel.hazardous and berth.near_passengers:
        return False
    if vessel.length_m * 1.1 > berth.length_m:
        return False
    return berth.depth_m + tide_m - vessel.draught_m >= UNDER_KEEL_CLEARANCE_M


def choose_berth(vessel: Vessel, berths: list[Berth], tide_m: float) -> Berth | None:
    """Pick the shortest berth that fits, which keeps the long berths free for long vessels."""
    options = [berth for berth in berths if fits(vessel, berth, tide_m)]
    return min(options, key=lambda berth: (berth.length_m, berth.number), default=None)


def arrival_order(queue: list[tuple[Vessel, int]]) -> list[Vessel]:
    """Sort by priority. A vessel that has waited longer than MAX_WAIT_MINUTES goes first."""

    def key(item: tuple[Vessel, int]) -> tuple[bool, int, int]:
        vessel, waited = item
        return (waited <= MAX_WAIT_MINUTES, -vessel.priority, -waited)

    return [vessel for vessel, _ in sorted(queue, key=key)]


def release(berth: Berth) -> None:
    """Free a berth and remember the last twenty vessels that used it."""
    if berth.occupied_by is None:
        raise ValueError(f"Berth {berth.number} is already empty")
    berth.history = [*berth.history, berth.occupied_by][-20:]
    berth.occupied_by = None
