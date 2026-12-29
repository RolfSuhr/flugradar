"""Ryanair-Tagespreise (ein Aufruf = ein ganzer Monat einer Strecke).
Öffentliche Preisliste, normale Anfrage ohne Browser-Tarnung; lehnt Ryanair ab, wird der Lauf ausgesetzt."""
import json, time, urllib.error, urllib.parse, urllib.request
from datetime import date

API = "https://services-api.ryanair.com/farfnd/v4/oneWayFares/{o}/{d}/cheapestPerDay"
UA = "flugradar/1.0 (+https://rolfsuhr.github.io/flugradar/)"


def month(o, d, first: date):
    """→ {Tag: {p, dep, arr, fn} | None}; None = kein Flug/ausverkauft."""
    q = urllib.parse.urlencode({"outboundMonthOfDate": first.isoformat(), "currency": "EUR"})
    req = urllib.request.Request(f"{API.format(o=o, d=d)}?{q}", headers={"Accept": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            j = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise
    res = {}
    for f in (j.get("outbound") or {}).get("fares") or []:
        day = f.get("day")
        if not day:
            continue
        if f.get("unavailable") or f.get("soldOut") or not f.get("price"):
            res[day] = None
            continue
        dep, arr = f.get("departureDate") or "", f.get("arrivalDate") or ""
        res[day] = {"p": round(float(f["price"]["value"]), 2), "dep": dep[11:16], "arr": arr[11:16],
                    "fn": (f.get("flightNumber") or "").replace(" ", "")}
    return res


def run(legs, months, max_sec=300, pause=0.4):
    """legs: [(o,d)], months: [date] → (ergebnisse {(o,d,tag): fare|None}, stats)."""
    out, st, t0 = {}, {"calls": 0, "ok": 0, "fail": 0, "err": ""}, time.time()
    for o, d in legs:
        for m in months:
            if time.time() - t0 > max_sec or (st["fail"] >= 6 and st["ok"] == 0):
                return out, st
            st["calls"] += 1
            try:
                for day, fare in month(o, d, m).items():
                    out[(o, d, day)] = fare
                st["ok"] += 1
            except urllib.error.HTTPError as e:
                st["fail"] += 1
                st["err"] = f"{o}-{d}: HTTP {e.code}"
                if e.code in (403, 409, 429):      # abgelehnt → aufhören, nicht umgehen
                    return out, st
            except Exception as e:
                st["fail"] += 1
                st["err"] = f"{o}-{d}: {e}"[:200]
            time.sleep(pause)
    return out, st
