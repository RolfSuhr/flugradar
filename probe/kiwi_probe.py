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
print("== 1. Preis ohne und mit einem Aufgabekoffer (1 Person, nonstop)", A, B)
L = """HAJ-LPA LPA-HAJ HAM-LPA LPA-HAM HAJ-AGP AGP-LPA LPA-AGP AGP-HAJ HAJ-BCN BCN-LPA LPA-BCN BCN-HAJ HAJ-PMI PMI-LPA LPA-PMI PMI-HAJ HAM-STN STN-LPA LPA-STN
STN-LBC HAM-MAD MAD-LPA LPA-MAD MAD-HAM HAJ-ZRH ZRH-LPA HAJ-FNC LPA-FNC FNC-HAJ HAJ-AMS AMS-LPA LPA-AMS HAM-DUB LPA-TFS HAJ-LIS LIS-LPA LPA-LIS LIS-HAJ HAJ-MXP BGY-LPA""".split()
for r in L:
    o, d = r.split("-")
    a0, a1 = graph(o, d, A, B, True), graph(o, d, A, B, True, (1,))
    print(f"{r}: ohne {len(a0)} Tage Median {S.median(a0.values()) if a0 else '-'} | mit {len(a1)} Tage Median {S.median(a1.values()) if a1 else '-'} | Aufschlag {dist(a0, a1)}", flush=True)

print("== 2. Zwei Personen: Summe oder je Person?")
for r in ("HAM-LPA", "LPA-STN", "HAJ-AGP"):
    o, d = r.split("-")
    x = {h: graph(o, d, A, B, True, h) for h in ((0,), (1,), (2,), (0, 0), (1, 0), (1, 1))}
    for k in sorted(x[(0,)])[:6]:
        print(r, k, {str(h): v.get(k) for h, v in x.items()})

print("== 3. Mit Umsteigen (nächste Verbindung am selben Tag), ohne und mit Koffer")
for r in ("HAJ-LPA", "LPA-HAJ", "HAM-LPA", "LPA-HAM", "LBC-LPA", "LPA-LBC"):
    o, d = r.split("-")
    a0, a1 = graph(o, d, A, B, False), graph(o, d, A, B, False, (1,))
    print(f"{r}: ohne {len(a0)} Tage Median {S.median(a0.values()) if a0 else '-'} | mit {len(a1)} Tage Median {S.median(a1.values()) if a1 else '-'} | {dist(a0, a1)}", flush=True)

print("== 4. Einzelne Angebote: Fluggesellschaft, Zeiten, Gewicht des Koffers")
for r in ("LPA-STN", "HAJ-AGP", "HAJ-LPA", "BCN-LPA", "HAM-LPA", "MAD-LPA"):
    o, d = r.split("-")
    for hold in ((0,), (1,)):
        j = post("SearchOneWayItinerariesQuery", QO, var(o, d, "2027-02-16", "2027-02-20", True, hold, None, 6))
        g = (j.get("data") or {}).get("onewayItineraries") or {}
        if g.get("__typename") != "Itineraries":
            print(r, hold, "FEHLER", str(g.get("error") or j.get("errors") or g)[:600])
            continue
        for it in (g.get("itineraries") or [])[:5]:
            sg = [s["segment"] for s in ((it.get("sector") or {}).get("sectorSegments") or [])]
            bi = it.get("bagsInfo") or {}
            tier = lambda t: [(x["tierPrice"]["amount"], [((b.get("weight") or {}).get("value")) for b in x.get("bags") or []]) for x in t or []]
            print(r, hold, it["price"]["amount"], [(s["carrier"]["code"], s["code"], s["source"]["localTime"][:16], s["destination"]["localTime"][11:16]) for s in sg],
                  "inkl.", bi.get("includedCheckedBags"), "Koffer", tier(bi.get("checkedBagTiers")), "Hand", bi.get("includedHandBags"), tier(bi.get("handBagTiers")), flush=True)
print("Abrufe", N)
