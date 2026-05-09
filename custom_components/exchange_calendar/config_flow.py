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
    AUTH_TYPES,
    CONF_AUTH_TYPE,
    CONF_CALENDARS,
    CONF_SCAN_INTERVAL,
    CONF_SERVER,
    CONF_VERIFY_SSL,
    DEFAULT_AUTH_TYPE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


def get_exchange_account(server: str, username: str, password: str, verify_ssl: bool, auth_type: str):
    """Create and return an Exchange account connection."""
    from exchangelib import (
        Account,
        BaseProtocol,
        Credentials,
        Configuration,
        DELEGATE,
        Build,
        Version,
    )
    from exchangelib.protocol import BaseProtocol
    import urllib3

    if not verify_ssl:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        class NoVerifyHTTPAdapter(requests.adapters.HTTPAdapter):
            def send(self, *args, **kwargs):
                kwargs["verify"] = False
                return super().send(*args, **kwargs)

    credentials = Credentials(username=username, password=password)

    config = Configuration(
        server=server,
        credentials=credentials,
        auth_type=AUTH_TYPE_NTLM if auth_type == AUTH_TYPE_NTLM else AUTH_TYPE_BASIC,
    )

    if not verify_ssl:
        BaseProtocol.HTTP_ADAPTER_CLS = RootCAAdapter if verify_ssl else NoVerifyHTTPAdapter

    account = Account(
        primary_smtp_address=username if "@" in username else f"{username}@{server}",
        config=config,
        autodiscover=False,
        access_type=DELEGATE,
    )
    return account


def fetch_calendars(server: str, username: str, password: str, verify_ssl: bool, auth_type: str) -> list[dict]:
    """Fetch available calendars from Exchange."""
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

    credentials = Credentials(username=username, password=password)

    config = Configuration(
        server=server,
        credentials=credentials,
        auth_type=NTLM if auth_type == AUTH_TYPE_NTLM else BASIC,
    )

    primary_email = username if "@" in username else f"{username}@{server}"

    account = Account(
        primary_smtp_address=primary_email,
        config=config,
        autodiscover=False,
        access_type=DELEGATE,
    )

    calendars = []
    # Add default calendar
    calendars.append({
        "id": "default",
        "name": account.calendar.name or "Kalender",
    })

    # Try to get additional calendars from folder structure
    try:
        for folder in account.calendar.children:
            calendars.append({
                "id": str(folder.id),
                "name": folder.name,
            })
    except Exception:
        pass

    return calendars, account


class ExchangeCalendarConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Exchange Calendar."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._server: str = ""
        self._username: str = ""
        self._password: str = ""
        self._verify_ssl: bool = DEFAULT_VERIFY_SSL
        self._auth_type: str = DEFAULT_AUTH_TYPE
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
            self._auth_type = user_input[CONF_AUTH_TYPE]

            try:
                calendars, _ = await self.hass.async_add_executor_job(
                    fetch_calendars,
                    self._server,
                    self._username,
                    self._password,
                    self._verify_ssl,
                    self._auth_type,
                )
                self._available_calendars = calendars
                return await self.async_step_calendars()

            except Exception as err:
                _LOGGER.error("Error connecting to Exchange: %s", err)
                err_str = str(err).lower()
                if "401" in err_str or "unauthorized" in err_str or "authentication" in err_str:
                    errors["base"] = "invalid_auth"
                else:
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_SERVER): str,
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_AUTH_TYPE, default=DEFAULT_AUTH_TYPE): vol.In(AUTH_TYPES),
                vol.Optional(CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL): bool,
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
                return self.async_create_entry(
                    title=f"Exchange ({self._server})",
                    data={
                        CONF_SERVER: self._server,
                        CONF_USERNAME: self._username,
                        CONF_PASSWORD: self._password,
                        CONF_VERIFY_SSL: self._verify_ssl,
                        CONF_AUTH_TYPE: self._auth_type,
                        CONF_CALENDARS: selected,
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
        """Initialize options flow."""
        self.config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=1440)),
            }),
        )
