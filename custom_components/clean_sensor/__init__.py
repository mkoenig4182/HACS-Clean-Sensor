"""Set up the Clean Sensor (filter) integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_MAX_JUMP,
    CONF_MAX_VALUE,
    CONF_MIN_VALUE,
    CONF_STATE_CLASS,
    CONF_STATE_CLASS_MODE,
    CONF_USE_MAX_JUMP,
    CONF_USE_MAX_VALUE,
    CONF_USE_MIN_VALUE,
    CONFIG_ENTRY_VERSION,
    PLATFORMS,
    STATE_CLASS_MODE_AUTO,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a filtered sensor from a config entry."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate old entries to the current schema."""
    if entry.version > CONFIG_ENTRY_VERSION:
        _LOGGER.error(
            "Eintrag %s hat Version %s, unterstuetzt wird %s",
            entry.title,
            entry.version,
            CONFIG_ENTRY_VERSION,
        )
        return False

    if entry.version == CONFIG_ENTRY_VERSION:
        return True

    data = dict(entry.data)
    version = entry.version

    if version < 2:
        # Version 1 stored only the resolved class. Keep it explicitly, so no
        # running statistics change silently; "auto" can be chosen in options.
        stored = data.get(CONF_STATE_CLASS)
        if stored in (None, ""):
            mode = STATE_CLASS_MODE_AUTO
        elif stored == "none":
            mode = "none"
        else:
            mode = str(stored)
        data[CONF_STATE_CLASS_MODE] = mode
        version = 2
        _LOGGER.info(
            "Eintrag %s auf Version 2 migriert (Statistik-Klasse: %s)",
            entry.title,
            mode,
        )

    if version < 3:
        # Before version 3 "0" meant "limit switched off": turn that into the
        # explicit switch so a real limit of 0 becomes possible.
        for use_key, value_key in (
            (CONF_USE_MIN_VALUE, CONF_MIN_VALUE),
            (CONF_USE_MAX_VALUE, CONF_MAX_VALUE),
            (CONF_USE_MAX_JUMP, CONF_MAX_JUMP),
        ):
            current = data.get(value_key)
            try:
                enabled = current is not None and float(current) != 0
            except (TypeError, ValueError):
                enabled = False
            data[use_key] = enabled
        version = 3
        _LOGGER.info(
            "Eintrag %s auf Version 3 migriert (Grenzwerte mit Schalter)",
            entry.title,
        )

    hass.config_entries.async_update_entry(entry, data=data, version=version)
    return True


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry after its settings changed."""
    await hass.config_entries.async_reload(entry.entry_id)
