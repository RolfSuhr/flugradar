"""Travelpayouts/Aviasales Data API – offizielle, kostenlose Schnittstelle (Schlüssel nach Anmeldung).
Liefert die günstigsten Flüge, die Aviasales-Nutzer in den letzten 48 h gefunden haben: lückenhafter als Google,
aber legal und stabil. Ersatz für Google, das seit 16.12.2026 keine Preise mehr an Programme ausliefert.
- je Strecke + Monat eine Abfrage (nur Direktflüge), Auffrischung nach Dringlichkeit
- ohne Schlüssel (Umgebungsvariable TRAVELPAYOUTS_TOKEN) wird nichts abgefragt"""
import json, os, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from . import config as C

API = "https://api.travelpayouts.com"
BUDGET = 450                     # Abfragen je Lauf (Travelpayouts erlaubt ein Vielfaches je Minute)
PAUSE = 0.8                      # Sekunden zwischen Abfragen (≈ 75 je Minute)
MONTHS = {"direct": 11, "lm": 1, "ret": 6, "out": 4, "hop": 6}   # Monate voraus
WET = {"PT", "GB", "IE", "IS", "FO"}
CANARY = {"LPA", "TFS", "TFN", "ACE", "FUE", "SPC", "VDE", "GMZ"}
EET = {"FI", "EE", "LV", "LT", "RO", "BG", "GR", "CY", "UA", "MD"}


def _tz(ap, info):
    """Grobe Zeitzone (Stunden zu WET); Sommerzeit wechselt in Europa überall gleichzeitig."""
    cc = (info.get(ap) or {}).get("cc")
    return 0 if ap in CANARY or cc in WET else 2 if cc in EET else 1


