"""Kiwi.com – Online-Reisebüro, unabhängig von Google. Preiskalender je Tag über die öffentliche Schnittstelle der Website
(api.skypicker.com, ohne Schlüssel, getestet vom GitHub-Server am 30.12.2026).
- je Richtung Hamburg ⇄ Gran Canaria: günstigster Nonstop-Preis (k) und günstigste Verbindung mit Umsteigen (kz)
- ohne „Versteckte-Stadt“- und Wegwerf-Tickets; ein Abruf = 31 Tage; alle 12 Std. neu
- Kiwi-Preise sind Verkaufspreise des Reisebüros (meist ein paar Euro über dem Airline-Preis) → nur Vergleich, nie Hauptpreis
- Teilstrecken der Zwischenstopps (legs): nonstop, als Lückenfüller, wo andere Quellen fehlen oder älter als 3 Tage sind
  (Test 30.12.: 30 Strecken, 419 Tage gegen frische Google-Preise: Median +4 €, 85 % in ±10 %, 93 % in ±20 %, kein Tag fehlte)
- Papa-Reiter (getestet 31.12.): Strecken ab/nach Hannover mit Fluggesellschaft und Zeiten, Preis und Gewicht eines Aufgabekoffers
  je Strecke und Fluggesellschaft, Verbindungen mit einmal Umsteigen samt Koffer (`_offers`)
- 403/429: Lauf beenden, 6 Std. Pause – keine Umgehung"""
import json, statistics, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from . import config as C

URL = "https://api.skypicker.com/umbrella/v2/graphql?featureName="
UA = "flugradar/1.0 (+https://rolfsuhr.github.io/flugradar/)"
EVERY_H, PAUSE_H, WIN = 12, 6, 31
Q = ("query useQuickNavPricesQuery($search: SearchPriceGraphInput $filter: ItinerariesFilterInput $options: ItinerariesOptionsInput) "
     "{ itineraryPriceGraph(search: $search, filter: $filter, options: $options) { __typename ... on ItineraryPriceGraph "
     "{ prices { date price { roundedAmount } } } ... on AppError { error: message } } }")
QO = ("query SearchOneWayItinerariesQuery($search: SearchOnewayInput $filter: ItinerariesFilterInput $options: ItinerariesOptionsInput) "
      "{ onewayItineraries(search: $search, filter: $filter, options: $options) { __typename ... on AppError { error: message } ... on Itineraries "
      "{ itineraries { __typename ... on ItineraryOneWay { price { amount } travelHack { isVirtualInterlining } bagsInfo { includedCheckedBags "
      "hasNoCheckedBaggage checkedBagTiers { tierPrice { amount } bags { weight { value } } } } sector { sectorSegments { segment "
      "{ source { localTime station { code } } destination { localTime station { code } } carrier { code name } code } } } } } } } }")
CAP = 50              # mehr Angebote gibt eine Suche nicht her (günstigste zuerst)


class Stop(Exception):
    pass


def _vars(o, d, a, b, direct, bag=0):
    f = {"allowChangeInboundDestination": True, "allowChangeInboundSource": True, "allowDifferentStationConnection": True,
         "enableSelfTransfer": True, "enableThrowAwayTicketing": False, "enableTrueHiddenCity": False,
         "transportTypes": ["FLIGHT"], "contentProviders": ["KIWI"], "flightsApiLimit": 25}
    if direct:
        f["maxStopsCount"] = 0
    return {"search": {"itinerary": {"source": {"ids": [f"Station:airport:{o}"]}, "destination": {"ids": [f"Station:airport:{d}"]},
                                     "outboundDepartureDate": {"start": f"{a}T00:00:00", "end": f"{b}T23:59:59"}},
                       "passengers": {"adults": 1, "children": 0, "infants": 0, "adultsHoldBags": [bag], "adultsHandBags": [0],
                                      "childrenHoldBags": [], "childrenHandBags": []},
                       "cabinClass": {"cabinClass": "ECONOMY", "applyMixedClasses": False}},
            "filter": f,
            "options": {"sortBy": "PRICE", "contentProviders": ["KIWI"], "currency": "eur", "locale": "de", "market": "de",
                        "partner": "skypicker", "partnerMarket": "de", "affilID": "skypicker", "storeSearch": False}}


