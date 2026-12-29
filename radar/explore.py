"""Entdecken (kostenlos): günstigste Preise zu allen Zielen ab den Flughäfen rund um Kiel und ab Gran Canaria,
dazu Tagespreise inkl. Umstieg für die Gran-Canaria-Strecken („Alle Flüge“ in der Flugsuche, auch ohne Erweiterung).
- Aviasales Data API (offiziell, Schlüssel TRAVELPAYOUTS_TOKEN):
  · je Abflughafen + Monat eine Abfrage für alle Ziele (einmal mit Umstieg, einmal nur nonstop)
  · je Gran-Canaria-Strecke + Monat die Tagesbestpreise inkl. Umstieg (prices_for_dates, ein Ticket je Tag)
- Ryanair: öffentliche Preisliste (farfnd oneWayFares) – alle Ryanair-Ziele je Abflughafen + Monat.
  Normale Anfrage ohne Browser-Tarnung; lehnt Ryanair ab, wird ausgesetzt (nicht umgangen).
Eigener, gedeckelter Topf: läuft nach den Gran-Canaria-Abfragen und nimmt ihnen nichts weg.
Stand liegt in state/explore.json (Branch data)."""
import json, os, time, urllib.error, urllib.parse, urllib.request
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from . import config as C

TP = "https://api.travelpayouts.com"
RY = "https://services-api.ryanair.com/farfnd/v4/oneWayFares"
UA = "flugradar/1.0 (+https://rolfsuhr.github.io/flugradar/)"
BUDGET_TP, BUDGET_RY = 50, 30          # Abfragen je Lauf
PAUSE_TP, PAUSE_RY = 1.1, 1.5          # Sekunden zwischen Abfragen (freundlich bleiben)


def _months(today, n):
    m, out = today.replace(day=1), []
    for _ in range(n):
        out.append(m.strftime("%Y-%m"))
        m = (m + timedelta(days=32)).replace(day=1)
    return out


def _due(entry, i, now):
    """Nah (erste 3 Monate) alle 20 Std., weiter weg alle 44 Std. frisch holen."""
    if not entry:
        return True
    age = (now - datetime.strptime(entry[0], "%Y-%m-%dT%H:%MZ")).total_seconds() / 3600
    return age >= (20 if i < 3 else 44)


def _get(url, q, token=None):
    if token:
        q = {**q, "token": token}
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(q)}", headers={"Accept": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def _hm(s):
    return s[11:16] if len(s or "") >= 16 else ""


def tp_all(o, ym, direct, token):
    """Alle Ziele ab o im Monat ym → {Zielflughafen: [preis, tag, ab, airline, flugnr, umstiege, dauer]}."""
    j = _get(f"{TP}/aviasales/v3/prices_for_dates", {"origin": o, "departure_at": ym, "one_way": "true", "unique": "true",
             "direct": "true" if direct else "false", "sorting": "price", "limit": 1000, "currency": "eur"}, token)
    if not j.get("success", True):
        raise RuntimeError(str(j.get("error") or j)[:200])
    out = {}
    for t in j.get("data") or []:
        d, dep = t.get("destination_airport") or t.get("destination"), t.get("departure_at") or ""
        if not d or not t.get("price") or not dep.startswith(ym) or (t.get("origin_airport") or o) == d or (direct and t.get("transfers")):
            continue
        x = [round(float(t["price"])), dep[:10], _hm(dep), t.get("airline") or "", f"{t.get('airline') or ''}{t.get('flight_number') or ''}",
             int(t.get("transfers") or 0), int(t.get("duration_to") or t.get("duration") or 0)]
        if d not in out or x[0] < out[d][0]:
            out[d] = x
    return out


