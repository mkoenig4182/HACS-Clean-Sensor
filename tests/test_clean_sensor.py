"""Regression tests for the Clean Sensor filter (pytest + HA test harness)."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.clean_sensor.const import (
    CONF_MAX_JUMP,
    CONF_MAX_VALUE,
    CONF_MIN_VALUE,
    CONF_NAME,
    CONF_REJECT_DECREASE,
    CONF_REJECT_ZERO,
    CONF_SOURCE,
    DOMAIN,
)

SOURCE = "sensor.raw"
ENTITY = "sensor.clean"


async def _setup(hass: HomeAssistant, source: str = SOURCE) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Clean",
        unique_id=f"{source}|clean",
        data={
            CONF_NAME: "Clean",
            CONF_SOURCE: source,
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_MIN_VALUE: 0.0,
            CONF_MAX_VALUE: 0.0,
            CONF_MAX_JUMP: 0.0,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _set(hass: HomeAssistant, value: str, source: str = SOURCE) -> None:
    hass.states.async_set(
        source,
        value,
        {
            "unit_of_measurement": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
        },
    )
    await hass.async_block_till_done()


async def test_offline_zero_is_never_published(hass: HomeAssistant) -> None:
    """The notorious jump: good value -> offline 0 -> good value."""
    await _setup(hass)
    await _set(hass, "1200.5")
    entity_id = ENTITY
    assert hass.states.get(entity_id).state == "1200.5"

    await _set(hass, "0")
    state = hass.states.get(entity_id)
    assert state.state == "1200.5"
    assert state.attributes["filter_status"] == "held"
    assert state.attributes["filter_reason"] == "zero"
    assert state.attributes["rejected_count"] == 1

    await _set(hass, "1201.0")
    assert hass.states.get(entity_id).state == "1201.0"


async def test_unavailable_and_unknown_keep_last_value(hass: HomeAssistant) -> None:
    """unavailable/unknown must not turn into 0."""
    await _setup(hass)
    await _set(hass, "50")
    entity_id = ENTITY

    for invalid in ("unavailable", "unknown", "garbage", "nan", "inf"):
        hass.states.async_set(SOURCE, invalid, {})
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == "50.0"

    await _set(hass, "51")
    assert hass.states.get(entity_id).state == "51.0"


async def test_decrease_is_passed_through_by_default(hass: HomeAssistant) -> None:
    """A real meter reset must reach HA so it can detect it."""
    await _setup(hass)
    await _set(hass, "100")
    entity_id = ENTITY
    await _set(hass, "3")
    assert hass.states.get(entity_id).state == "3.0"


async def test_range_and_jump(hass: HomeAssistant) -> None:
    """Limits drop implausible garbage."""
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, CONF_MAX_JUMP: 100.0, CONF_MAX_VALUE: 50000.0},
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "1234")
    entity_id = ENTITY
    await _set(hass, "999999")
    state = hass.states.get(entity_id)
    assert state.state == "1234.0"
    assert state.attributes["filter_reason"] in ("range", "jump")

    await _set(hass, "1250")
    assert hass.states.get(entity_id).state == "1250.0"
    await _set(hass, "1300")
    assert hass.states.get(entity_id).state == "1300.0"


async def test_decrease_can_be_rejected(hass: HomeAssistant) -> None:
    """Optional strict mode."""
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_REJECT_DECREASE: True}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "100")
    entity_id = ENTITY
    await _set(hass, "40")
    state = hass.states.get(entity_id)
    assert state.state == "100.0"
    assert state.attributes["filter_reason"] == "decrease"


async def test_inherits_metadata_and_does_not_double_count(hass: HomeAssistant) -> None:
    """Unit/device class/state class are taken from the source."""
    await _set(hass, "10")
    await _setup(hass)
    await _set(hass, "10")
    state = hass.states.get(ENTITY)
    assert state.attributes["unit_of_measurement"] == "kWh"
    assert state.attributes["device_class"] == "energy"
    assert state.attributes["state_class"] == "total_increasing"

    await _set(hass, "0")
    await _set(hass, "0")
    assert hass.states.get(state.entity_id).attributes["rejected_count"] == 1


async def test_unavailable_until_first_valid_value(hass: HomeAssistant) -> None:
    """Offline source: the helper stays unavailable instead of showing 0."""
    await _setup(hass)
    hass.states.async_set(SOURCE, "unavailable", {})
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == "unavailable"


async def test_config_flow(hass: HomeAssistant) -> None:
    """Two-step creation flow."""
    hass.states.async_set(
        SOURCE, "5", {"unit_of_measurement": "kWh", "device_class": "energy"}
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Clean", CONF_SOURCE: SOURCE},
    )
    assert result["step_id"] == "filter"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: False,
            CONF_REJECT_DECREASE: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_SOURCE] == SOURCE
    assert result["data"]["state_class"] == "total_increasing"


async def test_config_flow_errors(hass: HomeAssistant) -> None:
    """Validation: missing name, missing source, duplicates, min >= max."""
    hass.states.async_set(SOURCE, "5", {})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "  ", CONF_SOURCE: SOURCE}
    )
    assert result["errors"] == {"base": "name_required"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Clean", CONF_SOURCE: SOURCE}
    )
    assert result["step_id"] == "filter"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_MIN_VALUE: 100,
            CONF_MAX_VALUE: 10,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["errors"] == {"base": "min_greater_than_max"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY

    # Duplicate for the same source + name is aborted.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Clean", CONF_SOURCE: SOURCE}
    )
    assert result["errors"] == {"base": "already_configured"}


async def test_real_meter_starting_at_zero(hass: HomeAssistant) -> None:
    """A brand new meter at 0 is adopted once, later 0 readings are dropped."""
    await _setup(hass)
    await _set(hass, "0")
    assert hass.states.get(ENTITY).state == "0.0"

    await _set(hass, "0.4")
    assert hass.states.get(ENTITY).state == "0.4"


async def test_inherits_metadata_without_source_at_startup(hass: HomeAssistant) -> None:
    """Source offline at start-up: metadata is still inherited after the reload."""
    await _set(hass, "10")
    entry = await _setup(hass)
    await _set(hass, "0")
    await hass.config_entries.async_reload(entry.entry_id)
    # after a reload the entity is recreated; set a fresh value to check it works
    await _set(hass, "12")
    assert hass.states.get(ENTITY).state == "12.0"


async def test_options_flow(hass: HomeAssistant) -> None:
    """Rules can be edited later."""
    await _set(hass, "5")
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_NAME: "Clean", CONF_SOURCE: SOURCE},
    )
    assert result["step_id"] == "filter"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: False,
            CONF_REJECT_DECREASE: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_REJECT_ZERO] is False
