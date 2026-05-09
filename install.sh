#!/bin/bash
# Exchange Calendar Integration - Installationsskript
# Für Home Assistant in Docker auf Ubuntu Server

HA_CONFIG="/opt/home-assistant/config"
INTEGRATION_SRC="$(dirname "$0")/custom_components/exchange_calendar"
INTEGRATION_DEST="$HA_CONFIG/custom_components/exchange_calendar"

echo "==================================="
echo "Exchange Calendar Integration Setup"
echo "==================================="

# Check if running as root
if [ "$EUID" -ne 0 ]; then
  echo "Bitte als root ausführen: sudo bash install.sh"
  exit 1
fi

# Check if source exists
if [ ! -d "$INTEGRATION_SRC" ]; then
  echo "Fehler: Integration nicht gefunden in $INTEGRATION_SRC"
  exit 1
fi

# Create custom_components directory if needed
if [ ! -d "$HA_CONFIG/custom_components" ]; then
  echo "Erstelle custom_components Ordner..."
  mkdir -p "$HA_CONFIG/custom_components"
fi

# Copy integration
echo "Kopiere Integration nach $INTEGRATION_DEST..."
cp -r "$INTEGRATION_SRC" "$INTEGRATION_DEST"

echo ""
echo "✅ Integration erfolgreich installiert!"
echo ""
echo "Nächste Schritte:"
echo "1. Home Assistant neu starten:"
echo "   docker restart homeassistant"
echo ""
echo "2. In HA: Einstellungen → Geräte & Dienste → + Integration hinzufügen"
echo "   → 'Exchange Calendar' suchen"
echo ""
echo "3. Wizard folgen:"
echo "   - Exchange Server URL eingeben"
echo "   - Benutzername + Passwort eingeben"  
echo "   - Authentifizierungstyp wählen (NTLM oder Basic)"
echo "   - SSL-Zertifikat Überprüfung ein/ausschalten"
echo "   - Kalender auswählen"
echo ""