def _post(feature, query, var, root, typ):
    req = urllib.request.Request(URL + feature, data=json.dumps({"query": query, "variables": var}).encode(),
                                 headers={"content-type": "application/json", "user-agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Stop(f"HTTP {e.code}")
        raise
    g = (j.get("data") or {}).get(root) or {}
    if g.get("__typename") != typ:
        raise RuntimeError(str(g.get("error") or j.get("errors") or g)[:160])
    return g


def _graph(o, d, a, b, direct):
    """→ {tag: preis} (Tage ohne Angebot fehlen)."""
    g = _post("useQuickNavPricesQuery", Q, _vars(o, d, a, b, direct), "itineraryPriceGraph", "ItineraryPriceGraph")
    return {p["date"][:10]: float(p["price"]["roundedAmount"]) for p in g.get("prices") or []
            if (p.get("price") or {}).get("roundedAmount")}


def _offers(o, d, a, b, stops=0, bag=0):
    """Einzelne Angebote, günstigste zuerst → [{p, seg: [(airline, name, nummer, von, nach, ab, an)], fee, kg, fee2, sep}].
    p = 1 Person mit `bag` Koffern; fee/kg = erster Aufgabekoffer (0 = im Preis, None = keiner möglich); fee2 = Aufpreis für einen zweiten
    derselben Person (None = Kiwi verkauft keinen); sep = getrennte Tickets."""
    v = _vars(o, d, a, b, stops == 0, bag)
    v["filter"].update(limit=CAP, flightsApiLimit=CAP, maxStopsCount=stops)
    g = _post("SearchOneWayItinerariesQuery", QO, v, "onewayItineraries", "Itineraries")
    res = []
    for x in g.get("itineraries") or []:
        seg = [((s.get("carrier") or {}).get("code") or "", (s.get("carrier") or {}).get("name") or "", str(s.get("code") or ""),
                s["source"]["station"]["code"], s["destination"]["station"]["code"], s["source"]["localTime"][:16], s["destination"]["localTime"][:16])
               for s in (y["segment"] for y in x["sector"]["sectorSegments"])]
        B = x.get("bagsInfo") or {}
        T, inc = B.get("checkedBagTiers") or [], B.get("includedCheckedBags") or 0
        t = T[0] if T else None
        kg = next((int(w) for y in (t or {}).get("bags") or [] if (w := (y.get("weight") or {}).get("value"))), None)
        fee = None if B.get("hasNoCheckedBaggage") else 0.0 if inc and not (bag and t) else float(t["tierPrice"]["amount"]) if t else None
        fee2 = float(T[1]["tierPrice"]["amount"]) - float(t["tierPrice"]["amount"]) if len(T) > 1 else None      # Stufen = Preis für 1, 2 … Koffer
        res.append({"p": float(x["price"]["amount"]), "seg": seg, "fee": fee, "kg": kg, "fee2": fee2, "sep": bool((x.get("travelHack") or {}).get("isVirtualInterlining"))})
    return res


def _month(o, d, a, b):
    """Preis je Tag samt Flügen (Airline, Zeiten) und Kofferpreis. Passen nicht alle Flüge in eine Suche, ergänzt der Kalender
    die fehlenden Tage → ({tag: preis}, {tag: flüge}, angebote, abrufe)."""
    L, fl = _offers(o, d, a, b), {}
    for x in L:
        s = x["seg"][0]
        fl.setdefault(s[5][:10], []).append([round(x["p"]), s[0], f"{s[0]}{s[2]}", s[5][11:], s[6][11:], 0, s[1]])
    for v in fl.values():
        v.sort(key=lambda f: f[0])
        del v[3:]
    got, n = {k: float(v[0][0]) for k, v in fl.items()}, 1
    if len(L) >= CAP:
        time.sleep(1.0)
        got, n = {**_graph(o, d, a, b, True), **got}, 2
    return got, fl, L, n


def _bag(L):
    """Kofferpreis je Fluggesellschaft → {airline: [€, kg, € zweiter Koffer oder None]}; „“ = üblich beim günstigsten Flug des Tages (Airline unbekannt)."""
    A, best = {}, {}
    for x in L:
        s = x["seg"][0]
        A.setdefault(s[0], []).append((x["fee"], x["kg"], x["fee2"]))
        if s[5][:10] not in best or x["p"] < best[s[5][:10]][0]:
            best[s[5][:10]] = (x["p"], (x["fee"], x["kg"], x["fee2"]))
    A[""] = [v for _, v in best.values()]
    res = {}
    for al, v in A.items():
        f = [x for x in v if x[0] is not None]
        if f:
            m, z = statistics.median_low([x[0] for x in f]), [x[2] for x in f if x[2] is not None]
            res[al] = [round(m), next(x[1] for x in f if x[0] == m), round(statistics.median_low(z)) if z else None]
        elif v:
            res[al] = None                                           # Aufgabekoffer geht bei dieser Airline nicht
    return res


def _umstieg(L):
    """Beste Verbindung je Tag mit genau einem Umstieg und Ankunft am selben Tag (bis 1:30 Uhr nachts), 1 Person mit 1 Koffer
    → {tag: [preis mit koffer, davon koffer, über, airlines, ab, an, getrennte tickets, zweiter koffer]}."""
    res = {}
    for x in L:
        if len(x["seg"]) != 2 or x["fee"] is None:
            continue
        a, z = x["seg"][0], x["seg"][1]
        day, end = a[5][:10], z[6]
        if end[:10] != day and not (end[11:] <= "01:30" and (datetime.fromisoformat(end[:10]) - datetime.fromisoformat(day)).days == 1):
            continue
        if day not in res or x["p"] < res[day][0]:
            res[day] = [round(x["p"]), round(x["fee"]), a[4], a[0] if a[0] == z[0] else f"{a[0]}+{z[0]}", a[5][11:], end[11:], int(x["sep"]),
                        None if x["fee2"] is None else round(x["fee2"])]
    return res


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


BAG_IV, UMST_WIN, UMST_IV = 21, 10, (2, 4)    # Kofferpreise alle 21 Tage; Umsteigen: 10-Tage-Fenster, nah alle 2, sonst alle 4 Tage


def legs(st, need, rows, ts, today, stats, P=()):
    """Nonstop-Preise der Zwischenstopp-Teilstrecken und Last Minute; erst nie geholte/nahe Fenster. F.done[strecke][monatsfenster] = Zeitpunkt.
    P = Strecken ab/nach Hannover (Papa-Reiter). Sie und alle Strecken von/nach Hamburg, Lübeck und Gran Canaria kommen mit Fluggesellschaft, Zeiten
    und Kofferpreis (_month), der Rest nur als Kalender. b = Kofferpreis nachholen, wo er fehlt; u = Verbindungen mit einmal Umsteigen."""
    F = st.flags.setdefault("kiwi_legs", {})
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    age = lambda t: (now - datetime.strptime(t, "%Y-%m-%dT%H:%MZ")).total_seconds()
    if F.get("stop") and age(F["at"]) < PAUSE_H * 3600:
        stats["kiwi_legs"] = {"skip": f"Pause nach {F['stop']}"}
        return
    if (F.get("used") or {}).get("day") != today.isoformat():
        F["used"] = {"day": today.isoformat(), "n": 0}
    done, H = F.setdefault("done", {}), max(C.H_RET, C.H_OUT, C.H_HOP)
    bad, bags, umst, pdone = F.setdefault("bad", {}), st.flags.setdefault("bags", {}), F.setdefault("umst", {}), F.setdefault("pdone", {})
    todo, need, LM = [], set(need), lm_pairs()
    P = set(P) | {p for p in need if P and {C.HOME, C.DEST, *C.ALT_HOME} & set(p)}
    frisch = lambda r: (b := bags.get(r) or {}).get("v") == 2 and age(b["t"]) < BAG_IV * 86400      # v 2 = mit Preis für den zweiten Koffer
    for k in [k for k, t in bad.items() if age(t) > 86400]:           # nach einem Fehler 1 Tag Ruhe für dieses Fenster
        del bad[k]
    for o, d in sorted(need | LM | P):
        if {o, d} == {C.HOME, C.DEST}:
            continue
        for i, lo in enumerate(range(1, H + 1, WIN)):
            lm = i == 0 and (o, d) in LM
            if (o, d) not in need and (o, d) not in P and not lm:
                break
            t = ((pdone if (o, d) in P and i < 3 else done).get(f"{o}-{d}") or {}).get(str(i))   # nahe Fenster: Zeiten und Koffer sofort nachholen
            od = age(t) / 86400 / (0.9 if lm else LEG_IV[min(i, 5)]) if t else 99
            if od >= 1:
                todo.append((0 if i < 2 else 1, -od, i, "k", o, d, lo, min(lo + WIN - 1, H)))
    if P:
        for o, d in sorted(P | {(C.HOME, C.DEST), (C.DEST, C.HOME)}):               # Kofferpreis: eine Stichprobe (Tage 14–44) je Strecke
            if not frisch(f"{o}-{d}"):
                todo.append((1, -99, 9, "b", o, d, 14, 44))
        for o, d in sorted(p for a in (C.HOME, C.CAR, *C.ALT_HOME) for p in ((a, C.DEST), (C.DEST, a))):
            for i, lo in enumerate(range(1, H + 1, UMST_WIN)):
                t = (umst.get(f"{o}-{d}") or {}).get(str(i))
                if (od := age(t) / 86400 / UMST_IV[lo > 60] if t else 99) >= 1:
                    todo.append((0 if lo <= 60 else 1, -od, i, "u", o, d, lo, min(lo + UMST_WIN - 1, H)))
    todo = sorted(x for x in todo if f"{x[3]}{x[2]}{x[4]}-{x[5]}" not in bad)
    s = {"calls": 0, "days": 0, "err": 0, "todo": len(todo), "stopped": ""}
    fin, row, iso = 0, [], lambda k: (today + timedelta(days=k)).isoformat()
    try:
        for _, _, i, art, o, d, lo, hi in todo:
            if s["calls"] >= LEG_RUN or F["used"]["n"] >= LEG_DAY:
                break
            r, n, fl, L = f"{o}-{d}", 1, {}, None
            if art == "b" and frisch(r):                         # kam in diesem Lauf schon mit den Preisen
                fin += 1
                continue
            try:
                if art == "u":
                    L = _offers(o, d, iso(lo), iso(hi), stops=1, bag=1)
                elif art == "b":
                    L = _offers(o, d, iso(lo), iso(hi))
                elif (o, d) in P:
                    got, fl, L, n = _month(o, d, iso(lo), iso(hi))
                else:
                    got = _graph(o, d, iso(lo), iso(hi), True)
            except Stop:
                raise
            except Exception as e:
                s["err"] += 1
                bad[f"{art}{i}{r}"] = ts
                row.append(r)
                print(f"[kiwi] {r}: {type(e).__name__}: {str(e)[:120]}")
                if len(set(row)) >= 4:                           # vier Strecken nacheinander: Kiwi hat ein Problem (eine einzelne bremst nichts)
                    raise Stop(type(e).__name__)
                continue
            finally:
                F["used"]["n"] += n
                time.sleep(1.0)
            row.clear()
            s["calls"] += n
            s[art] = s.get(art, 0) + 1
            fin += 1
            if art == "u":
                umst.setdefault(r, {})[str(i)] = ts
                best = _umstieg(L)
                for day in map(iso, range(lo, hi + 1)):
                    if day in best:
                        st.px.setdefault(f"{r}|{day}", {})["u"] = [ts, best[day]]
                    elif f"{r}|{day}" in st.px:
                        st.px[f"{r}|{day}"].pop("u", None)
                continue
            if L is not None:                                    # Kofferpreise merken
                bags[r] = {"t": ts, "v": 2, "a": {**(bags.get(r) or {}).get("a", {}), **_bag(L)}}
                if art == "b":
                    continue
            done.setdefault(r, {})[str(i)] = ts
            if (o, d) in P:
                pdone.setdefault(r, {})[str(i)] = ts
            for k in range(lo, hi + 1):
                day = (today + timedelta(days=k)).isoformat()
                key = f"{o}-{d}|{day}"
                if i == 0 and (o, d) in LM:                      # lückenlose Reihe für ein späteres Last-Minute-Modell (leer = kein Angebot)
                    rows.append({"ts": ts, "src": "k", "o": o, "d": d, "day": day, "min": got.get(day, ""), "al": "", "n": int(day in got)})
                if day in got:
                    st.px.setdefault(key, {})["k"] = [ts, fl.get(day) or [[got[day], "", "", "", "", 0, ""]]]
                    s["days"] += 1
                elif key in st.px:
                    st.px[key].pop("k", None)                    # Angebot weg
        F.pop("stop", None)
    except Stop as e:
        s["stopped"] = F["stop"] = str(e)
    F["at"] = now.strftime("%Y-%m-%dT%H:%MZ")
    s["left"] = len(todo) - fin - s["err"]                       # Rest → radar.yml stößt den nächsten Lauf an
    stats["kiwi_legs"] = s
