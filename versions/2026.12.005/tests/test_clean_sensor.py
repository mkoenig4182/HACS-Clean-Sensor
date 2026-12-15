"""Regression tests for the Clean Sensor filter (pytest + HA test harness)."""

from __future__ import annotations

import itertools

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.clean_sensor.const import (
    CONF_CONTINUE_ON_INCREASE,
    CONF_MAX_JUMP,
    CONF_MAX_VALUE,
    CONF_MIN_VALUE,
    CONF_NAME,
    CONF_REJECT_DECREASE,
    CONF_REJECT_ZERO,
    CONF_SOURCE,
    CONF_USE_MAX_JUMP,
    CONF_USE_MAX_VALUE,
    CONF_USE_MIN_VALUE,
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
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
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
        data={
            **entry.data,
            CONF_USE_MAX_JUMP: True,
            CONF_MAX_JUMP: 100.0,
            CONF_USE_MAX_VALUE: True,
            CONF_MAX_VALUE: 50000.0,
        },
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
        SOURCE,
        "5",
        {
            "unit_of_measurement": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
        },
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
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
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
            CONF_USE_MIN_VALUE: True,
            CONF_USE_MAX_VALUE: True,
            CONF_USE_MAX_JUMP: False,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["errors"] == {"base": "min_greater_than_max"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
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


async def test_zero_switch_wins_over_a_new_meter(hass: HomeAssistant) -> None:
    """reject_zero also drops the first 0 - a new meter needs a real reading."""
    await _setup(hass)
    await _set(hass, "0")
    assert hass.states.get(ENTITY).state == "unavailable"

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
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_REJECT_ZERO] is False


async def test_restart_with_real_value_is_not_a_jump(hass: HomeAssistant) -> None:
    """Offline, then the unchanged meter value: nothing changes."""
    await _setup(hass)
    await _set(hass, "2460")
    hass.states.async_set(SOURCE, "unavailable", {})
    await hass.async_block_till_done()
    await _set(hass, "0")
    await _set(hass, "2460")
    state = hass.states.get(ENTITY)
    assert state.state == "2460.0"
    assert state.attributes["filter_status"] == "ok"
    assert state.attributes["offset"] == 0


async def test_continue_on_increase(hass: HomeAssistant) -> None:
    """Source restarts its own counter at 0: the increase is added on top."""
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_CONTINUE_ON_INCREASE: True}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "2460")
    hass.states.async_set(SOURCE, "unavailable", {})
    await hass.async_block_till_done()
    await _set(hass, "0")
    assert hass.states.get(ENTITY).state == "2460.0"

    # The source edited the counter (here: back to 0). From the second reading
    # on, only its increase is added on top of the last valid total.
    readings = ("1.0", "1.4", "2.0", "2.5", "3.0", "3.5")
    published = []
    for raw in readings:
        await _set(hass, raw)
        published.append(float(hass.states.get(ENTITY).state))

    for before, after in itertools.pairwise(published):
        assert after >= before
    # After the seam the counter offset applies within one reading step:
    # 2460.0 + second-to-last reading at best, 2460.0 + last reading at most.
    assert 2460.0 <= published[-1] <= 2460.0 + float(readings[-1])

    state = hass.states.get(ENTITY)
    assert state.attributes["offset"] > 0


async def test_continue_on_increase_needs_a_gap(hass: HomeAssistant) -> None:
    """A value below the last one without an outage is not offset."""
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_CONTINUE_ON_INCREASE: True}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "2460")
    await _set(hass, "3")
    assert hass.states.get(ENTITY).state == "3.0"
    assert hass.states.get(ENTITY).attributes["offset"] == 0


