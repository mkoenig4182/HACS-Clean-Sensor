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
    REASON_OFFSET,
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
    adopt_offset: float | None = None
    after_gap: bool = False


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
    min_value: float | None = None,
    max_value: float | None = None,
    max_jump: float | None = None,
    continue_on_increase: bool = False,
    gap: bool = False,
) -> Decision:
    """Check one raw source value and decide whether it may be published.

    ``min_value``, ``max_value`` and ``max_jump`` of ``None`` mean "not
    checked". Any number - including ``0`` - is a real limit, so a sensor that
    reports 0 W can use ``0`` as its lower bound.

    ``reject_zero`` is a separate switch: while it is on, every zero or
    negative reading is dropped, even the very first one (a new meter has to
    report a positive reading once, otherwise no statistics are started).

    ``gap`` means the source was invalid (offline/zero) since the last
    published value. With ``continue_on_increase`` a source that restarts its
    own counter near zero is then continued seamlessly: the returned
    ``adopt_offset`` has to be added to ``value`` to keep the total.
    """
    value = to_float(raw)
    if value is None:
        return Decision(False, None, REASON_INVALID)

    # A zero (or negative) reading is the classic offline signature and must
    # never reach the statistics.
    if reject_zero and value <= 0:
        return Decision(False, value, REASON_ZERO)
    if min_value is not None and value < min_value:
        return Decision(False, value, REASON_RANGE)
    if max_value is not None and value > max_value:
        return Decision(False, value, REASON_RANGE)

    if last_valid is None:
        return Decision(True, value, "", first_value=True)

    # Never continue after a value that is too far away (garbage or real reset).
    if max_jump is not None and abs(value - last_valid) > abs(max_jump):
        return Decision(False, value, REASON_JUMP, after_gap=gap)

    if continue_on_increase and gap and value < last_valid:
        # The source restarted its own counter (often at 0) during the outage:
        # continue the total on top of the last valid value.
        return Decision(
            True,
            value,
            REASON_OFFSET,
            adopt_offset=last_valid - value,
            after_gap=True,
        )

    if reject_decrease and value < last_valid:
        return Decision(False, value, REASON_DECREASE, after_gap=gap)

    return Decision(True, value, "", after_gap=gap)
