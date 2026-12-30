"""Kiwi.com – Online-Reisebüro, unabhängig von Google. Preiskalender je Tag über die öffentliche Schnittstelle der Website
(api.skypicker.com, ohne Schlüssel, getestet vom GitHub-Server am 30.12.2026).
- je Richtung Hamburg ⇄ Gran Canaria: günstigster Nonstop-Preis (k) und günstigste Verbindung mit Umsteigen (kz)
- ohne „Versteckte-Stadt“- und Wegwerf-Tickets; ein Abruf = 31 Tage; alle 12 Std. neu
- Kiwi-Preise sind Verkaufspreise des Reisebüros (meist ein paar Euro über dem Airline-Preis) → nur Vergleich, nie Hauptpreis
- 403/429: Lauf beenden, 6 Std. Pause – keine Umgehung"""
import json, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from . import config as C

URL = "https://api.skypicker.com/umbrella/v2/graphql?featureName=useQuickNavPricesQuery"
UA = "flugradar/1.0 (+https://rolfsuhr.github.io/flugradar/)"
EVERY_H, PAUSE_H, WIN = 12, 6, 31
Q = ("query useQuickNavPricesQuery($search: SearchPriceGraphInput $filter: ItinerariesFilterInput $options: ItinerariesOptionsInput) "
     "{ itineraryPriceGraph(search: $search, filter: $filter, options: $options) { __typename ... on ItineraryPriceGraph "
     "{ prices { date price { roundedAmount } } } ... on AppError { error: message } } }")


class Stop(Exception):
    pass


def _vars(o, d, a, b, direct):
    f = {"allowChangeInboundDestination": True, "allowChangeInboundSource": True, "allowDifferentStationConnection": True,
         "enableSelfTransfer": True, "enableThrowAwayTicketing": False, "enableTrueHiddenCity": False,
         "transportTypes": ["FLIGHT"], "contentProviders": ["KIWI"], "flightsApiLimit": 25}
    if direct:
        f["maxStopsCount"] = 0
    return {"search": {"itinerary": {"source": {"ids": [f"Station:airport:{o}"]}, "destination": {"ids": [f"Station:airport:{d}"]},
                                     "outboundDepartureDate": {"start": f"{a}T00:00:00", "end": f"{b}T23:59:59"}},
                       "passengers": {"adults": 1, "children": 0, "infants": 0, "adultsHoldBags": [0], "adultsHandBags": [0],
                                      "childrenHoldBags": [], "childrenHandBags": []},
                       "cabinClass": {"cabinClass": "ECONOMY", "applyMixedClasses": False}},
            "filter": f,
            "options": {"sortBy": "PRICE", "contentProviders": ["KIWI"], "currency": "eur", "locale": "de", "market": "de",
                        "partner": "skypicker", "partnerMarket": "de", "affilID": "skypicker", "storeSearch": False}}


def _graph(o, d, a, b, direct):
    """→ {tag: preis} (Tage ohne Angebot fehlen)."""
    body = json.dumps({"query": Q, "variables": _vars(o, d, a, b, direct)}).encode()
    req = urllib.request.Request(URL, data=body, headers={"content-type": "application/json", "user-agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Stop(f"HTTP {e.code}")
        raise
    g = (j.get("data") or {}).get("itineraryPriceGraph") or {}
    if g.get("__typename") != "ItineraryPriceGraph":
        raise RuntimeError(str(g.get("error") or j.get("errors") or g)[:160])
    return {p["date"][:10]: float(p["price"]["roundedAmount"]) for p in g.get("prices") or []
            if (p.get("price") or {}).get("roundedAmount")}


def run(st, rows, ts, today, stats):
    F = st.flags.setdefault("kiwi", {})
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    last = datetime.strptime(F["at"], "%Y-%m-%dT%H:%MZ") if F.get("at") else None
    if last and now - last < timedelta(hours=EVERY_H if not F.get("stop") else PAUSE_H):
        stats["kiwi"] = {"skip": "noch frisch" if not F.get("stop") else f"Pause nach {F['stop']}"}
        return
    s = {"calls": 0, "days": 0, "err": 0, "stopped": ""}
    lo, hi = today + timedelta(days=1), today + timedelta(days=C.H_DIRECT)
    try:
        for o, d in ((C.HOME, C.DEST), (C.DEST, C.HOME)):
            for direct, key in ((True, "k"), (False, "kz")):
                a = lo
                while a <= hi:
                    b = min(a + timedelta(days=WIN - 1), hi)
                    try:
                        got = _graph(o, d, a.isoformat(), b.isoformat(), direct)
                    except Stop:
                        raise
                    except Exception as e:
                        s["err"] += 1
                        print(f"[kiwi] {o}-{d} {a}: {type(e).__name__}: {str(e)[:120]}")
                        if s["err"] >= 3:
                            raise Stop(f"{type(e).__name__}")
                        a = b + timedelta(days=1)
                        continue
                    s["calls"] += 1
                    for day, p in got.items():
                        st.px.setdefault(f"{o}-{d}|{day}", {})[key] = [ts, [[p, "", "", "", "", 0, "Kiwi"]]]
                        rows.append({"ts": ts, "src": key, "o": o, "d": d, "day": day, "min": p, "al": "", "n": 1})
                        s["days"] += 1
                    a = b + timedelta(days=1)
                    time.sleep(1.0)                                    # schonend: höchstens 1 Abruf pro Sekunde
        F.pop("stop", None)
    except Stop as e:
        s["stopped"] = F["stop"] = str(e)
    F["at"] = now.strftime("%Y-%m-%dT%H:%MZ")
    stats["kiwi"] = s
