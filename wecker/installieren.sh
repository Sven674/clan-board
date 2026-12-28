#!/bin/bash
# Installiert den Clan-Board-Wecker auf diesem Mac (alle 10 Minuten, auch auf mehreren Macs unschädlich).
# Aufruf: bash installieren.sh   Entfernen: bash installieren.sh entfernen
set -e
LABEL="de.dietze.clan-board-wecker"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
ZIEL="$HOME/.local/bin/clan-board-wecker.py"   # nicht vom Schreibtisch starten, den sperrt macOS für Hintergrundjobs
LOG="$HOME/Library/Logs/clan-board-wecker.log"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "$1" = "entfernen" ]; then
  rm -f "$PLIST" "$ZIEL"
  echo "Clan-Board-Wecker entfernt."
  exit 0
fi

mkdir -p "$HOME/.local/bin" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cp "$(cd "$(dirname "$0")" && pwd)/wecker.py" "$ZIEL"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/usr/bin/python3</string><string>$ZIEL</string></array>
  <key>EnvironmentVariables</key>
  <dict><key>PYTHONIOENCODING</key><string>utf-8</string></dict>
  <key>StartInterval</key><integer>600</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST
# Direkt nach dem Abmelden des alten Jobs kann das Anmelden kurz scheitern
for i in 1 2 3 4 5; do
  launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null && { echo "Clan-Board-Wecker installiert (alle 10 Minuten). Log: $LOG"; exit 0; }
  sleep 1
done
echo "FEHLER: Job ließ sich nicht anmelden"
exit 1
