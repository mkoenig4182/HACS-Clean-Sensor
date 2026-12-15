"""Sensor platform for the Clean Sensor integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import (
    ATTR_STATE_CLASS,
    CONF_CONTINUE_ON_INCREASE,
    CONF_DEVICE_CLASS,
    CONF_MAX_JUMP,
    CONF_MAX_VALUE,
    CONF_MIN_VALUE,
    CONF_NAME,
    CONF_REJECT_DECREASE,
    CONF_REJECT_ZERO,
    CONF_SOURCE,
    CONF_STATE_CLASS,
    CONF_STATE_CLASS_MODE,
    CONF_UNIT_OF_MEASUREMENT,
    CONF_USE_MAX_JUMP,
    CONF_USE_MAX_VALUE,
    CONF_USE_MIN_VALUE,
    DEFAULT_CONTINUE_ON_INCREASE,
    DEFAULT_MAX_JUMP,
    DEFAULT_MAX_VALUE,
    DEFAULT_MIN_VALUE,
    DEFAULT_REJECT_DECREASE,
    DEFAULT_REJECT_ZERO,
    DEFAULT_USE_MAX_JUMP,
    DEFAULT_USE_MAX_VALUE,
    DEFAULT_USE_MIN_VALUE,
    REASON_GAP,
    REASON_OFFSET,
    STATE_CLASS_MODE_AUTO,
    STATUS_HELD,
    STATUS_OK,
    STATUS_WAITING,
)
from .filter import Decision, evaluate, to_float

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the filtered sensor from a config entry."""
    async_add_entities([CleanSensor(config_entry)])