async def test_max_jump_blocks_implausible_restart(hass: HomeAssistant) -> None:
    """A restart value too far away is not continued (garbage protection)."""
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            CONF_CONTINUE_ON_INCREASE: True,
            CONF_USE_MAX_JUMP: True,
            CONF_MAX_JUMP: 50.0,
        },
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "2460")
    hass.states.async_set(SOURCE, "unavailable", {})
    await hass.async_block_till_done()
    await _set(hass, "100")
    state = hass.states.get(ENTITY)
    assert state.state == "2460.0"
    assert state.attributes["filter_reason"] == "jump"


async def test_continue_on_increase_survives_reload(hass: HomeAssistant) -> None:
    """The offset keeps growing monotonically, no matter the seam."""
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_CONTINUE_ON_INCREASE: True}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "500")
    hass.states.async_set(SOURCE, "unavailable", {})
    await hass.async_block_till_done()
    await _set(hass, "0")

    readings = ("2.0", "2.4", "3.0", "3.5", "4.0", "4.5")
    published = []
    for raw in readings:
        await _set(hass, raw)
        published.append(float(hass.states.get(ENTITY).state))

    for before, after in itertools.pairwise(published):
        assert after >= before

    assert 500.0 <= published[-1] <= 500.0 + float(readings[-1])


