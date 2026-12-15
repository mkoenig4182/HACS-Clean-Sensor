"""Config and options flow for the Clean Sensor integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.util import slugify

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
    CONFIG_ENTRY_VERSION,
    DEFAULT_CONTINUE_ON_INCREASE,
    DEFAULT_MAX_JUMP,
    DEFAULT_MAX_VALUE,
    DEFAULT_MIN_VALUE,
    DEFAULT_REJECT_DECREASE,
    DEFAULT_REJECT_ZERO,
    DEFAULT_USE_MAX_JUMP,
    DEFAULT_USE_MAX_VALUE,
    DEFAULT_USE_MIN_VALUE,
    DOMAIN,
    STATE_CLASS_MODE_AUTO,
    STATE_CLASS_MODE_OPTIONS,
)


def _as_float(value: Any, default: float) -> float:
    """Return a float or the given default."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _source_attributes(
    hass: HomeAssistant, entity_id: str
) -> tuple[Any, Any, Any] | None:
    """Return (unit, device_class, state_class) of the source, if it exists."""
    state = hass.states.get(entity_id)
    if state is None:
        return None
    return (
        state.attributes.get(ATTR_UNIT_OF_MEASUREMENT),
        state.attributes.get(ATTR_DEVICE_CLASS),
        state.attributes.get(ATTR_STATE_CLASS),
    )


def _source_state_note(hass: HomeAssistant, entity_id: str) -> str:
    """Describe the current source state for the form description."""
    state = hass.states.get(entity_id)
    if state is None:
        return "nicht gefunden"
    if state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return "aktuell nicht verfuegbar (Filter wartet)"
    return f"aktuell {state.state}"


def _user_schema(
    defaults: dict[str, Any] | None = None,
    exclude: list[str] | None = None,
) -> vol.Schema:
    """First step: name and source entity."""
    defaults = defaults or {}
    entity_config: dict[str, Any] = {"domain": "sensor"}
    if exclude:
        entity_config["exclude_entities"] = exclude

    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=str(defaults.get(CONF_NAME) or "")
            ): selector.TextSelector(),
            vol.Required(
                CONF_SOURCE,
                default=defaults.get(CONF_SOURCE) or vol.UNDEFINED,
            ): selector.EntitySelector(selector.EntitySelectorConfig(**entity_config)),
        }
    )