def tp_days(o, d, ym, token):
    """Tagesbestpreise inkl. Umstieg einer Strecke → {tag: [preis, ab, airline, flugnr, umstiege, dauer]}.
    prices_for_dates mit one_way=true liefert je Abflugtag das günstigste Ticket (grouped_prices war zu lückenhaft)."""
    j = _get(f"{TP}/aviasales/v3/prices_for_dates", {"origin": o, "destination": d, "departure_at": ym, "one_way": "true",
             "direct": "false", "unique": "false", "sorting": "price", "limit": 1000, "currency": "eur"}, token)
    if not j.get("success", True):
        raise RuntimeError(str(j.get("error") or j)[:200])
    out = {}
    for t in j.get("data") or []:
        dep = t.get("departure_at") or ""
        if not t.get("price") or not dep.startswith(ym) or (t.get("origin_airport") or o) != o or (t.get("destination_airport") or d) != d:
            continue
        x = [round(float(t["price"])), _hm(dep), t.get("airline") or "", f"{t.get('airline') or ''}{t.get('flight_number') or ''}",
             int(t.get("transfers") or 0), int(t.get("duration_to") or t.get("duration") or 0)]
        if dep[:10] not in out or x[0] < out[dep[:10]][0]:
            out[dep[:10]] = x
    return out


def ry_all(o, ym):
    """Alle Ryanair-Ziele ab o im Monat ym → {Ziel: [preis, tag, ab, flugnr]} (günstigster Tag je Ziel)."""
    y, m = map(int, ym.split("-"))
    j = _get(RY, {"departureAirportIataCode": o, "outboundDepartureDateFrom": f"{ym}-01",
                  "outboundDepartureDateTo": f"{ym}-{monthrange(y, m)[1]:02d}", "currency": "EUR", "market": "de-de", "language": "de"})
    out = {}
    for f in j.get("fares") or []:
        ob = f.get("outbound") or {}
        d, dep, pr = (ob.get("arrivalAirport") or {}).get("iataCode"), ob.get("departureDate") or "", (ob.get("price") or {}).get("value")
        if not d or not pr or not dep.startswith(ym):
            continue
        x = [round(float(pr), 2), dep[:10], _hm(dep), (ob.get("flightNumber") or "").replace(" ", "")]
        if d not in out or x[0] < out[d][0]:
            out[d] = x
    return out


def load(store):
    p = Path(store) / "state" / "explore.json"
    try:
        return json.loads(p.read_text())
    except Exception:
        return {"v": 1, "tp": {}, "any": {}, "ry": {}, "ry_off": ""}


def save(store, S):
    p = Path(store) / "state" / "explore.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(S, separators=(",", ":")))


