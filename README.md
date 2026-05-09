# Exchange Calendar Integration for Home Assistant

Connects Home Assistant to a Microsoft Exchange Server (2019 / SE / Online).

## Features
- Wizard-based setup (no YAML required)
- Multiple calendars selectable
- Create events directly from HA
- Delete events directly from HA
- Automatic sync (configurable interval)
- NTLM & Basic Auth support
- Optional SSL certificate verification bypass
- Calendars can be added or removed at any time via the settings UI

## Installation

### Step 1: Copy files
```bash
sudo bash install.sh
```

### Step 2: Restart HA
```bash
docker restart homeassistant
```

### Step 3: Add integration
Settings → Devices & Services → **+ Add Integration** → **Exchange Calendar**

## Setup Wizard

**Step 1 – Connect server:**
- `Exchange Server URL`: Hostname only, e.g. `mail.company.com` (no https://)
- `Username`: E-mail (`user@company.com`) or domain format (`COMPANY\user`)
- `Password`: Your Exchange password (stored securely in HA)
- `Verify SSL`: Disable if using a self-signed certificate

**Step 2 – Select calendars:**
- All available calendars are listed
- Multiple selection supported

## Configuration

After setup, click the **Configure** button on the integration card to change:
- **Calendars** — add or remove calendars without reinstalling
- **Sync interval** — 1 / 5 / 15 / 30 / 60 / 120 minutes (default: 15)
- **Sync past events** — how far back events are fetched (1 week to 10 years)

## Services

### `exchange_calendar.create_event`
```yaml
service: exchange_calendar.create_event
data:
  calendar_id: "default"
  subject: "Meeting"
  start: "2026-05-10 10:00:00"
  end: "2026-05-10 11:00:00"
  description: "Important meeting"
  location: "Conference Room 1"
  all_day: false
```

### `exchange_calendar.delete_event`
```yaml
service: exchange_calendar.delete_event
data:
  event_id: "AAMkAGI..."
```

## Dashboard Card

```yaml
type: calendar
entities:
  - calendar.my_calendar
initial_view: dayGridMonth
```

## Diagnostic Attributes

Each calendar entity exposes:
- `event_count` — number of events currently loaded
- `sync_status` — `ok`, `error`, or `pending`
- `last_sync` — timestamp of last successful sync
- `sync_interval_minutes` — current sync interval
- `sync_error` — last error message (if any)

## Password Security

The password is stored in Home Assistant's **Config Entry Storage**, which is encrypted on the server. It is never written to logs or YAML files in plain text.

## Known Warnings (harmless)

The following log warnings come from the `exchangelib` library and do not affect functionality:
```
WARNING exchangelib.account: No time zone found with key local. Fallback to UTC
WARNING py.warnings: Cannot convert value 'Customized Time Zone' on field '_start_timezone'
```
