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


print("== 5. Eine Abfrage = alle Flüge eines Monats? (Zahl der Angebote, Tage mit Angebot gegenüber Kalender)")
for r in ("HAJ-LPA", "HAJ-AGP", "BCN-LPA", "HAM-PMI"):
    o, d = r.split("-")
    cal = graph(o, d, A, B, True)
    for limit, api in ((50, 25), (200, 25), (200, 200), (500, 500)):
        it, info = offers(o, d, A, B, limit, api)
        if it is None:
            print(r, limit, api, "FEHLER", info)
            continue
        best = {}
        for x in it:
            sg = [s["segment"] for s in ((x.get("sector") or {}).get("sectorSegments") or [])]
            k, p = sg[0]["source"]["localTime"][:10], float(x["price"]["amount"])
            best[k] = min(best.get(k, 1e9), p)
        diff = [round(best[k] - cal[k]) for k in best.keys() & cal.keys()]
        print(r, "limit", limit, "api", api, "→", len(it), "Angebote,", len(best), "von", len(cal), "Tagen,", info, "| Abweichung zum Kalender", collections.Counter(diff).most_common(4), flush=True)
print("== 6. Kürzere Fenster (7 Tage)")
for r in ("HAJ-LPA", "BCN-LPA", "LPA-STN"):
    o, d = r.split("-")
    for limit, api in ((50, 25), (100, 100)):
        it, info = offers(o, d, "2027-02-08", "2027-02-14", limit, api)
        if it is None:
            print(r, "FEHLER", info)
            continue
        days = collections.Counter(x["sector"]["sectorSegments"][0]["segment"]["source"]["localTime"][:10] for x in it)
        print(r, limit, api, len(it), dict(sorted(days.items())), info, flush=True)
print("== 7. Koffer je Fluggesellschaft (Preis, Gewicht) auf Strecken ab Hannover")
al = {}
for r in ("HAJ-LPA", "LPA-HAJ", "HAJ-PMI", "HAJ-BCN", "HAJ-ZRH", "HAJ-AMS", "HAJ-FRA", "HAJ-MUC", "HAJ-VIE", "HAJ-CPH", "HAJ-CDG", "HAJ-FUE", "FUE-LPA", "HAJ-TFS", "PMI-LPA", "AMS-LPA", "ZRH-LPA", "LIS-LPA", "FRA-LPA", "MUC-LPA", "CPH-LPA", "VIE-LPA"):
    o, d = r.split("-")
    it, info = offers(o, d, "2027-02-10", "2027-02-24", 50, 50)
    for x in it or []:
        sg = x["sector"]["sectorSegments"][0]["segment"]
        bi = x.get("bagsInfo") or {}
        t = (bi.get("checkedBagTiers") or [None])[0]
        al.setdefault((sg["carrier"]["code"], r), collections.Counter())[(bi.get("includedCheckedBags"), t and round(float(t["tierPrice"]["amount"])), t and tuple((b.get("weight") or {}).get("value") for b in t["bags"]), bi.get("hasNoCheckedBaggage"))] += 1
for k, v in sorted(al.items()):
    print(k, v.most_common(4))
print("Abrufe", N)
