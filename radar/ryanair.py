"""Ryanair-Tagespreise (ein Aufruf = ein ganzer Monat einer Strecke)."""
import time
from datetime import date
from .net import session

API = "https://services-api.ryanair.com/farfnd/v4/oneWayFares/{o}/{d}/cheapestPerDay"
_warm = False


def _warmup():
    global _warm
    if not _warm:
        try:
            session().get("https://www.ryanair.com/de/de", timeout=20)
        except Exception:
            pass
        _warm = True


def month(o, d, first: date):
    """→ {Tag: {p, dep, arr, fn} | None}; None = kein Flug/ausverkauft."""
    _warmup()
    r = session().get(API.format(o=o, d=d), timeout=30,
                      params={"outboundMonthOfDate": first.isoformat(), "currency": "EUR"})
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    res = {}
    for f in (r.json().get("outbound") or {}).get("fares") or []:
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
            except Exception as e:
                st["fail"] += 1
                st["err"] = f"{o}-{d}: {e}"[:200]
            time.sleep(pause)
    return out, st