def _filter_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Second step: the plausibility rules."""
    defaults = defaults or {}
    number = selector.NumberSelector(
        selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX, step="any")
    )
    return vol.Schema(
        {
            vol.Optional(
                CONF_REJECT_ZERO,
                default=bool(defaults.get(CONF_REJECT_ZERO, DEFAULT_REJECT_ZERO)),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_REJECT_DECREASE,
                default=bool(
                    defaults.get(CONF_REJECT_DECREASE, DEFAULT_REJECT_DECREASE)
                ),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_USE_MIN_VALUE,
                default=bool(defaults.get(CONF_USE_MIN_VALUE, DEFAULT_USE_MIN_VALUE)),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_MIN_VALUE,
                default=_as_float(defaults.get(CONF_MIN_VALUE), DEFAULT_MIN_VALUE),
            ): number,
            vol.Optional(
                CONF_USE_MAX_VALUE,
                default=bool(defaults.get(CONF_USE_MAX_VALUE, DEFAULT_USE_MAX_VALUE)),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_MAX_VALUE,
                default=_as_float(defaults.get(CONF_MAX_VALUE), DEFAULT_MAX_VALUE),
            ): number,
            vol.Optional(
                CONF_USE_MAX_JUMP,
                default=bool(defaults.get(CONF_USE_MAX_JUMP, DEFAULT_USE_MAX_JUMP)),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_MAX_JUMP,
                default=_as_float(defaults.get(CONF_MAX_JUMP), DEFAULT_MAX_JUMP),
            ): number,
            vol.Optional(
                CONF_STATE_CLASS_MODE,
                default=str(
                    defaults.get(CONF_STATE_CLASS_MODE) or STATE_CLASS_MODE_AUTO
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=STATE_CLASS_MODE_OPTIONS,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_CONTINUE_ON_INCREASE,
                default=bool(
                    defaults.get(
                        CONF_CONTINUE_ON_INCREASE, DEFAULT_CONTINUE_ON_INCREASE
                    )
                ),
            ): selector.BooleanSelector(),
        }
    )


def _enabled_limit(
    user_input: dict[str, Any],
    use_key: str,
    value_key: str,
    default: float,
) -> float | None:
    """Return the limit if its switch is on, else None (not checked)."""
    if not bool(user_input.get(use_key, False)):
        return None
    return _as_float(user_input.get(value_key), default)


def _validate_filter(user_input: dict[str, Any]) -> dict[str, str]:
    """Check the numeric limits of the filter step."""
    min_value = _enabled_limit(
        user_input, CONF_USE_MIN_VALUE, CONF_MIN_VALUE, DEFAULT_MIN_VALUE
    )
    max_value = _enabled_limit(
        user_input, CONF_USE_MAX_VALUE, CONF_MAX_VALUE, DEFAULT_MAX_VALUE
    )
    if min_value is not None and max_value is not None and min_value >= max_value:
        return {"base": "min_greater_than_max"}
    return {}


def _build_settings(
    hass: HomeAssistant,
    entry: dict[str, Any],
    *,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge the form input with the attributes inherited from the source."""
    existing = existing or {}
    source = str(entry.get(CONF_SOURCE) or "")
    attributes = _source_attributes(hass, source)
    if attributes is None:
        attributes = (
            existing.get(CONF_UNIT_OF_MEASUREMENT),
            existing.get(CONF_DEVICE_CLASS),
            existing.get(CONF_STATE_CLASS),
        )

    unit, device_class, source_state_class = attributes
    if unit is None:
        unit = existing.get(CONF_UNIT_OF_MEASUREMENT)
    if not device_class:
        device_class = existing.get(CONF_DEVICE_CLASS)

    # Never invent a statistics class: "auto" mirrors the source exactly.
    mode = str(entry.get(CONF_STATE_CLASS_MODE) or STATE_CLASS_MODE_AUTO)
    if mode == STATE_CLASS_MODE_AUTO:
        state_class = source_state_class
        if state_class in (None, "", "none"):
            # Source offline or without a class: keep what was stored before.
            state_class = existing.get(CONF_STATE_CLASS)
    else:
        state_class = None if mode == "none" else mode

    return {
        CONF_NAME: str(entry.get(CONF_NAME) or "").strip(),
        CONF_SOURCE: source,
        CONF_REJECT_ZERO: bool(entry.get(CONF_REJECT_ZERO, DEFAULT_REJECT_ZERO)),
        CONF_REJECT_DECREASE: bool(
            entry.get(CONF_REJECT_DECREASE, DEFAULT_REJECT_DECREASE)
        ),
        CONF_USE_MIN_VALUE: bool(entry.get(CONF_USE_MIN_VALUE, DEFAULT_USE_MIN_VALUE)),
        CONF_USE_MAX_VALUE: bool(entry.get(CONF_USE_MAX_VALUE, DEFAULT_USE_MAX_VALUE)),
        CONF_USE_MAX_JUMP: bool(entry.get(CONF_USE_MAX_JUMP, DEFAULT_USE_MAX_JUMP)),
        CONF_MIN_VALUE: _as_float(entry.get(CONF_MIN_VALUE), DEFAULT_MIN_VALUE),
        CONF_MAX_VALUE: _as_float(entry.get(CONF_MAX_VALUE), DEFAULT_MAX_VALUE),
        CONF_MAX_JUMP: _as_float(entry.get(CONF_MAX_JUMP), DEFAULT_MAX_JUMP),
        CONF_CONTINUE_ON_INCREASE: bool(
            entry.get(CONF_CONTINUE_ON_INCREASE, DEFAULT_CONTINUE_ON_INCREASE)
        ),
        CONF_UNIT_OF_MEASUREMENT: unit,
        CONF_DEVICE_CLASS: device_class,
        CONF_STATE_CLASS: state_class,
        CONF_STATE_CLASS_MODE: mode,
    }


def _unique_id(source: str, name: str) -> str:
    """Stable id from source and name (one filter per source and name)."""
    return f"{source}|{slugify(name)}"


