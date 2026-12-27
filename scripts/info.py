"""Infoseite für die Mitglieder (Sven, 30.11.2026): schreibt data/info.json.

Aufruf aus dem Workflow info.yml mit der Umgebungsvariable PAYLOAD (JSON), Arten:
  gespeichert  {base, tag}            Mitglied hat die Base im Spiel gespeichert (ohne PIN)
  nachfuellen  {}                     freie Plätze mit neuen Basen von YouTube auffüllen
  base_weg     {base}                 Base von Hand entfernen (z. B. Link kaputt)
  goodie       {text, link, bis}      Goodie aus dem Supercell Store eintragen (oder unbekannt: true statt bis, dann 30 Tage)
  goodie_weg   {id}                   Goodie entfernen
  regeln       {text}                 Clanregeln ersetzen
  aufruf       {}                     Zähler +1 für heute (Seite meldet je Gerät höchstens einmal am Tag)

Aufbau data/info.json:
  regeln: Text, basen: [{id, th, video, kanal, nr, titel, neu, gespeichert: {Tag: Zeit}}],
  vergeben: [Layout-IDs, die schon draußen waren], goodies: [{id, text, link, bis, neu}], nachgefuellt: Zeit,
  aufrufe: {JJJJ-MM-TT: Anzahl} (deutsche Zeit, die letzten 90 Tage),
  aufrufeGesamt: alle Besuche seit 30.11.2026, downloadsGesamt: alle Haken „Hab ich gespeichert“ (beide
  laufen weiter, wenn alte Tage und vergebene Basen gelöscht werden)
"""
import datetime
import html as htmlmod
import json
import os
import re
import secrets
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..")
PATH = os.path.join(ROOT, "data", "info.json")
BOARD = os.path.join(ROOT, "data", "board.json")

ZIEL = {19: 17, 18: 3}           # 20 Basen: 17 Rathaus 19, 3 Rathaus 18 (Sven, 30.11.)
VOLL = 3                         # nach 3 Bestätigungen ist die Base raus
AUFRUFE_MAX = 150                # Zähler der Infoseite: höchstens so viele je Tag (beide Clans zusammen ca. 100 Mitglieder)
KEEP_VERGEBEN = 1000
QUELLEN = {
    19: [("kanal", "https://www.youtube.com/@clashlover1/videos"),
         ("suche", "th19 war base link")],
    18: [("suche", "th18 war base link")],
}
MAX_VIDEOS = 8                   # je Quelle höchstens so viele Videos öffnen

TAG = re.compile(r"^#[0289PYLQGRJCUV]{3,12}$")
LAYOUT = re.compile(r"^TH(1[0-9]|2[0-9]):[A-Z]{1,4}:[A-Za-z0-9_-]{10,80}$")
GID = re.compile(r"^g[0-9a-f]{8}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
GOODIE_HOSTS = ("store.supercell.com", "supercell.com", "www.supercell.com", "link.clashofclans.com")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "en", "Cookie": "CONSENT=YES+1; SOCS=CAI"}

now = lambda: datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- YouTube ----------

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")


def video_ids(art, wert):
    if art == "kanal":
        html = get(wert)
    else:
        # sp=CAI%3D: nach Upload-Datum sortiert, neueste zuerst
        html = get("https://www.youtube.com/results?sp=CAI%253D&search_query=" + urllib.parse.quote_plus(wert))
    out = []
    for v in re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html):
        if v not in out:
            out.append(v)
    return out[:MAX_VIDEOS]


def video_basen(vid):
    """Liest die Base-Links aus der Videobeschreibung."""
    html = get("https://www.youtube.com/watch?v=" + vid)
    m = re.search(r'"shortDescription":("(?:[^"\\]|\\.)*")', html)
    if not m:
        return []
    desc = json.loads(m.group(1))
    t = re.search(r"<title>([^<]*)</title>", html)
    titel = htmlmod.unescape(t.group(1) if t else "").replace(" - YouTube", "")
    kanal = re.search(r'"ownerChannelName":("(?:[^"\\]|\\.)*")', html)
    kanal = json.loads(kanal.group(1)) if kanal else ""
    out, letzte_nr = [], ""
    for line in desc.splitlines():
        n = re.search(r"\b(?:No|Base|Nr)[\s.\-#]*0*(\d{1,2})\b", line, re.I)
        if n and "OpenLayout" not in line:
            letzte_nr = "Nr. " + n.group(1)
        for raw in re.findall(r"OpenLayout&(?:amp;)?id=([A-Za-z0-9%_:\-]+)", line):
            lid = urllib.parse.unquote(raw)
            if LAYOUT.match(lid):
                out.append({"id": lid, "th": int(lid[2:4]), "video": vid, "kanal": kanal[:60],
                            "nr": letzte_nr, "titel": titel[:140]})
            letzte_nr = ""
    return out