class CleanSensor(SensorEntity, RestoreEntity):
    """Mirror one source sensor but only publish plausible values."""

    _attr_should_poll = False
    _attr_has_entity_name = False

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialise the sensor from the stored settings."""
        self._config_entry = config_entry
        settings: dict[str, Any] = dict(config_entry.data)
        settings.update(dict(config_entry.options))

        self._source = str(settings.get(CONF_SOURCE) or "")
        self._attr_unique_id = config_entry.entry_id
        self._attr_name = str(settings.get(CONF_NAME) or config_entry.title)
        self._unit = settings.get(CONF_UNIT_OF_MEASUREMENT)
        self._device_class_raw = settings.get(CONF_DEVICE_CLASS)
        self._state_class_raw = settings.get(CONF_STATE_CLASS)
        self._state_class_mode = str(
            settings.get(CONF_STATE_CLASS_MODE) or STATE_CLASS_MODE_AUTO
        )
        self._unit_warned = False

        self._reject_zero = bool(settings.get(CONF_REJECT_ZERO, DEFAULT_REJECT_ZERO))
        self._reject_decrease = bool(
            settings.get(CONF_REJECT_DECREASE, DEFAULT_REJECT_DECREASE)
        )
        # A limit only counts while its switch is on; the stored number is
        # passed as None otherwise, so a real limit of 0 works.
        self._min_value = _limit(
            settings,
            CONF_USE_MIN_VALUE,
            CONF_MIN_VALUE,
            DEFAULT_USE_MIN_VALUE,
            DEFAULT_MIN_VALUE,
        )
        self._max_value = _limit(
            settings,
            CONF_USE_MAX_VALUE,
            CONF_MAX_VALUE,
            DEFAULT_USE_MAX_VALUE,
            DEFAULT_MAX_VALUE,
        )
        self._max_jump = _limit(
            settings,
            CONF_USE_MAX_JUMP,
            CONF_MAX_JUMP,
            DEFAULT_USE_MAX_JUMP,
            DEFAULT_MAX_JUMP,
        )
        self._continue_on_increase = bool(
            settings.get(CONF_CONTINUE_ON_INCREASE, DEFAULT_CONTINUE_ON_INCREASE)
        )

        self._last_valid: float | None = None
        self._offset = 0.0
        self._gap = False
        self._status = STATUS_WAITING
        self._reason = ""
        self._last_rejected_value: float | None = None
        self._last_rejected_at: str | None = None
        self._last_reject_key: tuple[Any, str] | None = None
        self._rejected_count = 0

        self._apply_metadata()

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Unit taken from the source (set after start-up if missing)."""
        return self._unit

    def _apply_metadata(self) -> None:
        """Push unit and classes into the HA attributes after a change."""
        self._attr_native_unit_of_measurement = self._unit
        self._attr_device_class = self._parse_device_class(self._device_class_raw)
        self._attr_state_class = self._parse_state_class(self._state_class_raw)

    @staticmethod
    def _parse_device_class(value: Any) -> SensorDeviceClass | None:
        """Convert a stored device class into the enum, if possible."""
        if not value:
            return None
        try:
            return SensorDeviceClass(value)
        except ValueError:
            return None

    def _parse_state_class(self, value: Any) -> SensorStateClass | None:
        """Convert the stored state class, skipping it without a unit."""
        if not value or value == "none":
            return None
        if self._unit is None:
            return None
        try:
            return SensorStateClass(value)
        except ValueError:
            return None

    @property
    def available(self) -> bool:
        """Stay unavailable until a plausible value has been accepted."""
        return self._last_valid is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the source and everything the filter did."""
        return {
            "source_entity": self._source,
            "filter_status": self._status,
            "filter_reason": self._reason or None,
            "continue_on_increase": self._continue_on_increase,
            "min_value": self._min_value,
            "max_value": self._max_value,
            "max_jump": self._max_jump,
            "offset": self._offset,
            "last_valid_value": self._last_valid,
            "last_rejected_value": self._last_rejected_value,
            "last_rejected_at": self._last_rejected_at,
            "rejected_count": self._rejected_count,
        }

    async def async_added_to_hass(self) -> None:
        """Restore the last valid value and start listening to the source."""
        await super().async_added_to_hass()

        last_state = await self.async_get_last_state()
        if last_state is not None:
            restored = to_float(last_state.state)
            if restored is not None:
                self._last_valid = restored
                self._attr_native_value = restored
                self._status = STATUS_OK
                self._offset = _as_float(
                    last_state.attributes.get("offset"), self._offset
                )

        self._inherit_attributes()
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self._source], self._handle_source_event
            )
        )
        self._apply(self.hass.states.get(self._source))

    @callback
    def _handle_source_event(self, event: Event) -> None:
        """Re-check the source whenever it changes."""
        self.async_set_context(event.context)
        self._apply(event.data.get("new_state"))
        self.async_write_ha_state()

    def _inherit_attributes(self) -> None:
        """Take unit, device class and state class from the source."""
        state = self.hass.states.get(self._source)
        if state is None:
            return

        source_unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if source_unit and source_unit != self._unit:
            if self._unit is not None and not self._unit_warned:
                self._unit_warned = True
                _LOGGER.warning(
                    "Clean Sensor %s: Einheit der Quelle %s ist %s statt %s - "
                    "die Quelle hat Vorrang",
                    self.entity_id,
                    self._source,
                    source_unit,
                    self._unit,
                )
            self._unit = source_unit

        source_device_class = state.attributes.get(ATTR_DEVICE_CLASS)
        if not self._device_class_raw and source_device_class:
            self._device_class_raw = source_device_class

        if self._state_class_mode == STATE_CLASS_MODE_AUTO:
            source_state_class = state.attributes.get(ATTR_STATE_CLASS)
            if source_state_class:
                self._state_class_raw = source_state_class

        self._apply_metadata()

    def _base(self) -> float | None:
        """Last valid total without the offset.

        ``_last_valid`` always holds the published total; the filter has to
        compare the raw source value against the total minus the offset.
        """
        if self._last_valid is None:
            return None
        return self._last_valid - self._offset

    def _apply(self, state: Any) -> None:
        """Run the filter on a state object and cache the result."""
        raw: Any = None
        if state is not None and state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            raw = state.state

        if self._attr_native_value is None:
            # Nothing published yet: make sure the very first value already
            # carries unit and classes of the source (no repair dialogs).
            self._inherit_attributes()

        decision = evaluate(
            raw,
            self._base(),
            reject_zero=self._reject_zero,
            reject_decrease=self._reject_decrease,
            min_value=self._min_value,
            max_value=self._max_value,
            max_jump=self._max_jump,
            continue_on_increase=self._continue_on_increase,
            gap=self._gap,
        )

        if decision.accepted and decision.value is not None:
            if decision.adopt_offset is not None:
                # Only the first restart counts; afterwards the raw value
                # already contains the increase of the restarted counter.
                self._offset = decision.adopt_offset
                self._reason = REASON_OFFSET
                _LOGGER.debug(
                    "Clean Sensor %s: Quelle %s startet neu, weiter bei %s (Offset %s)",
                    self.entity_id,
                    self._source,
                    decision.value + self._offset,
                    self._offset,
                )
            elif decision.after_gap:
                self._reason = REASON_OFFSET if self._offset else REASON_GAP
            else:
                self._reason = ""

            self._last_valid = decision.value + self._offset
            self._attr_native_value = self._last_valid
            self._status = STATUS_OK
            self._gap = False
            return

        self._remember_rejection(raw, decision)
        self._attr_native_value = self._last_valid
        self._status = STATUS_HELD if self._last_valid is not None else STATUS_WAITING
        self._reason = decision.reason
        self._gap = True

        if raw is None:
            return
        _LOGGER.debug(
            "Clean Sensor %s: Wert %s von %s verworfen (%s), halte %s",
            self.entity_id,
            raw,
            self._source,
            decision.reason,
            self._last_valid,
        )

    def _remember_rejection(self, raw: Any, decision: Decision) -> None:
        """Store the last rejected value and count real new rejections."""
        if decision.reason == "invalid":
            return

        value = decision.value
        if value is None:
            return

        key: tuple[Any, str] = (value, decision.reason)
        if key != self._last_reject_key:
            self._last_reject_key = key
            self._rejected_count += 1

        self._last_rejected_value = value
        self._last_rejected_at = dt_util.utcnow().isoformat()


def _as_float(value: Any, default: float) -> float:
    """Return a float or the given default."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _limit(
    settings: dict[str, Any],
    use_key: str,
    value_key: str,
    use_default: bool,
    value_default: float,
) -> float | None:
    """Return the limit if its switch is on, else None (not checked)."""
    if not bool(settings.get(use_key, use_default)):
        return None
    return _as_float(settings.get(value_key), value_default)