def _unique_id_taken(
    hass: HomeAssistant, unique_id: str, own_entry_id: str | None = None
) -> bool:
    """Return True if another entry already uses this unique id."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == own_entry_id:
            continue
        if entry.unique_id == unique_id:
            return True
    return False


class CleanSensorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a new filtered sensor."""

    VERSION = CONFIG_ENTRY_VERSION

    def __init__(self) -> None:
        """Initialise the flow."""
        self._name = ""
        self._source = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: name and source entity."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}

        if user_input is not None:
            name = str(user_input.get(CONF_NAME) or "").strip()
            source = str(user_input.get(CONF_SOURCE) or "")

            if not name:
                errors["base"] = "name_required"
            elif self.hass.states.get(source) is None:
                errors["base"] = "source_not_found"
                placeholders["source"] = source
            elif _unique_id_taken(self.hass, _unique_id(source, name)):
                errors["base"] = "already_configured"
            else:
                self._name = name
                self._source = source
                return await self.async_step_filter()

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_filter(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: plausibility rules, then create the entry."""
        attributes = _source_attributes(self.hass, self._source) or (None, None, None)
        placeholders = {
            "source": self._source,
            "state": _source_state_note(self.hass, self._source),
            "unit": str(attributes[0] or "-"),
            "device_class": str(attributes[1] or "-"),
            "state_class": str(attributes[2] or "-"),
        }

        if user_input is not None:
            errors = _validate_filter(user_input)
            if not errors:
                settings = _build_settings(
                    self.hass,
                    {**user_input, CONF_NAME: self._name, CONF_SOURCE: self._source},
                )
                await self.async_set_unique_id(
                    _unique_id(self._source, settings[CONF_NAME])
                )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=settings[CONF_NAME], data=settings)

            return self.async_show_form(
                step_id="filter",
                data_schema=_filter_schema(user_input),
                errors=errors,
                description_placeholders=placeholders,
            )

        return self.async_show_form(
            step_id="filter",
            data_schema=_filter_schema(),
            errors={},
            description_placeholders=placeholders,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return CleanSensorOptionsFlow()


class CleanSensorOptionsFlow(OptionsFlow):
    """Edit an existing filtered sensor."""

    def __init__(self) -> None:
        """Initialise the flow."""
        self._name = ""
        self._source = ""

    def _current_settings(self) -> dict[str, Any]:
        """Merge stored data and options (options win)."""
        entry = self.config_entry
        settings: dict[str, Any] = dict(entry.data)
        settings.update(dict(entry.options))
        settings[CONF_NAME] = str(settings.get(CONF_NAME) or entry.title or "")
        return settings

    def _own_entity_id(self) -> str | None:
        """Return the helper's own entity id."""
        return er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, self.config_entry.entry_id
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: name and source entity."""
        current = self._current_settings()
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}

        if user_input is not None:
            name = str(user_input.get(CONF_NAME) or "").strip()
            source = str(user_input.get(CONF_SOURCE) or "")

            if not name:
                errors["base"] = "name_required"
            elif self.hass.states.get(source) is None:
                errors["base"] = "source_not_found"
                placeholders["source"] = source
            elif self._own_entity_id() == source:
                errors["base"] = "source_is_self"
            elif _unique_id_taken(
                self.hass,
                _unique_id(source, name),
                self.config_entry.entry_id,
            ):
                errors["base"] = "already_configured"
            else:
                self._name = name
                self._source = source
                return await self.async_step_filter()

            current = {
                **current,
                CONF_NAME: name or current[CONF_NAME],
                CONF_SOURCE: source,
            }

        exclude = [self._own_entity_id() or ""]
        return self.async_show_form(
            step_id="init",
            data_schema=_user_schema(
                {
                    CONF_NAME: current[CONF_NAME],
                    CONF_SOURCE: current.get(CONF_SOURCE),
                },
                [item for item in exclude if item],
            ),
            errors=errors,
            description_placeholders={
                "source": str(current.get(CONF_SOURCE) or "-"),
                **placeholders,
            },
        )

    async def async_step_filter(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: change the plausibility rules."""
        current = self._current_settings()
        attributes = _source_attributes(self.hass, self._source) or (
            current.get(CONF_UNIT_OF_MEASUREMENT),
            current.get(CONF_DEVICE_CLASS),
            current.get(CONF_STATE_CLASS),
        )
        placeholders = {
            "source": self._source,
            "state": _source_state_note(self.hass, self._source),
            "unit": str(attributes[0] or "-"),
            "device_class": str(attributes[1] or "-"),
            "state_class": str(attributes[2] or "-"),
        }

        if user_input is not None:
            errors = _validate_filter(user_input)
            if not errors:
                settings = _build_settings(
                    self.hass,
                    {**user_input, CONF_NAME: self._name, CONF_SOURCE: self._source},
                    existing=current,
                )
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    title=settings[CONF_NAME],
                    unique_id=_unique_id(settings[CONF_SOURCE], settings[CONF_NAME]),
                )
                return self.async_create_entry(title="", data=settings)

            return self.async_show_form(
                step_id="filter",
                data_schema=_filter_schema(user_input),
                errors=errors,
                description_placeholders=placeholders,
            )

        return self.async_show_form(
            step_id="filter",
            data_schema=_filter_schema(current),
            errors={},
            description_placeholders=placeholders,
        )
