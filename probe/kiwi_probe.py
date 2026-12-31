"""Test für den Papa-Reiter: Liefert der Kiwi-Preiskalender Preise mit Aufgabekoffer, und wie viel kostet der Koffer je Strecke?
Nur Lesen, höchstens 1 Abruf je Sekunde, keine Umgehung: bei 403/429 Ende."""
import collections, json, statistics as S, sys, time, urllib.error, urllib.request

API = "https://api.skypicker.com/umbrella/v2/graphql?featureName="
UA = "flugradar/1.0 (+https://rolfsuhr.github.io/flugradar/)"
QG = ("query useQuickNavPricesQuery($search: SearchPriceGraphInput $filter: ItinerariesFilterInput $options: ItinerariesOptionsInput) "
      "{ itineraryPriceGraph(search: $search, filter: $filter, options: $options) { __typename ... on ItineraryPriceGraph "
      "{ prices { date price { roundedAmount } } } ... on AppError { error: message } } }")
QO = ("query SearchOneWayItinerariesQuery($search: SearchOnewayInput $filter: ItinerariesFilterInput $options: ItinerariesOptionsInput) "
      "{ onewayItineraries(search: $search, filter: $filter, options: $options) { __typename ... on AppError { error: message } ... on Itineraries "
      "{ itineraries { __typename ... on ItineraryOneWay { price { amount } bagsInfo { includedCheckedBags includedHandBags hasNoCheckedBaggage "
      "checkedBagTiers { tierPrice { amount } bags { weight { value } } } handBagTiers { tierPrice { amount } bags { weight { value } } } } "
      "sector { sectorSegments { segment { source { localTime station { code } } destination { localTime station { code } } carrier { code name } code } } } } } } } }")
N = 0


