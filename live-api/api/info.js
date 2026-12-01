// Infoseite für die Mitglieder (Sven, 30.11.2026).
// GET  liefert data/info.json frisch aus dem Repo (ohne den 10-Minuten-Cache von GitHub Pages).
// POST prüft die Angabe und stößt den Workflow info.yml an, der data/info.json schreibt.
//      "gespeichert" (Mitglied hat eine Base übernommen) und "aufruf" (Zähler, ein Gerät einmal am Tag)
//      gehen ohne PIN, alles andere nur mit der PIN der Führung.

const crypto = require("crypto");

const REPO = "Sven674/clan-board";
const ORIGINS = ["https://sven674.github.io", "http://localhost:8791", "http://localhost:8000"];
const TAG = /^#[0289PYLQGRJCUV]{3,12}$/;
const LAYOUT = /^TH(1[0-9]|2[0-9]):[A-Z]{1,4}:[A-Za-z0-9_-]{10,80}$/;
const GID = /^g[0-9a-f]{8}$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const AUFRUFE_MAX = 150;         // gleiche Grenze wie AUFRUFE_MAX in scripts/info.py
const AUFRUF_ABSTAND = 5000;     // ms zwischen zwei Zähl-Läufen je Instanz
let letzterAufruf = 0;
const GOODIE_HOSTS =["store.supercell.com", "supercell.com", "www.supercell.com", "link.clashofclans.com"];

function pinOk(given) {
  const want = process.env.BONUS_PIN || "";
  const a = crypto.createHash("sha256").update(String(given || "")).digest();
  const b = crypto.createHash("sha256").update(want).digest();
  return want.length > 0 && crypto.timingSafeEqual(a, b);
}

const txt = (x, n) => (typeof x === "string" && x.trim() && x.length <= n ? x.trim() : null);

function goodieLink(x) {
  try {
    const u = new URL(x);
    return u.protocol === "https:" && GOODIE_HOSTS.includes(u.hostname) && x.length <= 300 ? x : null;
  } catch (e) { return null; }
}

function clean(b) {
  switch (b.type) {
    case "gespeichert":
      return LAYOUT.test(b.base || "") && TAG.test(b.tag || "") ? { type: b.type, base: b.base, tag: b.tag } : null;
    case "nachfuellen":
    case "aufruf":
      return { type: b.type };
    case "base_weg":
      return LAYOUT.test(b.base || "") ? { type: b.type, base: b.base } : null;
    case "goodie": {
      // Ablauf unbekannt (seit 01.12.2026): kein Datum, das Skript setzt 30 Tage als Sicherheitsgrenze
      const unbekannt = b.unbekannt === true;
      const c = { type: b.type, text: txt(b.text, 120), link: goodieLink(b.link), bis: !unbekannt && DAY.test(b.bis || "") ? b.bis : null };
      if (unbekannt) c.unbekannt = true;
      return c.text && c.link && (c.bis || unbekannt) ? c : null;
    }
    case "goodie_weg":
      return GID.test(b.id || "") ? { type: b.type, id: b.id } : null;
    case "regeln": {
      const t = txt(b.text, 5000);
      return t ? { type: b.type, text: t } : null;
    }
  }
  return null;
}

module.exports = async (req, res) => {
  const origin = req.headers.origin;
  if (ORIGINS.includes(origin)) res.setHeader("Access-Control-Allow-Origin", origin);
  res.setHeader("Vary", "Origin");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "no-store");
  if (req.method === "OPTIONS") return res.status(204).end();

  const gh = { Authorization: "Bearer " + process.env.GH_DISPATCH_TOKEN, "User-Agent": "clan-board-live" };

  if (req.method === "GET") {
    const r = await fetch(`https://api.github.com/repos/${REPO}/contents/data/info.json?ref=main`,
                          { headers: Object.assign({ Accept: "application/vnd.github.raw+json" }, gh) });
    if (!r.ok) return res.status(502).json({ error: "Laden fehlgeschlagen (" + r.status + ")" });
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    return res.status(200).send(await r.text());
  }
  if (req.method !== "POST") return res.status(405).json({ error: "Nur GET oder POST" });

  const b = req.body || {};
  const c = clean(b);
  if (!c) return res.status(400).json({ error: "Ungültige Angaben" });
  // Zähler (Missbrauchsschutz vor dem Workflow-Start): nur von der eigenen Seite, höchstens ein Lauf
  // alle 5 Sekunden je Instanz, und keiner mehr, wenn die Tagesgrenze erreicht ist (zusätzlich in scripts/info.py)
  if (c.type === "aufruf") {
    if (!ORIGINS.includes(origin)) return res.status(403).json({ error: "Nur von der Infoseite" });
    if (Date.now() - letzterAufruf < AUFRUF_ABSTAND) return res.status(429).json({ error: "Zu viele Aufrufe" });
    letzterAufruf = Date.now();
    const r = await fetch(`https://api.github.com/repos/${REPO}/contents/data/info.json?ref=main`,
                          { headers: Object.assign({ Accept: "application/vnd.github.raw+json" }, gh) });
    if (!r.ok) return res.status(502).json({ error: "Laden fehlgeschlagen (" + r.status + ")" });
    const heute = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });
    const n = (((await r.json()) || {}).aufrufe || {})[heute] || 0;
    if (n >= AUFRUFE_MAX) return res.status(429).json({ error: "Tagesgrenze erreicht" });
  }
  if (c.type !== "gespeichert" && c.type !== "aufruf") {
    if (!process.env.BONUS_PIN) return res.status(503).json({ error: "PIN ist noch nicht eingerichtet" });
    if (!pinOk(b.pin)) {
      await new Promise((r) => setTimeout(r, 1500));
      return res.status(403).json({ error: "PIN falsch" });
    }
  }

  const d = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/info.yml/dispatches`, {
    method: "POST",
    headers: Object.assign({ Accept: "application/vnd.github+json" }, gh),
    body: JSON.stringify({ ref: "main", inputs: { payload: JSON.stringify(c) } }),
  });
  if (d.status !== 204) return res.status(502).json({ error: "Speichern fehlgeschlagen (" + d.status + ")" });
  return res.status(202).json({ ok: true });
};
