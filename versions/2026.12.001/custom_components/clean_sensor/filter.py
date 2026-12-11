"""Pure filter logic for the Clean Sensor integration.

No Home Assistant imports on purpose: the decision table is easy to test and
is shared by the sensor entity and the local tests.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .const import (
    REASON_DECREASE,
    REASON_INVALID,
    REASON_JUMP,
    REASON_RANGE,
    REASON_ZERO,
)


@dataclass(frozen=True)
class Decision:
    """Result of one plausibility check."""

    accepted: bool
    value: float | None
    reason: str
    first_value: bool = False


def to_float(raw: Any) -> float | None:
    """Return a finite float or None for anything unusable."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    return value


def evaluate(
    raw: Any,
    last_valid: float | None,
    *,
    reject_zero: bool = True,
    reject_decrease: bool = False,
    min_value: float = 0.0,
    max_value: float = 0.0,
    max_jump: float = 0.0,
) -> Decision:
    """Check one raw source value and decide whether it may be published.

    ``min_value``, ``max_value`` and ``max_jump`` of ``0`` mean "disabled".
    Without a last valid value only the absolute checks apply: a meter that
    really starts at zero is adopted once, garbage is not.
    """
    value = to_float(raw)
    if value is None:
        return Decision(False, None, REASON_INVALID)

    # A zero (or negative) reading is the classic offline signature and must
    # never reach the statistics - except the very first value of a brand new
    # meter, which is adopted once.
    if reject_zero and value <= 0 and last_valid is not None:
        return Decision(False, value, REASON_ZERO)
    if min_value != 0 and value < min_value:
        return Decision(False, value, REASON_RANGE)
    if max_value != 0 and value > max_value:
        return Decision(False, value, REASON_RANGE)

    if last_valid is None:
        return Decision(True, value, "", first_value=True)

    if reject_decrease and value < last_valid:
        return Decision(False, value, REASON_DECREASE)
    if max_jump != 0 and abs(value - last_valid) > abs(max_jump):
        return Decision(False, value, REASON_JUMP)

    return Decision(True, value, "")