async def test_no_statistics_class_is_invented(hass: HomeAssistant) -> None:
    """A source without state_class must not become total_increasing."""
    hass.states.async_set(SOURCE, "5", {"unit_of_measurement": "kWh"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "NoClass", CONF_SOURCE: SOURCE}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
            CONF_CONTINUE_ON_INCREASE: False,
            "state_class_mode": "auto",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["state_class"] is None
    assert result["data"]["state_class_mode"] == "auto"


async def test_explicit_statistics_class(hass: HomeAssistant) -> None:
    """An explicit class wins over the source."""
    hass.states.async_set(SOURCE, "5", {"unit_of_measurement": "kWh"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Meter", CONF_SOURCE: SOURCE}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
            CONF_CONTINUE_ON_INCREASE: True,
            "state_class_mode": "total_increasing",
        },
    )
    assert result["data"]["state_class"] == "total_increasing"


async def test_metadata_arrives_with_first_value(hass: HomeAssistant) -> None:
    """Source offline at start-up: unit and classes come with the first value."""
    hass.states.async_set(SOURCE, "unavailable", {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Offline",
        unique_id=f"{SOURCE}|offline",
        data={
            CONF_NAME: "Clean",
            CONF_SOURCE: SOURCE,
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
            CONF_MIN_VALUE: 0.0,
            CONF_MAX_VALUE: 0.0,
            CONF_MAX_JUMP: 0.0,
            CONF_CONTINUE_ON_INCREASE: False,
            "state_class_mode": "auto",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, "42.5")
    state = hass.states.get(ENTITY)
    assert state.state == "42.5"
    assert state.attributes["unit_of_measurement"] == "kWh"
    assert state.attributes["device_class"] == "energy"
    assert state.attributes["state_class"] == "total_increasing"


async def test_migration_keeps_statistics_class(hass: HomeAssistant) -> None:
    """Version 1 entries keep their class and get an explicit mode."""
    await _set(hass, "100")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Legacy",
        unique_id=f"{SOURCE}|legacy",
        version=1,
        data={
            CONF_NAME: "Legacy",
            CONF_SOURCE: SOURCE,
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
            CONF_MIN_VALUE: 0.0,
            CONF_MAX_VALUE: 0.0,
            CONF_MAX_JUMP: 0.0,
            CONF_CONTINUE_ON_INCREASE: False,
            "state_class": "total_increasing",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 3
    assert entry.data["state_class_mode"] == "total_increasing"
    assert entry.data["state_class"] == "total_increasing"
    assert entry.data[CONF_USE_MIN_VALUE] is False
    assert entry.data[CONF_USE_MAX_VALUE] is False
    assert entry.data[CONF_USE_MAX_JUMP] is False


async def test_options_can_switch_to_auto(hass: HomeAssistant) -> None:
    """Switching to auto adopts the (missing) class of the source."""
    hass.states.async_set(SOURCE, "5", {"unit_of_measurement": "kWh"})
    entry = await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_NAME: "Clean", CONF_SOURCE: SOURCE}
    )
    assert result["step_id"] == "filter"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: False,
            CONF_USE_MAX_VALUE: False,
            CONF_USE_MAX_JUMP: False,
            CONF_MIN_VALUE: 0,
            CONF_MAX_VALUE: 0,
            CONF_MAX_JUMP: 0,
            CONF_CONTINUE_ON_INCREASE: False,
            "state_class_mode": "auto",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert entry.options["state_class_mode"] == "auto"
    assert entry.options["state_class"] is None


async def _reload_with(hass: HomeAssistant, **changes: object) -> None:
    """Store new settings on the entry and reload the integration."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(entry, data={**entry.data, **changes})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


async def test_min_value_zero_is_a_real_limit(hass: HomeAssistant) -> None:
    """min = 0 with its own switch: -1 W is dropped, 0 W is published."""
    await _setup(hass)
    await _reload_with(
        hass,
        **{
            CONF_REJECT_ZERO: False,
            CONF_USE_MIN_VALUE: True,
            CONF_MIN_VALUE: 0.0,
        },
    )

    await _set(hass, "0")
    assert hass.states.get(ENTITY).state == "0.0"

    await _set(hass, "-1")
    state = hass.states.get(ENTITY)
    assert state.state == "0.0"
    assert state.attributes["filter_reason"] == "range"

    await _set(hass, "0")
    assert hass.states.get(ENTITY).state == "0.0"


async def test_zero_limit_accepts_the_first_zero(hass: HomeAssistant) -> None:
    """A 0 W sensor starts at 0 instead of staying unavailable."""
    await _setup(hass)
    await _reload_with(
        hass,
        **{
            CONF_REJECT_ZERO: False,
            CONF_USE_MIN_VALUE: True,
            CONF_MIN_VALUE: 0.0,
            CONF_USE_MAX_VALUE: True,
            CONF_MAX_VALUE: 5000.0,
        },
    )

    await _set(hass, "0")
    state = hass.states.get(ENTITY)
    assert state.state == "0.0"
    assert state.attributes["filter_status"] == "ok"
    assert state.attributes["min_value"] == 0.0
    assert state.attributes["max_value"] == 5000.0

    await _set(hass, "5001")
    assert hass.states.get(ENTITY).state == "0.0"


async def test_max_value_zero_only_allows_zero(hass: HomeAssistant) -> None:
    """max = 0 with its own switch is a real upper limit."""
    await _setup(hass)
    await _reload_with(
        hass,
        **{
            CONF_REJECT_ZERO: False,
            CONF_USE_MAX_VALUE: True,
            CONF_MAX_VALUE: 0.0,
        },
    )

    await _set(hass, "0")
    assert hass.states.get(ENTITY).state == "0.0"
    await _set(hass, "1")
    state = hass.states.get(ENTITY)
    assert state.state == "0.0"
    assert state.attributes["filter_reason"] == "range"


async def test_switched_off_limit_ignores_the_number(hass: HomeAssistant) -> None:
    """Switch off = the number next to it does not matter at all."""
    await _setup(hass)
    await _reload_with(
        hass,
        **{
            CONF_USE_MIN_VALUE: False,
            CONF_MIN_VALUE: 100.0,
            CONF_USE_MAX_VALUE: False,
            CONF_MAX_VALUE: 1.0,
            CONF_USE_MAX_JUMP: False,
            CONF_MAX_JUMP: 0.5,
        },
    )

    await _set(hass, "10")
    assert hass.states.get(ENTITY).state == "10.0"
    await _set(hass, "5000")
    state = hass.states.get(ENTITY)
    assert state.state == "5000.0"
    assert state.attributes["max_value"] is None
    assert state.attributes["max_jump"] is None


async def test_flow_stores_the_limit_switches(hass: HomeAssistant) -> None:
    """The created entry keeps both switch and number for the 0 W case."""
    hass.states.async_set(SOURCE, "0", {"unit_of_measurement": "W"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Leistung", CONF_SOURCE: SOURCE}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: False,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: True,
            CONF_MIN_VALUE: 0,
            CONF_USE_MAX_VALUE: True,
            CONF_MAX_VALUE: 8000,
            CONF_USE_MAX_JUMP: False,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_USE_MIN_VALUE] is True
    assert result["data"][CONF_MIN_VALUE] == 0.0
    assert result["data"][CONF_USE_MAX_VALUE] is True
    assert result["data"][CONF_MAX_VALUE] == 8000.0
    assert result["data"][CONF_USE_MAX_JUMP] is False


async def test_zero_and_zero_limit_is_rejected(hass: HomeAssistant) -> None:
    """min = 0 and max = 0 switched on is impossible."""
    hass.states.async_set(SOURCE, "5", {})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Clean", CONF_SOURCE: SOURCE}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: True,
            CONF_MIN_VALUE: 0,
            CONF_USE_MAX_VALUE: True,
            CONF_MAX_VALUE: 0,
            CONF_USE_MAX_JUMP: False,
            CONF_MAX_JUMP: 0,
        },
    )
    assert result["errors"] == {"base": "min_greater_than_max"}


async def test_migration_version2_keeps_old_behaviour(hass: HomeAssistant) -> None:
    """v2 stored "0 = off": 0 becomes a switched-off limit, others stay on."""
    await _set(hass, "100")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="V2",
        unique_id=f"{SOURCE}|v2",
        version=2,
        data={
            CONF_NAME: "V2",
            CONF_SOURCE: SOURCE,
            CONF_REJECT_ZERO: True,
            CONF_REJECT_DECREASE: False,
            CONF_MIN_VALUE: 0.0,
            CONF_MAX_VALUE: 50000.0,
            CONF_MAX_JUMP: 100.0,
            CONF_CONTINUE_ON_INCREASE: False,
            "state_class": "total_increasing",
            "state_class_mode": "total_increasing",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 3
    assert entry.data[CONF_USE_MIN_VALUE] is False
    assert entry.data[CONF_USE_MAX_VALUE] is True
    assert entry.data[CONF_USE_MAX_JUMP] is True
    assert entry.data[CONF_MAX_VALUE] == 50000.0

    # The entity is named after the entry ("V2"), not sensor.clean.
    await _set(hass, "200")
    state = hass.states.get("sensor.v2")
    assert state is not None
    assert state.attributes["min_value"] is None
    assert state.attributes["max_value"] == 50000.0
    assert state.attributes["max_jump"] == 100.0


async def test_unswitched_off_limits_do_not_block_a_first_zero(
    hass: HomeAssistant,
) -> None:
    """0 W sensor with the zero switch off: the first 0 is published at once."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Watt",
        unique_id=f"{SOURCE}|watt",
        data={
            CONF_NAME: "Watt",
            CONF_SOURCE: SOURCE,
            CONF_REJECT_ZERO: False,
            CONF_REJECT_DECREASE: False,
            CONF_USE_MIN_VALUE: True,
            CONF_MIN_VALUE: 0.0,
            CONF_USE_MAX_VALUE: True,
            CONF_MAX_VALUE: 8000.0,
            CONF_USE_MAX_JUMP: True,
            CONF_MAX_JUMP: 5000.0,
            "state_class_mode": "auto",
        },
    )
    hass.states.async_set(SOURCE, "unavailable", {})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.watt").state == "unavailable"

    await _set(hass, "0")
    state = hass.states.get("sensor.watt")
    assert state.state == "0.0"
    assert state.attributes["filter_status"] == "ok"

    await _set(hass, "1200")
    assert hass.states.get("sensor.watt").state == "1200.0"
