#!/usr/bin/env python3
"""Wecker für das Clan-Board (28.12.2026). Läuft alle 10 Minuten per launchd auf Svens Macs.

GitHub lässt den eigenen Zeitplan meist ausfallen. Der Aufruf der Live-Funktion stößt den Datenabruf an,
wenn der letzte älter als 30 Minuten ist. Ist ein Krieg gerade zu Ende und das Endergebnis fehlt noch im
Board, sofort (frisch=1), denn nach dem Start des nächsten Krieges ist es weg. Braucht keinen Schlüssel.
"""
import json
import sys
import time
import urllib.request

LIVE = "https://clan-board-live.vercel.app/api/live"
BOARD = "https://raw.githubusercontent.com/Sven674/clan-board/main/data/board.json"


def holen(url):
    req = urllib.request.Request(url, headers={"User-Agent": "clan-board-wecker"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def ende_fehlt(live, board):
    """Name des Gegners, wenn ein beendeter Krieg im Board noch nicht als beendet gespeichert ist."""
    fertig = {(c["tag"], w.get("start")) for c in board["clans"] for w in c["wars"] if w.get("final")}
    for c in live["clans"]:
        w = c.get("currentWar")
        if w and w.get("final") and (c["tag"], w.get("start")) not in fertig:
            return w["opponent"]["name"]
    return None


def main():
    live = holen(LIVE)
    text = "Abruf: %s" % live.get("update")
    if live.get("update") not in ("angestoßen", "läuft"):
        gegner = ende_fehlt(live, holen(BOARD))
        if gegner:
            text += ", Krieg gegen %s beendet, sofort: %s" % (gegner, holen(LIVE + "?frisch=1").get("update"))
    print(time.strftime("%Y-%m-%d %H:%M"), text)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # kein Netz oder Dienst kurz weg: nächster Versuch in 10 Minuten
        print(time.strftime("%Y-%m-%d %H:%M"), "nicht erreichbar:", type(e).__name__, e)
        sys.exit(0)
