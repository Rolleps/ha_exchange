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

    def _fetch_events(self, calendar_id: str) -> list[dict]:
        """Fetch events for a specific calendar."""
        from exchangelib import EWSDateTime, EWSTimeZone
        from exchangelib.items import CalendarItem

        account = self._get_account()

        # Fetch events for next 60 days and past 30 days
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=30)
        end = now + timedelta(days=60)

        ews_tz = EWSTimeZone.localzone()

        if calendar_id == "default":
            calendar_folder = account.calendar
        else:
            calendar_folder = None
            try:
                for folder in account.calendar.children:
                    if str(folder.id) == calendar_id:
                        calendar_folder = folder
                        break
            except Exception:
                pass

            if calendar_folder is None:
                calendar_folder = account.calendar

        events = []
        try:
            items = calendar_folder.view(
                start=EWSDateTime.from_datetime(start),
                end=EWSDateTime.from_datetime(end),
            )
            for item in items:
                try:
                    event = {
                        "uid": item.id,
                        "summary": item.subject or "(Kein Titel)",
                        "start": item.start.astimezone(timezone.utc) if item.start else None,
                        "end": item.end.astimezone(timezone.utc) if item.end else None,
                        "description": item.text_body or item.body or "",
                        "location": item.location or "",
                        "all_day": item.is_all_day or False,
                    }
                    events.append(event)
                except Exception as e:
                    _LOGGER.debug("Skipping event due to error: %s", e)
        except Exception as e:
            _LOGGER.error("Error fetching events for calendar %s: %s", calendar_id, e)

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
            self._account = None  # Reset account to force reconnect
            raise UpdateFailed(f"Error fetching Exchange data: {err}") from err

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
                calendar_folder = None
                try:
                    for folder in account.calendar.children:
                        if str(folder.id) == calendar_id:
                            calendar_folder = folder
                            break
                except Exception:
                    pass
                if calendar_folder is None:
                    calendar_folder = account.calendar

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

    def delete_event(self, event_id: str) -> bool:
        """Delete a calendar event by ID."""
        from exchangelib import EWSDateTime
        from exchangelib.items import CalendarItem

        try:
            account = self._get_account()
            items = list(account.fetch(ids=[event_id]))
            if items:
                items[0].delete()
                return True
            return False
        except Exception as e:
            _LOGGER.error("Error deleting event: %s", e)
            return False
