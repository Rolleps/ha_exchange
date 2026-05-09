"""Exchange Calendar Integration for Home Assistant."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from datetime import datetime

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_SYNC_PAST_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SYNC_PAST_DAYS,
    DOMAIN,
    PLATFORMS,
)
from .coordinator import ExchangeCalendarCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Exchange Calendar from a config entry."""
    scan_interval = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
    sync_past_days = int(entry.options.get(CONF_SYNC_PAST_DAYS, DEFAULT_SYNC_PAST_DAYS))

    coordinator = ExchangeCalendarCoordinator(hass, entry, scan_interval, sync_past_days)
    coordinator.data = {}  # start with empty data, first sync runs in background

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_create_background_task(
        hass, coordinator.async_request_refresh(), "exchange_calendar_first_refresh"
    )

    # Register services
    async def handle_create_event(call: ServiceCall) -> None:
        """Handle create_event service call."""
        entry_id = call.data.get("config_entry_id")
        if entry_id and entry_id in hass.data[DOMAIN]:
            coord = hass.data[DOMAIN][entry_id]
        else:
            coord = coordinator

        calendar_id = call.data.get("calendar_id", "default")
        subject = call.data["subject"]
        start = call.data["start"]
        end = call.data["end"]
        description = call.data.get("description", "")
        location = call.data.get("location", "")
        all_day = call.data.get("all_day", False)

        success = await hass.async_add_executor_job(
            coord.create_event,
            calendar_id, subject, start, end, description, location, all_day
        )
        if success:
            await coord.async_refresh()

    async def handle_delete_event(call: ServiceCall) -> None:
        """Handle delete_event service call."""
        entry_id = call.data.get("config_entry_id")
        if entry_id and entry_id in hass.data[DOMAIN]:
            coord = hass.data[DOMAIN][entry_id]
        else:
            coord = coordinator

        event_id = call.data["event_id"]
        success = await hass.async_add_executor_job(coord.delete_event, event_id)
        if success:
            await coord.async_refresh()

    if not hass.services.has_service(DOMAIN, "create_event"):
        hass.services.async_register(
            DOMAIN,
            "create_event",
            handle_create_event,
            schema=vol.Schema({
                vol.Optional("config_entry_id"): str,
                vol.Optional("calendar_id", default="default"): str,
                vol.Required("subject"): str,
                vol.Required("start"): cv.datetime,
                vol.Required("end"): cv.datetime,
                vol.Optional("description", default=""): str,
                vol.Optional("location", default=""): str,
                vol.Optional("all_day", default=False): bool,
            }),
        )

    if not hass.services.has_service(DOMAIN, "delete_event"):
        hass.services.async_register(
            DOMAIN,
            "delete_event",
            handle_delete_event,
            schema=vol.Schema({
                vol.Optional("config_entry_id"): str,
                vol.Required("event_id"): str,
            }),
        )

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)
