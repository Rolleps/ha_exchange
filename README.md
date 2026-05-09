# Exchange Calendar Integration für Home Assistant

Verbindet Home Assistant mit einem lokalen Microsoft Exchange Server (2019 / SE).

## Features
- 🔐 Wizard-basierte Einrichtung (kein YAML nötig)
- 📅 Mehrere Kalender auswählbar
- ➕ Termine erstellen direkt aus HA
- 🗑️ Termine löschen direkt aus HA
- 🔄 Automatische Synchronisation (konfigurierbar)
- 🔒 NTLM & Basic Auth Unterstützung
- ⚠️ SSL-Zertifikat Überprüfung optional deaktivierbar

## Installation

### Schritt 1: Dateien kopieren
```bash
sudo bash install.sh
```

### Schritt 2: HA neu starten
```bash
docker restart homeassistant
```

### Schritt 3: Integration hinzufügen
Einstellungen → Geräte & Dienste → **+ Integration hinzufügen** → **Exchange Calendar**

## Wizard

**Schritt 1 - Server verbinden:**
- `Exchange Server URL`: Nur der Hostname, z.B. `mail.firma.at` (kein https://)
- `Benutzername`: E-Mail (`user@firma.at`) oder Domain-Format (`FIRMA\user`)
- `Passwort`: Dein Exchange Passwort (wird sicher in HA gespeichert)
- `Authentifizierungstyp`: NTLM (Standard) oder Basic
- `SSL überprüfen`: Deaktivieren wenn self-signed Zertifikat

**Schritt 2 - Kalender auswählen:**
- Alle verfügbaren Kalender werden angezeigt
- Mehrfachauswahl möglich

## Services

### `exchange_calendar.create_event`
```yaml
service: exchange_calendar.create_event
data:
  calendar_id: "default"
  subject: "Meeting"
  start: "2026-05-10 10:00:00"
  end: "2026-05-10 11:00:00"
  description: "Wichtiges Meeting"
  location: "Konferenzraum 1"
  all_day: false
```

### `exchange_calendar.delete_event`
```yaml
service: exchange_calendar.delete_event
data:
  event_id: "AAMkAGI..."
```

## Dashboard Karte

```yaml
type: calendar
entities:
  - calendar.kalender
initial_view: dayGridMonth
```

## Synchronisationsintervall ändern

Einstellungen → Geräte & Dienste → Exchange Calendar → **Konfigurieren** → Intervall in Minuten

## Passwort-Sicherheit

Das Passwort wird im Home Assistant **Config Entry Storage** gespeichert, 
welcher verschlüsselt auf dem Server abgelegt wird. Es wird niemals im Klartext 
in Logs oder YAML-Dateien gespeichert.
