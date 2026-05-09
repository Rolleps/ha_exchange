"""DataUpdateCoordinator for Exchange Calendar."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    AUTH_TYPE_NTLM,
    CONF_AUTH_TYPE,
    CONF_PASSWORD,
    CONF_SERVER,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class ExchangeCalendarCoordinator(DataUpdateCoordinator):
    """Coordinator to fetch Exchange calendar data."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry,
        scan_interval: int,
        sync_past_days: int = 30,
    ) -> None:
        """Initialize coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=scan_interval),
        )
        self.config_entry = config_entry
        self._account = None
        self.last_sync: datetime | None = None
        self.last_sync_error: str | None = None
        self.scan_interval_minutes: int = scan_interval
        self.sync_past_days: int = sync_past_days

    def _get_account(self):
        """Get or create Exchange account."""
        if self._account is not None:
            return self._account

        from exchangelib import (
            Account,
            Credentials,
            Configuration,
            DELEGATE,
            NTLM,
            BASIC,
        )
        from exchangelib.protocol import BaseProtocol
        import urllib3
        import requests

        data = self.config_entry.data
        server = data[CONF_SERVER]
        username = data[CONF_USERNAME]
        password = data[CONF_PASSWORD]
        verify_ssl = data.get(CONF_VERIFY_SSL, True)
        auth_type = data.get(CONF_AUTH_TYPE, AUTH_TYPE_NTLM)

        if not verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

            class NoVerifyAdapter(requests.adapters.HTTPAdapter):
                def send(self, *args, **kwargs):
                    kwargs["verify"] = False
                    return super().send(*args, **kwargs)

            BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyAdapter

        credentials = Credentials(username=username, password=password)
        config = Configuration(
            server=server,
            credentials=credentials,
            auth_type=NTLM if auth_type == AUTH_TYPE_NTLM else BASIC,
        )

        primary_email = username if "@" in username else f"{username}@{server}"

        self._account = Account(
            primary_smtp_address=primary_email,
            config=config,
            autodiscover=False,
            access_type=DELEGATE,
        )
        return self._account

    def _find_calendar_folder(self, account, calendar_id: str):
        """Find a calendar folder by ID, trying multiple search strategies."""
        # Strategy 1: direct children of the default calendar (fast path)
        try:
            children = list(account.calendar.children)
            _LOGGER.debug("calendar.children returned %d folders", len(children))
            for folder in children:
                _LOGGER.debug("  child: id=%.20s... name=%s", str(folder.id), folder.name)
                if str(folder.id) == calendar_id:
                    _LOGGER.debug("Matched calendar folder '%s' via children", folder.name)
                    return folder
        except Exception as e:
            _LOGGER.warning("Could not iterate calendar.children: %s", e)

        # Strategy 2: walk the entire folder tree (slower but covers all locations)
        try:
            from exchangelib.folders import Calendar as CalendarFolder
            for folder in account.root.walk():
                if isinstance(folder, CalendarFolder) and str(folder.id) == calendar_id:
                    _LOGGER.debug("Matched calendar folder '%s' via root.walk()", folder.name)
                    return folder
        except Exception as e:
            _LOGGER.warning("Could not walk root folders: %s", e)

        _LOGGER.warning(
            "Calendar folder %.20s...%.5s not found — falling back to default calendar",
            calendar_id, calendar_id[-5:] if len(calendar_id) > 5 else "",
        )
        return account.calendar

    def _fetch_events(self, calendar_id: str) -> list[dict]:
        """Fetch events for a specific calendar."""
        from exchangelib import EWSDateTime, UTC

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=self.sync_past_days)
        end = start + timedelta(days=729)  # Exchange limit is 730 days total (start→end)

        def _to_utc(dt):
            if dt is None:
                return None
            try:
                # All-day events use EWSDate (no hour attribute)
                if not hasattr(dt, 'hour'):
                    return datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)
                # Use exchangelib's UTC object so astimezone() doesn't reject it
                ews_utc = dt.astimezone(UTC)
                return datetime(ews_utc.year, ews_utc.month, ews_utc.day,
                                ews_utc.hour, ews_utc.minute, ews_utc.second,
                                getattr(ews_utc, 'microsecond', 0), tzinfo=timezone.utc)
            except Exception:
                # Last resort: treat the raw fields as UTC
                if not hasattr(dt, 'hour'):
                    return datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)
                return datetime(dt.year, dt.month, dt.day,
                                dt.hour, dt.minute, dt.second,
                                getattr(dt, 'microsecond', 0), tzinfo=timezone.utc)

        events = []
        try:
            account = self._get_account()
            if calendar_id == "default":
                calendar_folder = account.calendar
            else:
                calendar_folder = self._find_calendar_folder(account, calendar_id)

            items = calendar_folder.view(
                start=EWSDateTime.from_datetime(start),
                end=EWSDateTime.from_datetime(end),
            )
            for item in items:
                try:
                    event = {
                        "uid": item.id,
                        "changekey": item.changekey or "",
                        "summary": item.subject or "(Kein Titel)",
                        "start": _to_utc(item.start),
                        "end": _to_utc(item.end),
                        "description": item.text_body or item.body or "",
                        "location": item.location or "",
                        "all_day": item.is_all_day or False,
                    }
                    events.append(event)
                except Exception as e:
                    _LOGGER.warning("Skipping event '%s' due to error: %s", getattr(item, 'subject', '?'), e)
        except Exception as e:
            _LOGGER.error("Error fetching events for calendar %s: %s", calendar_id[:30], e)
            self._account = None  # reset so next sync reconnects fresh

        _LOGGER.debug("Fetched %d events for calendar %.20s", len(events), calendar_id)
        return events

    async def _async_update_data(self) -> dict[str, list[dict]]:
        """Fetch data from Exchange."""
        from .const import CONF_CALENDARS

        selected_calendars = self.config_entry.data.get(CONF_CALENDARS, ["default"])
        data = {}

        try:
            for cal_id in selected_calendars:
                events = await self.hass.async_add_executor_job(
                    self._fetch_events, cal_id
                )
                data[cal_id] = events
        except Exception as err:
            _LOGGER.error("Error fetching Exchange data: %s", err)
            self._account = None
            self.last_sync_error = str(err)
            raise UpdateFailed(f"Error fetching Exchange data: {err}") from err

        self.last_sync = datetime.now(timezone.utc)
        self.last_sync_error = None
        total = sum(len(v) for v in data.values())
        _LOGGER.debug("Exchange sync OK — %d events across %d calendars", total, len(data))
        return data

    def create_event(self, calendar_id: str, subject: str, start: datetime, end: datetime, description: str = "", location: str = "", all_day: bool = False) -> bool:
        """Create a new calendar event."""
        from exchangelib import EWSDateTime
        from exchangelib.items import CalendarItem

        try:
            account = self._get_account()

            if calendar_id == "default":
                calendar_folder = account.calendar
            else:
                calendar_folder = self._find_calendar_folder(account, calendar_id)

            item = CalendarItem(
                account=account,
                folder=calendar_folder,
                subject=subject,
                start=EWSDateTime.from_datetime(start),
                end=EWSDateTime.from_datetime(end),
                body=description,
                location=location,
                is_all_day=all_day,
            )
            item.save()
            return True
        except Exception as e:
            _LOGGER.error("Error creating event: %s", e)
            return False

    def remove_event_from_cache(self, event_id: str) -> None:
        """Remove an event from local cache immediately without Exchange sync."""
        if not self.data:
            return
        for cal_id in self.data:
            self.data[cal_id] = [e for e in self.data[cal_id] if e.get("uid") != event_id]

    def delete_event(self, event_id: str) -> bool:
        """Delete a calendar event by ID."""
        try:
            account = self._get_account()
            # Find changekey from cached data (required by Exchange fetch)
            changekey = ""
            if self.data:
                for events in self.data.values():
                    for e in events:
                        if e.get("uid") == event_id:
                            changekey = e.get("changekey", "")
                            break
            items = list(account.fetch(ids=[(event_id, changekey)]))
            for item in items:
                if hasattr(item, "delete"):
                    item.delete()
                    return True
            return False
        except Exception as e:
            _LOGGER.error("Error deleting event: %s", e)
            return False
