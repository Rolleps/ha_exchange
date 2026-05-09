"""Constants for Exchange Calendar integration."""

DOMAIN = "exchange_calendar"

CONF_SERVER = "server"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_VERIFY_SSL = "verify_ssl"
CONF_AUTH_TYPE = "auth_type"
CONF_CALENDARS = "calendars"
CONF_SCAN_INTERVAL = "scan_interval"

AUTH_TYPE_BASIC = "basic"
AUTH_TYPE_NTLM = "ntlm"
AUTH_TYPES = [AUTH_TYPE_BASIC, AUTH_TYPE_NTLM]

DEFAULT_VERIFY_SSL = True
DEFAULT_SCAN_INTERVAL = 15
DEFAULT_AUTH_TYPE = AUTH_TYPE_NTLM

PLATFORMS = ["calendar"]
