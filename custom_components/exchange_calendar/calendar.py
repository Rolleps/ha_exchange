"""Calendar platform for Exchange Calendar integration."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone, date
from typing import Any

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEvent,
    CalendarEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_CALENDARS, DOMAIN
from .coordinator import ExchangeCalendarCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Exchange Calendar entities."""
    coordinator: ExchangeCalendarCoordinator = hass.data[DOMAIN][entry.entry_id]

    selected_calendars = entry.data.get(CONF_CALENDARS, ["default"])

    entities = []
    for cal_id in selected_calendars:
        # Find calendar name
        cal_name = cal_id
        if cal_id == "default":
            cal_name = "Kalender"

        entities.append(
            ExchangeCalendarEntity(
                coordinator=coordinator,
                entry=entry,
                calendar_id=cal_id,
                calendar_name=cal_name,
            )
        )

    async_add_entities(entities, True)


class ExchangeCalendarEntity(CoordinatorEntity, CalendarEntity):
    """Representation of an Exchange Calendar."""

    _attr_has_entity_name = True
    _attr_supported_features = (
        CalendarEntityFeature.CREATE_EVENT | CalendarEntityFeature.DELETE_EVENT
    )

    def __init__(
        self,
        coordinator: ExchangeCalendarCoordinator,
        entry: ConfigEntry,
        calendar_id: str,
        calendar_name: str,
    ) -> None:
        """Initialize the calendar entity."""
        super().__init__(coordinator)
        self._entry = entry
        self._calendar_id = calendar_id
        self._calendar_name = calendar_name
        self._attr_unique_id = f"{entry.entry_id}_{calendar_id}"
        self._attr_name = calendar_name

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=f"Exchange ({self._entry.data.get('server', 'Exchange')})",
            manufacturer="Microsoft",
            model="Exchange Server",
        )

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        if not self.coordinator.data:
            return None

        events = self.coordinator.data.get(self._calendar_id, [])
        now = datetime.now(timezone.utc)

        upcoming = [
            e for e in events
            if e.get("end") and e["end"] >= now
        ]

        if not upcoming:
            return None

        upcoming.sort(key=lambda e: e["start"] or now)
        next_event = upcoming[0]
        return self._to_calendar_event(next_event)

    def _to_calendar_event(self, event: dict) -> CalendarEvent:
        """Convert raw event dict to CalendarEvent."""
        start = event.get("start")
        end = event.get("end")
        all_day = event.get("all_day", False)

        if all_day:
            start_val = start.date() if start else date.today()
            end_val = end.date() if end else start_val + timedelta(days=1)
        else:
            start_val = start or datetime.now(timezone.utc)
            end_val = end or start_val + timedelta(hours=1)

        return CalendarEvent(
            summary=event.get("summary", "(Kein Titel)"),
            start=start_val,
            end=end_val,
            description=event.get("description", ""),
            location=event.get("location", ""),
            uid=event.get("uid", ""),
        )

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return calendar events within a datetime range."""
        if not self.coordinator.data:
            return []

        events = self.coordinator.data.get(self._calendar_id, [])
        result = []

        for event in events:
            ev_start = event.get("start")
            ev_end = event.get("end")

            if ev_start is None or ev_end is None:
                continue

            # Make sure both are timezone-aware
            if ev_start.tzinfo is None:
                ev_start = ev_start.replace(tzinfo=timezone.utc)
            if ev_end.tzinfo is None:
                ev_end = ev_end.replace(tzinfo=timezone.utc)

            if ev_end >= start_date and ev_start <= end_date:
                result.append(self._to_calendar_event(event))

        return result

    async def async_create_event(self, **kwargs: Any) -> None:
        """Create a new calendar event."""
        subject = kwargs.get("summary", "Neuer Termin")
        start = kwargs.get("dtstart")
        end = kwargs.get("dtend")
        description = kwargs.get("description", "")
        location = kwargs.get("location", "")

        if isinstance(start, date) and not isinstance(start, datetime):
            start = datetime.combine(start, datetime.min.time()).replace(tzinfo=timezone.utc)
            end = datetime.combine(end, datetime.min.time()).replace(tzinfo=timezone.utc)
            all_day = True
        else:
            all_day = False

        if start is None or end is None:
            _LOGGER.error("Cannot create event: start or end time missing")
            return

        await self.hass.async_add_executor_job(
            self.coordinator.create_event,
            self._calendar_id,
            subject,
            start,
            end,
            description,
            location,
            all_day,
        )
        await self.coordinator.async_refresh()

    async def async_delete_event(
        self,
        uid: str,
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        """Delete a calendar event."""
        await self.hass.async_add_executor_job(
            self.coordinator.delete_event,
            uid,
        )
        await self.coordinator.async_refresh()