def post(feature, query, var):
    global N
    N += 1
    time.sleep(1.0)
    req = urllib.request.Request(API + feature, data=json.dumps({"query": query, "variables": var}).encode(),
                                 headers={"content-type": "application/json", "user-agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read()[:300]
        if e.code in (403, 429):
            print("ABBRUCH", e.code, body)
            sys.exit(0)
        return {"errors": f"HTTP {e.code} {body}"}


def var(o, d, a, b, direct, hold=(0,), hand=None, limit=25):
    f = {"allowChangeInboundDestination": True, "allowChangeInboundSource": True, "allowDifferentStationConnection": True,
         "enableSelfTransfer": True, "enableThrowAwayTicketing": False, "enableTrueHiddenCity": False,
         "transportTypes": ["FLIGHT"], "contentProviders": ["KIWI"], "flightsApiLimit": 25, "limit": limit}
    if direct:
        f["maxStopsCount"] = 0
    if limit == 25:
        f.pop("limit")
    return {"search": {"itinerary": {"source": {"ids": [f"Station:airport:{o}"]}, "destination": {"ids": [f"Station:airport:{d}"]},
                                     "outboundDepartureDate": {"start": f"{a}T00:00:00", "end": f"{b}T23:59:59"}},
                       "passengers": {"adults": len(hold), "children": 0, "infants": 0, "adultsHoldBags": list(hold),
                                      "adultsHandBags": list(hand or [0] * len(hold)), "childrenHoldBags": [], "childrenHandBags": []},
                       "cabinClass": {"cabinClass": "ECONOMY", "applyMixedClasses": False}},
            "filter": f, "options": {"sortBy": "PRICE", "contentProviders": ["KIWI"], "currency": "eur", "locale": "de", "market": "de",
                                     "partner": "skypicker", "partnerMarket": "de", "affilID": "skypicker", "storeSearch": False}}


def graph(o, d, a, b, direct, hold=(0,), hand=None):
    j = post("useQuickNavPricesQuery", QG, var(o, d, a, b, direct, hold, hand))
    g = (j.get("data") or {}).get("itineraryPriceGraph") or {}
    if g.get("__typename") != "ItineraryPriceGraph":
        print("  FEHLER", o, d, str(g.get("error") or j.get("errors") or g)[:200])
        return {}
    return {p["date"][:10]: float(p["price"]["roundedAmount"]) for p in g.get("prices") or [] if (p.get("price") or {}).get("roundedAmount")}


def dist(a, b):
    x = [round(b[k] - a[k]) for k in sorted(a.keys() & b.keys())]
    return f"n={len(x)} Median {S.median(x):+.0f} | " + " ".join(f"{k:+d}×{n}" for k, n in collections.Counter(x).most_common(7)) if x else "keine"


A, B = "2027-02-08", "2027-03-10"


def offers(o, d, a, b, limit, api, hold=(0,), sort="PRICE"):
    v = var(o, d, a, b, True, hold, None, limit)
    v["filter"]["limit"], v["filter"]["flightsApiLimit"], v["options"]["sortBy"] = limit, api, sort
    t = time.time()
    j = post("SearchOneWayItinerariesQuery", QO, v)
    g = (j.get("data") or {}).get("onewayItineraries") or {}
    if g.get("__typename") != "Itineraries":
        return None, str(g.get("error") or j.get("errors") or g)[:300]
    return g.get("itineraries") or [], f"{time.time() - t - 1:.1f} s, {len(json.dumps(j)) // 1024} KB"


Q2 = QO.replace("... on ItineraryOneWay { price", "... on ItineraryOneWay { travelHack { isTrueHiddenCity isVirtualInterlining isThrowawayTicket } price")
EETZ = {"LPA": 0, "TFS": 0, "TFN": 0, "ACE": 0, "FUE": 0, "FNC": 0, "LIS": 0, "OPO": 0, "FAO": 0, "STN": 0, "LGW": 0, "LHR": 0, "LTN": 0, "DUB": 0, "MAN": 0, "EDI": 0, "BRS": 0, "BHX": 0, "GLA": 0}


def tot(sg):
    f = lambda t: time.mktime(time.strptime(t[:16], "%Y-%m-%dT%H:%M")) / 60
    a, b = sg[0]["source"], sg[-1]["destination"]
    return round(f(b["localTime"]) - f(a["localTime"]) - 60 * (EETZ.get(b["station"]["code"], 1) - EETZ.get(a["station"]["code"], 1)))


print("== 8. Einmal umsteigen (höchstens 1 Stopp), Preis inkl. 1 Koffer, 10-Tage-Fenster")
ok = Q2
for r in ("HAJ-LPA", "LPA-HAJ", "HAM-LPA", "LPA-HAM", "LBC-LPA", "LPA-LBC"):
    o, d = r.split("-")
    for a, b in (("2027-02-08", "2027-02-17"), ("2027-04-10", "2027-04-19")):
        v = var(o, d, a, b, False, (1,), None, 50)
        v["filter"].update(limit=50, flightsApiLimit=50, maxStopsCount=1)
        j = post("SearchOneWayItinerariesQuery", ok, v)
        g = (j.get("data") or {}).get("onewayItineraries") or {}
        if g.get("__typename") != "Itineraries" and ok is Q2:
            print("travelHack geht nicht:", str(j.get("errors") or g)[:300])
            ok = QO
            j = post("SearchOneWayItinerariesQuery", ok, v)
            g = (j.get("data") or {}).get("onewayItineraries") or {}
        L = g.get("itineraries") or []
        rows = []
        for x in L:
            sg = [s["segment"] for s in x["sector"]["sectorSegments"]]
            rows.append((sg[0]["source"]["localTime"][:10], float(x["price"]["amount"]), len(sg) - 1, tot(sg), "+".join(s["carrier"]["code"] for s in sg),
                         ">".join([sg[0]["source"]["station"]["code"]] + [s["destination"]["station"]["code"] for s in sg]), sg[0]["source"]["localTime"][11:16] + "-" + sg[-1]["destination"]["localTime"][5:16],
                         (x.get("travelHack") or {}).get("isVirtualInterlining")))
        days = {x[0] for x in rows}
        n1 = [x for x in rows if x[2] == 1]
        print(f"{r} {a}: {len(rows)} Angebote, {len(days)} Tage, mit Umstieg {len(n1)}, davon ≤ 12 Std. {sum(x[3] <= 720 for x in n1)}", flush=True)
        for x in sorted(n1, key=lambda x: x[1])[:4] + sorted((x for x in n1 if x[3] <= 720), key=lambda x: x[1])[:3]:
            print("    ", x)
print("== 9. Kofferpreis im Winter und Sommer")
for r in ("STN-LPA", "LPA-STN", "BGY-LPA", "AGP-LPA", "HAM-LPA", "HAJ-LPA", "HAM-STN", "AGP-LBC"):
    o, d = r.split("-")
    for a, b in (("2027-02-01", "2027-02-28"), ("2027-04-01", "2027-04-30"), ("2027-06-01", "2027-06-28")):
        it, info = offers(o, d, a, b, 50, 50)
        c = {}
        for x in it or []:
            sg = x["sector"]["sectorSegments"][0]["segment"]
            t = ((x.get("bagsInfo") or {}).get("checkedBagTiers") or [None])[0]
            c.setdefault(sg["carrier"]["code"], []).append(0 if (x.get("bagsInfo") or {}).get("includedCheckedBags") else t and round(float(t["tierPrice"]["amount"])))
        print(r, a[:7], len(it or []), {k: (S.median([y for y in v if y is not None] or [0]), min(y for y in v if y is not None) if any(y is not None for y in v) else None, max(y for y in v if y is not None) if any(y is not None for y in v) else None, len(v)) for k, v in c.items()}, flush=True)
print("Abrufe", N)
