"""Config flow for Exchange Calendar integration."""
from __future__ import annotations

import logging
import ssl
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
import homeassistant.helpers.config_validation as cv

from .const import (
    AUTH_TYPE_BASIC,
    AUTH_TYPE_NTLM,
    CONF_AUTH_TYPE,
    CONF_CALENDARS,
    CONF_CALENDAR_NAMES,
    CONF_SCAN_INTERVAL,
    CONF_SYNC_PAST_DAYS,
    CONF_SERVER,
    CONF_VERIFY_SSL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SYNC_PAST_DAYS,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    SCAN_INTERVAL_OPTIONS,
    SYNC_PAST_OPTIONS,
)

_LOGGER = logging.getLogger(__name__)


def _probe_auth_type(server: str, verify_ssl: bool) -> str | None:
    """Detect which auth type the EWS endpoint actually supports."""
    import requests
    import urllib3

    host = server.removeprefix("https://").removeprefix("http://").rstrip("/")
    try:
        r = requests.get(
            f"https://{host}/EWS/Exchange.asmx",
            verify=verify_ssl,
            timeout=10,
        )
        www_auth = r.headers.get("WWW-Authenticate", "").lower()
        if "ntlm" in www_auth:
            return AUTH_TYPE_NTLM
        if "basic" in www_auth:
            return AUTH_TYPE_BASIC
    except Exception:
        pass
    return None


def fetch_calendars(server: str, username: str, password: str, verify_ssl: bool) -> tuple:
    """Fetch available calendars from Exchange, auto-detecting the auth type."""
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

    if not verify_ssl:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        class NoVerifyAdapter(requests.adapters.HTTPAdapter):
            def send(self, *args, **kwargs):
                kwargs["verify"] = False
                return super().send(*args, **kwargs)

        BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyAdapter

    detected = _probe_auth_type(server, verify_ssl)
    # Try detected auth type first, then the alternative as fallback
    alternative = AUTH_TYPE_BASIC if detected == AUTH_TYPE_NTLM else AUTH_TYPE_NTLM
    auth_order = [detected or AUTH_TYPE_BASIC, alternative]

    credentials = Credentials(username=username, password=password)
    primary_email = username if "@" in username else f"{username}@{server}"
    ews_auth = {AUTH_TYPE_NTLM: NTLM, AUTH_TYPE_BASIC: BASIC}

    last_err: Exception | None = None
    for try_auth in auth_order:
        try:
            config = Configuration(
                server=server,
                credentials=credentials,
                auth_type=ews_auth[try_auth],
            )
            account = Account(
                primary_smtp_address=primary_email,
                config=config,
                autodiscover=False,
                access_type=DELEGATE,
            )
            calendars = [{"id": "default", "name": account.calendar.name or "Kalender"}]
            try:
                for folder in account.calendar.children:
                    calendars.append({"id": str(folder.id), "name": folder.name})
            except Exception:
                pass
            _LOGGER.debug("Exchange connected using %s auth", try_auth)
            return calendars, try_auth
        except Exception as e:
            _LOGGER.debug("Auth type %s failed: %s", try_auth, e)
            last_err = e

    raise last_err


class ExchangeCalendarConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Exchange Calendar."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._server: str = ""
        self._username: str = ""
        self._password: str = ""
        self._verify_ssl: bool = DEFAULT_VERIFY_SSL
        self._auth_type: str = AUTH_TYPE_BASIC
        self._available_calendars: list[dict] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step - server connection."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._server = user_input[CONF_SERVER]
            self._username = user_input[CONF_USERNAME]
            self._password = user_input[CONF_PASSWORD]
            self._verify_ssl = user_input[CONF_VERIFY_SSL]

            try:
                calendars, resolved_auth = await self.hass.async_add_executor_job(
                    fetch_calendars,
                    self._server,
                    self._username,
                    self._password,
                    self._verify_ssl,
                )
                self._available_calendars = calendars
                self._auth_type = resolved_auth  # save detected auth type
                return await self.async_step_calendars()

            except Exception as err:
                _LOGGER.error("Error connecting to Exchange: %s", err)
                err_str = str(err).lower()
                if "401" in err_str or "unauthorized" in err_str or "authentication" in err_str or "invalid credentials" in err_str or "credentials" in err_str:
                    errors["base"] = "invalid_auth"
                else:
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_SERVER, default=self._server): str,
                vol.Required(CONF_USERNAME, default=self._username): str,
                vol.Required(CONF_PASSWORD, default=self._password): str,
                vol.Optional(CONF_VERIFY_SSL, default=self._verify_ssl): bool,
            }),
            errors=errors,
        )

    async def async_step_calendars(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle calendar selection step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            selected = user_input.get(CONF_CALENDARS, [])
            if not selected:
                errors["base"] = "no_calendars"
            else:
                cal_names = {
                    cal["id"]: cal["name"]
                    for cal in self._available_calendars
                    if cal["id"] in selected
                }
                return self.async_create_entry(
                    title=f"Exchange ({self._server})",
                    data={
                        CONF_SERVER: self._server,
                        CONF_USERNAME: self._username,
                        CONF_PASSWORD: self._password,
                        CONF_VERIFY_SSL: self._verify_ssl,
                        CONF_AUTH_TYPE: self._auth_type,
                        CONF_CALENDARS: selected,
                        CONF_CALENDAR_NAMES: cal_names,
                    },
                )

        calendar_options = {
            cal["id"]: cal["name"]
            for cal in self._available_calendars
        }

        return self.async_show_form(
            step_id="calendars",
            data_schema=vol.Schema({
                vol.Required(CONF_CALENDARS): cv.multi_select(calendar_options),
            }),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        """Get options flow."""
        return ExchangeCalendarOptionsFlow(config_entry)


class ExchangeCalendarOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        # config_entry is a property in HA 2024.11+ — don't assign it ourselves
        self._available_calendars: list[dict] = []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage options."""
        if user_input is not None:
            selected = user_input.get(CONF_CALENDARS, [])
            cal_names = {
                cal["id"]: cal["name"]
                for cal in self._available_calendars
                if cal["id"] in selected
            }
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={
                    **self.config_entry.data,
                    CONF_CALENDARS: selected,
                    CONF_CALENDAR_NAMES: cal_names,
                },
            )
            return self.async_create_entry(title="", data={
                CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                CONF_SYNC_PAST_DAYS: user_input[CONF_SYNC_PAST_DAYS],
            })

        try:
            calendars, _ = await self.hass.async_add_executor_job(
                fetch_calendars,
                self.config_entry.data[CONF_SERVER],
                self.config_entry.data[CONF_USERNAME],
                self.config_entry.data[CONF_PASSWORD],
                self.config_entry.data.get(CONF_VERIFY_SSL, True),
            )
        except Exception:
            calendars = [
                {"id": cal_id, "name": name}
                for cal_id, name in self.config_entry.data.get(CONF_CALENDAR_NAMES, {}).items()
            ] or [{"id": "default", "name": "Kalender"}]

        self._available_calendars = calendars
        current_calendars = self.config_entry.data.get(CONF_CALENDARS, ["default"])
        current_interval = str(self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        current_past = str(self.config_entry.options.get(CONF_SYNC_PAST_DAYS, DEFAULT_SYNC_PAST_DAYS))

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_CALENDARS, default=current_calendars): cv.multi_select(
                    {cal["id"]: cal["name"] for cal in calendars}
                ),
                vol.Optional(CONF_SCAN_INTERVAL, default=current_interval): vol.In(SCAN_INTERVAL_OPTIONS),
                vol.Optional(CONF_SYNC_PAST_DAYS, default=current_past): vol.In(SYNC_PAST_OPTIONS),
            }),
        )