def nachfuellen(data):
    belegt = {b["id"] for b in data["basen"]} | set(data["vergeben"])
    fehler = []
    for th, ziel in ZIEL.items():
        frei = ziel - sum(1 for b in data["basen"] if b["th"] == th)
        for art, wert in QUELLEN[th]:
            if frei <= 0:
                break
            try:
                vids = video_ids(art, wert)
            except Exception as e:  # Quelle nicht erreichbar: nächste probieren
                fehler.append(f"{wert}: {e}")
                continue
            for vid in vids:
                if frei <= 0:
                    break
                try:
                    kandidaten = video_basen(vid)
                except Exception as e:
                    fehler.append(f"{vid}: {e}")
                    continue
                for b in kandidaten:
                    if frei <= 0:
                        break
                    if b["th"] != th or ":WB:" not in b["id"] or b["id"] in belegt:  # nur Kriegsbasen
                        continue
                    b.update(neu=now(), gespeichert={})
                    data["basen"].append(b)
                    belegt.add(b["id"])
                    frei -= 1
                time.sleep(1)
    data["nachgefuellt"] = now()
    for f in fehler:
        print("Hinweis:", f)
    print("Basen jetzt:", {th: sum(1 for b in data["basen"] if b["th"] == th) for th in ZIEL})


# ---------- Speichern ----------

def mitglieder():
    with open(BOARD, encoding="utf-8") as f:
        board = json.load(f)
    return {m["tag"] for c in board.get("clans", []) for m in c.get("memberList", [])}


def raus(data, base_id):
    data["basen"] = [b for b in data["basen"] if b["id"] != base_id]
    if base_id not in data["vergeben"]:
        data["vergeben"].append(base_id)
    data["vergeben"] = data["vergeben"][-KEEP_VERGEBEN:]


def text(x, n):
    if not isinstance(x, str) or not x.strip() or len(x) > n:
        raise SystemExit("Ungültiger Text")
    return x.strip()


def main():
    p = json.loads(os.environ.get("PAYLOAD") or "{}")
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    data.setdefault("regeln", "")
    data.setdefault("basen", [])
    data.setdefault("vergeben", [])
    data.setdefault("goodies", [])
    # Gesamtzähler (Sven, 27.12.2026): beim ersten Mal aus dem Bestand, bis dahin wurde noch nichts gelöscht
    data.setdefault("aufrufeGesamt", sum(data.get("aufrufe", {}).values()))
    data.setdefault("downloadsGesamt", sum(len(b["gespeichert"]) for b in data["basen"]))
    art = p.get("type")

    if art == "gespeichert":
        bid, tag = p.get("base") or "", p.get("tag") or ""
        if not LAYOUT.match(bid) or not TAG.match(tag):
            raise SystemExit("Ungültige Angabe")
        if tag not in mitglieder():
            raise SystemExit("Spieler nicht im Clan")
        base = next((b for b in data["basen"] if b["id"] == bid), None)
        if base is None:
            print("Base ist schon raus, nichts zu tun")
        else:
            if tag not in base["gespeichert"]:
                base["gespeichert"][tag] = now()
                data["downloadsGesamt"] += 1
            if len(base["gespeichert"]) >= VOLL:
                raus(data, bid)
    elif art == "nachfuellen":
        nachfuellen(data)
    elif art == "base_weg":
        bid = p.get("base") or ""
        if not LAYOUT.match(bid):
            raise SystemExit("Ungültige Base")
        raus(data, bid)
    elif art == "goodie":
        link = p.get("link") or ""
        u = urllib.parse.urlparse(link)
        if u.scheme != "https" or u.hostname not in GOODIE_HOSTS or len(link) > 300:
            raise SystemExit("Link muss zum Supercell Store führen")
        unbekannt = p.get("unbekannt") is True
        if unbekannt:
            # Ablauf unbekannt (seit 01.12.2026): bleibt stehen, bis die Führung es entfernt,
            # höchstens 30 Tage, damit keine toten Codes ewig herumstehen
            bis = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
        else:
            bis = p.get("bis") or ""
            if not DAY.match(bis):
                raise SystemExit("Ungültiges Datum")
        g = {"id": "g" + secrets.token_hex(4), "text": text(p.get("text"), 120),
             "link": link, "bis": bis, "neu": now()}
        if unbekannt:
            g["unbekannt"] = True
        data["goodies"].append(g)
    elif art == "goodie_weg":
        gid = p.get("id") or ""
        if not GID.match(gid):
            raise SystemExit("Ungültiges Goodie")
        data["goodies"] = [g for g in data["goodies"] if g["id"] != gid]
    elif art == "regeln":
        data["regeln"] = text(p.get("text"), 5000)
    elif art == "aufruf":
        try:
            from zoneinfo import ZoneInfo
            tag = datetime.datetime.now(ZoneInfo("Europe/Berlin")).date()
        except Exception:
            tag = datetime.datetime.now(datetime.timezone.utc).date()
        auf = data.setdefault("aufrufe", {})
        if auf.get(tag.isoformat(), 0) >= AUFRUFE_MAX:
            # Grenze erreicht (Missbrauchsschutz): nichts ändern, dann gibt es auch keinen Commit
            print("Tagesgrenze der Aufrufe erreicht, nicht gezählt")
            return
        auf[tag.isoformat()] = auf.get(tag.isoformat(), 0) + 1
        data["aufrufeGesamt"] += 1
        grenze = (tag - datetime.timedelta(days=90)).isoformat()
        data["aufrufe"] = {k: v for k, v in sorted(auf.items()) if k > grenze}
    else:
        raise SystemExit("Unbekannte Art")

    # abgelaufene Goodies räumen sich selbst weg (einen Tag Puffer)
    heute = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    data["goodies"] = [g for g in data["goodies"] if g["bis"] >= heute]

    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
