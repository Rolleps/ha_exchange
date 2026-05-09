"""Constants for Exchange Calendar integration."""

DOMAIN = "exchange_calendar"

CONF_SERVER = "server"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_VERIFY_SSL = "verify_ssl"
CONF_AUTH_TYPE = "auth_type"
CONF_CALENDARS = "calendars"
CONF_CALENDAR_NAMES = "calendar_names"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_SYNC_PAST_DAYS = "sync_past_days"

AUTH_TYPE_BASIC = "basic"
AUTH_TYPE_NTLM = "ntlm"

DEFAULT_VERIFY_SSL = True
DEFAULT_SCAN_INTERVAL = 15
DEFAULT_SYNC_PAST_DAYS = 30

SCAN_INTERVAL_OPTIONS = {
    "1": "1 Minute",
    "5": "5 Minuten",
    "15": "15 Minuten",
    "30": "30 Minuten",
    "60": "1 Stunde",
    "120": "2 Stunden",
}

SYNC_PAST_OPTIONS = {
    "7": "1 Woche",
    "30": "1 Monat",
    "90": "3 Monate",
    "180": "6 Monate",
    "365": "1 Jahr",
    "3650": "Alles (10 Jahre)",
}

PLATFORMS = ["calendar"]
