"""Kiwi.com – Online-Reisebüro, unabhängig von Google. Preiskalender je Tag über die öffentliche Schnittstelle der Website
(api.skypicker.com, ohne Schlüssel, getestet vom GitHub-Server am 30.12.2026).
- je Richtung Hamburg ⇄ Gran Canaria: günstigster Nonstop-Preis (k) und günstigste Verbindung mit Umsteigen (kz)
- ohne „Versteckte-Stadt“- und Wegwerf-Tickets; ein Abruf = 31 Tage; alle 12 Std. neu
- Kiwi-Preise sind Verkaufspreise des Reisebüros (meist ein paar Euro über dem Airline-Preis) → nur Vergleich, nie Hauptpreis
- Teilstrecken der Zwischenstopps (legs): nonstop, als Lückenfüller, wo andere Quellen fehlen oder älter als 3 Tage sind
  (Test 30.12.: 30 Strecken, 419 Tage gegen frische Google-Preise: Median +4 €, 85 % in ±10 %, 93 % in ±20 %, kein Tag fehlte)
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
                    if direct:                                     # geprüft, aber kein Direktflug: festhalten (sonst nicht von „nicht abgefragt“ zu trennen)
                        rows += [{"ts": ts, "src": key, "o": o, "d": d, "day": x, "min": "", "al": "", "n": 0}
                                 for k in range((b - a).days + 1) if (x := (a + timedelta(days=k)).isoformat()) not in got]
                    a = b + timedelta(days=1)
                    time.sleep(1.0)                                    # schonend: höchstens 1 Abruf pro Sekunde
        F.pop("stop", None)
    except Stop as e:
        s["stopped"] = F["stop"] = str(e)
    F["at"] = now.strftime("%Y-%m-%dT%H:%MZ")
    stats["kiwi"] = s


LEG_IV = (2, 3, 7, 7, 7, 7)      # Abstand in Tagen je 31-Tage-Fenster (nah öfter)
LEG_RUN, LEG_DAY = 500, 2400     # Obergrenze je Lauf (~12 Min.) und je Tag (nur beim ersten Füllen nötig, danach ~510/Tag)


def lm_pairs():
    """Last Minute ab anderen Flughäfen: täglich das nächste 31-Tage-Fenster (2 Abrufe je Flughafen)."""
    return {p for a in C.LM if a != C.HOME for p in ((C.DEST, a), (a, C.DEST))}


def legs(st, need, rows, ts, today, stats):
    """Nonstop-Preise der Zwischenstopp-Teilstrecken und Last Minute; erst nie geholte/nahe Fenster. F.done[strecke][monatsfenster] = Zeitpunkt."""
    F = st.flags.setdefault("kiwi_legs", {})
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    age = lambda t: (now - datetime.strptime(t, "%Y-%m-%dT%H:%MZ")).total_seconds()
    if F.get("stop") and age(F["at"]) < PAUSE_H * 3600:
        stats["kiwi_legs"] = {"skip": f"Pause nach {F['stop']}"}
        return
    if (F.get("used") or {}).get("day") != today.isoformat():
        F["used"] = {"day": today.isoformat(), "n": 0}
    done, H = F.setdefault("done", {}), max(C.H_RET, C.H_OUT, C.H_HOP)
    todo, need, LM = [], set(need), lm_pairs()
    for o, d in sorted(need | LM):
        if {o, d} == {C.HOME, C.DEST}:
            continue
        for i, lo in enumerate(range(1, H + 1, WIN)):
            lm = i == 0 and (o, d) in LM
            if (o, d) not in need and not lm:
                break
            t = (done.get(f"{o}-{d}") or {}).get(str(i))
            od = age(t) / 86400 / (0.9 if lm else LEG_IV[min(i, 5)]) if t else 99
            if od >= 1:
                todo.append((0 if i < 2 else 1, -od, i, o, d, lo, min(lo + WIN - 1, H)))
    todo.sort()
    s = {"calls": 0, "days": 0, "err": 0, "todo": len(todo), "stopped": ""}
    try:
        for _, _, i, o, d, lo, hi in todo[:max(0, min(LEG_RUN, LEG_DAY - F["used"]["n"]))]:
            try:
                got = _graph(o, d, (today + timedelta(days=lo)).isoformat(), (today + timedelta(days=hi)).isoformat(), True)
            except Stop:
                raise
            except Exception as e:
                s["err"] += 1
                print(f"[kiwi] {o}-{d}: {type(e).__name__}: {str(e)[:120]}")
                if s["err"] >= 5:
                    raise Stop(type(e).__name__)
                continue
            finally:
                F["used"]["n"] += 1
                time.sleep(1.0)
            s["calls"] += 1
            done.setdefault(f"{o}-{d}", {})[str(i)] = ts
            for k in range(lo, hi + 1):
                day = (today + timedelta(days=k)).isoformat()
                key = f"{o}-{d}|{day}"
                if i == 0 and (o, d) in LM:                      # lückenlose Reihe für ein späteres Last-Minute-Modell (leer = kein Angebot)
                    rows.append({"ts": ts, "src": "k", "o": o, "d": d, "day": day, "min": got.get(day, ""), "al": "", "n": int(day in got)})
                if day in got:
                    st.px.setdefault(key, {})["k"] = [ts, [[got[day], "", "", "", "", 0, ""]]]
                    s["days"] += 1
                elif key in st.px:
                    st.px[key].pop("k", None)                    # Angebot weg
        F.pop("stop", None)
    except Stop as e:
        s["stopped"] = F["stop"] = str(e)
    F["at"] = now.strftime("%Y-%m-%dT%H:%MZ")
    s["left"] = len(todo) - s["calls"]                           # Rest → radar.yml stößt den nächsten Lauf an
    stats["kiwi_legs"] = s