def _hm(m):
    m %= 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _get(path, token, **q):
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode({**q, 'token': token})}",
                                 headers={"Accept": "application/json", "User-Agent": "flugradar/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.loads(r.read().decode("utf-8"))
    if not j.get("success", True):
        raise RuntimeError(str(j.get("error") or j)[:200])
    return j.get("data") or []


def _v3(o, d, ym, token):
    """Konkrete Tickets der letzten 48 h: Preis, Airline, Uhrzeit."""
    return _get("/aviasales/v3/prices_for_dates", token, origin=o, destination=d, departure_at=ym, one_way="true",
                direct="true", sorting="price", unique="false", limit=1000, page=1, currency="eur")


def _matrix(o, d, ym, token):
    """Tagesbestpreise der letzten Tage (nur Preis + Fundzeit) → {tag: (preis, fundzeit)} nur Direktflüge, einfach."""
    out = {}
    for x in _get("/v2/prices/month-matrix", token, origin=o, destination=d, month=f"{ym}-01", one_way="true",
                  currency="eur", show_to_affiliates="false"):
        if not x.get("number_of_changes") and not x.get("return_date") and x.get("value") and x.get("depart_date"):
            day, fa = x["depart_date"], (x.get("found_at") or "")[:16]
            if day not in out or x["value"] < out[day][0]:
                out[day] = (float(x["value"]), fa + "Z" if len(fa) == 16 else "")
    return out


def _rows(data, o, d, info):
    """API-Tickets → {tag: [[preis, airline, flugnr, ab, an, dauer, ""] …]} (nur direkt, exakte Flughäfen)."""
    out = {}
    for t in data:
        if t.get("transfers") or (t.get("origin_airport") or t.get("origin")) != o \
                or (t.get("destination_airport") or t.get("destination")) != d or not t.get("price"):
            continue
        dep = t.get("departure_at") or ""
        day, hm = dep[:10], dep[11:16]
        dur = int(t.get("duration_to") or t.get("duration") or 0)
        arr = _hm(int(hm[:2]) * 60 + int(hm[3:5]) + dur + 60 * (_tz(d, info) - _tz(o, info))) if hm and dur else ""
        fn = f"{t.get('airline') or ''}{t.get('flight_number') or ''}"
        out.setdefault(day, []).append([float(t["price"]), t.get("airline") or "", fn, hm, arr, dur, ""])
    for v in out.values():
        v.sort(key=lambda x: x[0])
    return out


def _plan(G, done, today, now):
    """Strecken-Monate nach Dringlichkeit: nie abgefragt zuerst, dann am längsten überfällig.
    Direktstrecke und Last-Minute-Strecken (erster Monat) täglich, alles andere alle 3 Tage."""
    kinds = {}
    for kind, o, d in G:
        for a in o:
            for b in d:
                if a != b:
                    kinds.setdefault((a, b), set()).add(kind)
    items = []
    for (a, b), ks in kinds.items():
        m = today.replace(day=1)
        for i in range(max(MONTHS[k] for k in ks)):
            ym = m.strftime("%Y-%m")
            every = 1 if i == 0 and ks & {"direct", "lm"} else 3 if i <= 1 else 7   # weit voraus kennt Aviasales selten etwas
            last = done.get(f"{a}-{b}|{ym}")
            age = (now - datetime.strptime(last, "%Y-%m-%dT%H:%MZ")).total_seconds() / 86400 if last else 1e9
            if age >= every - 0.1:
                items.append((age / every, -i, a, b, ym))
            m = (m + timedelta(days=32)).replace(day=1)
    items.sort(reverse=True)
    return [x[2:] for x in items]


def run(G, st, info, rows, ts, today, stats, budget=BUDGET):
    token = os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip()
    if not token:
        stats["tp"] = {"skip": "kein Schlüssel"}
        return
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    done = st.flags.setdefault("tp", {})
    if st.flags.get("tp_v") != 2:            # Abfrageart geändert → alles einmal neu holen
        done.clear()
        st.flags["tp_v"] = 2
    cut = today.strftime("%Y-%m")
    for k in [k for k in done if k.rsplit("|", 1)[1] < cut]:   # vergangene Monate vergessen
        del done[k]
    todo = _plan(G, done, today, now)
    s = {"todo": len(todo), "calls": 0, "found": 0, "days": 0, "err": 0, "stopped": ""}
    lo = (today + timedelta(days=1)).isoformat()
    for a, b, ym in todo:
        if s["calls"] >= budget:
            break
        try:
            found = _rows(_v3(a, b, ym, token), a, b, info)
            s["calls"] += 1
            time.sleep(PAUSE)
            near = ym <= (today + timedelta(days=40)).strftime("%Y-%m")
            mx = _matrix(a, b, ym, token) if near else {}
            s["calls"] += near
            time.sleep(PAUSE if near else 0)
        except urllib.error.HTTPError as e:
            s["err"] += 1
            if e.code in (401, 403, 429):          # Schlüssel falsch oder Limit: aufhören, nicht drängeln
                s["stopped"] = f"HTTP {e.code}"
                break
            continue
        except Exception as e:
            s["err"] += 1
            if s["err"] >= 10:
                s["stopped"] = f"{type(e).__name__}: {e}"[:120]
                break
            continue
        done[f"{a}-{b}|{ym}"] = ts
        s["found"] += bool(found or mx)
        for day in set(found) | set(mx):
            if day < lo:
                continue
            if day in found:                       # Ticket mit Airline + Uhrzeit (≤ 48 h alt)
                fl, t = found[day][:6], ts
            else:                                  # nur Tagesbestpreis, Alter = Fundzeit
                fl, t = [[mx[day][0], "", "", "", "", 0, ""]], mx[day][1] or ts
            st.px.setdefault(f"{a}-{b}|{day}", {})["a"] = [t, fl]
            rows.append({"ts": ts, "src": "a", "o": a, "d": b, "day": day, "min": fl[0][0], "al": fl[0][1], "n": len(fl)})
            s["days"] += 1
    stats["tp"] = s