def run(store, today, stats):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    ts = now.strftime("%Y-%m-%dT%H:%MZ")
    S, s = load(store), {"tp": 0, "tp_ok": 0, "any": 0, "ry": 0, "ry_ok": 0, "dests": 0, "err": ""}
    if S.get("any_v") != 2:                     # Abfrageart der Umsteigepreise geändert → neu holen
        S["any"], S["any_v"] = {}, 2
    start = today + timedelta(days=5)          # Restmonat mit weniger als 5 Tagen überspringen
    months = _months(start, C.EXPLORE_MONTHS)
    for part in ("tp", "any", "ry"):           # vergangene Monate vergessen
        for k in [k for k in S[part] if k.split("|")[1] < months[0]]:
            del S[part][k]
    token = os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip()
    # 1) Aviasales: Tagespreise inkl. Umstieg für Gran Canaria, dann „alle Ziele“ je Abflughafen
    jobs = []
    gm = _months(start, C.ANY_MONTHS)
    for i, ym in enumerate(gm):
        for o, d in C.ANY_ROUTES:
            k = f"{o}-{d}|{ym}"
            if _due(S["any"].get(k), i, now):
                jobs.append((i, 0, "any", k, (o, d, ym)))
    for i, ym in enumerate(months):
        for o in C.EXPLORE_FROM:
            for mode in ("a", "n"):
                k = f"{o}|{ym}|{mode}"
                if _due(S["tp"].get(k), i, now):
                    jobs.append((i, 1, "tp", k, (o, ym, mode == "n")))
    jobs.sort(key=lambda x: (x[0], x[1]))     # nahe Monate zuerst, Gran Canaria vor „alle Ziele“
    if token:
        for i, _, part, k, args in jobs:
            if s["tp"] + s["any"] >= BUDGET_TP:
                break
            try:
                s[part] += 1
                res = tp_days(*args, token) if part == "any" else tp_all(*args, token)
                S[part][k] = [ts, res]
                s["tp_ok"] += 1
            except urllib.error.HTTPError as e:
                s["err"] = f"Aviasales {k}: HTTP {e.code}"
                if e.code in (401, 403, 429):     # Limit/Schlüssel: aufhören, nicht drängeln
                    break
            except Exception as e:
                s["err"] = f"Aviasales {k}: {e}"[:200]
            time.sleep(PAUSE_TP)
    else:
        s["err"] = "kein Aviasales-Schlüssel"
    # 2) Ryanair: alle Ziele je Abflughafen (nach einer Ablehnung einen Tag Pause)
    off = S.get("ry_off") or ""
    if not off or off < (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%MZ"):
        S["ry_off"] = ""
        todo = [(i, f"{o}|{ym}", o, ym) for i, ym in enumerate(months) for o in C.EXPLORE_FROM if _due(S["ry"].get(f"{o}|{ym}"), i, now)]
        for i, k, o, ym in sorted(todo)[:BUDGET_RY]:
            try:
                s["ry"] += 1
                S["ry"][k] = [ts, ry_all(o, ym)]
                s["ry_ok"] += 1
            except urllib.error.HTTPError as e:
                if e.code == 404:                  # kein Ryanair-Flughafen
                    S["ry"][k] = [ts, {}]
                else:
                    s["err"] = f"Ryanair {k}: HTTP {e.code}"
                    if e.code in (403, 409, 429):  # abgelehnt → aussetzen, nicht umgehen
                        S["ry_off"] = ts
                        break
            except Exception as e:
                s["err"] = f"Ryanair {k}: {e}"[:200]
            time.sleep(PAUSE_RY)
    s["dests"] = len({d for v in S["tp"].values() for d in v[1]} | {d for v in S["ry"].values() for d in v[1]})
    save(store, S)
    stats["explore"] = s


def page(store, today):
    """Seiten-Datei: {at, from, months, o: {von: {nach: {monat: {a,n,r}}}}, any: {strecke: {tag: […, alter_std]}}}."""
    S = load(store)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    age = lambda t: round((now - datetime.strptime(t, "%Y-%m-%dT%H:%MZ")).total_seconds() / 3600, 1)
    lo = (today + timedelta(days=1)).isoformat()
    O = {}
    for k, (t, res) in S["tp"].items():
        o, ym, mode = k.split("|")
        for d, x in res.items():
            if x[1] >= lo:
                O.setdefault(o, {}).setdefault(d, {}).setdefault(ym, {})[mode] = [x[0], int(x[1][8:]), x[5], x[3]] if mode == "a" else [x[0], int(x[1][8:]), x[3]]
    for k, (t, res) in S["ry"].items():
        o, ym = k.split("|")
        for d, x in res.items():
            if x[1] >= lo:
                O.setdefault(o, {}).setdefault(d, {}).setdefault(ym, {})["r"] = [x[0], int(x[1][8:])]
    A = {}
    for k, (t, res) in S["any"].items():
        r = k.split("|")[0]
        for day, x in res.items():
            if day >= lo:
                A.setdefault(r, {})[day] = [*x, age(t)]
    ages = [age(v[0]) for part in ("tp", "ry") for v in S[part].values()]
    return {"at": now.strftime("%Y-%m-%dT%H:%MZ"), "from": C.EXPLORE_FROM, "months": _months(today + timedelta(days=5), C.EXPLORE_MONTHS),
            "age": round(sorted(ages)[len(ages) // 2], 1) if ages else None, "o": O, "any": A}
