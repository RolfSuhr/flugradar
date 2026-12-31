"""Streckennetz: welche Städte haben Nonstop-Flüge mit Gran Canaria UND Hamburg/Lübeck."""
import json, time
from pathlib import Path
from . import config as C
from .ground import DEST_CITY, HOME_CITY, LINKS
from .net import get_json

# Mehrere Flughäfen = eine Stadt (Ankunft und Abflug dürfen verschieden sein)
METRO = {
    "LHR": "London", "LGW": "London", "STN": "London", "LTN": "London", "LCY": "London", "SEN": "London",
    "MXP": "Mailand", "LIN": "Mailand", "BGY": "Mailand", "FCO": "Rom", "CIA": "Rom",
    "CDG": "Paris", "ORY": "Paris", "BVA": "Paris", "TFS": "Teneriffa", "TFN": "Teneriffa",
    "BRU": "Brüssel", "CRL": "Brüssel", "ARN": "Stockholm", "BMA": "Stockholm", "NYO": "Stockholm",
    "OSL": "Oslo", "TRF": "Oslo", "VCE": "Venedig", "TSF": "Venedig", "BSL": "Basel",
}
DE_NAME = {
    "Malaga": "Málaga", "Lisbon": "Lissabon", "Funchal": "Madeira", "Marrakech": "Marrakesch",
    "Naples": "Neapel", "Copenhagen": "Kopenhagen", "Luxembourg": "Luxemburg", "Zurich": "Zürich",
    "Geneva": "Genf", "Vienna": "Wien", "Prague": "Prag", "Warsaw": "Warschau", "Krakow": "Krakau",
    "Munich": "München", "Dusseldorf": "Düsseldorf", "Nuremberg": "Nürnberg", "Cologne": "Köln",
    "Puerto del Rosario": "Fuerteventura", "Santa Cruz De La Palma": "La Palma", "Arrecife": "Lanzarote",
    "Jerez De La Frontera": "Jerez", "Bucharest": "Bukarest", "Seville": "Sevilla", "Athens": "Athen",
    "Palma de Mallorca": "Mallorca", "Ibiza": "Ibiza", "Brussels": "Brüssel", "Hanover": "Hannover",
    "Rome": "Rom", "Milan": "Mailand", "Venice": "Venedig", "Florence": "Florenz", "Nice": "Nizza", "Belgrade": "Belgrad",
    "Rhodes": "Rhodos", "Corfu": "Korfu", "Cairo": "Kairo", "Gothenburg": "Göteborg", "Malmo": "Malmö", "Gdansk": "Danzig",
    "Wroclaw": "Breslau", "Poznan": "Posen", "Katowice": "Kattowitz", "Lubeck": "Lübeck", "Muenster": "Münster",
    "Saarbrucken": "Saarbrücken", "Tenerife": "Teneriffa", "Las Palmas": "Gran Canaria", "Mahon": "Menorca",
    "Valverde": "El Hierro", "San Sebastian De La Gomera": "La Gomera", "Westerland": "Sylt", "Moscow": "Moskau",
    "Faroe Islands": "Färöer", "Lamezia-Terme": "Lamezia Terme", "Sal": "Sal (Kapverden)",
    "Thessaloniki": "Thessaloniki", "Heraklion": "Heraklion", "Chania": "Chania", "Kos": "Kos", "Zakynthos": "Zakynthos",
}
CANARY = {"ACE", "FUE", "TFS", "TFN", "SPC", "VDE", "GMZ"}
REGIONS = [  # Reihenfolge = Anzeige
    ("Irland & UK", {"IE", "GB"}), ("Spanien & Portugal", {"ES", "PT"}), ("Kanaren-Hopping", set()),
    ("Besondere Ziele", set()), ("Italien", {"IT"}), ("Norden & Benelux", {"DK", "SE", "NO", "FI", "IS", "NL", "BE", "LU"}),
    ("Alpen & Osteuropa", {"CH", "AT", "CZ", "PL", "HU", "SK", "SI", "HR", "RO", "BG", "LV", "LT", "EE"}),
    ("Frankreich", {"FR"}), ("Deutschland", {"DE"}), ("Weitere", set()),
]


def _subset(data):
    """Nur die Strecken von/nach LPA, HAM, LBC, HAJ behalten."""
    keys = {C.HOME, C.DEST, C.CAR, *C.ALT_HOME, *C.HOPS}
    out = {k: {} for k in keys}
    inb = {k: {} for k in keys}
    for a, info in data.items():
        for r in info.get("routes", []):
            names = [c.get("name") or c.get("iata") for c in r.get("carriers", [])]
            if a in keys:
                out[a][r["iata"]] = names
            if r["iata"] in keys:
                inb[r["iata"]][a] = names
    for o, d, carrier in C.EXTRA_ROUTES:
        if o in keys:
            out[o].setdefault(d, [carrier])
        if d in keys:
            inb[d].setdefault(o, [carrier])
    rel = keys | {x for k in keys for x in (*out[k], *inb[k])}
    ap = {a: {"n": data[a].get("name", a), "c": data[a].get("city_name", a), "cc": data[a].get("country_code", "")}
          for a in rel if a in data}
    # alle Flughäfen mit Linienflügen (für die Flugsuche): [Code, Stadt, Name, Land]
    fix = {"LBC": "Lübeck"}               # Datensatz zählt Lübeck zu Hamburg
    allap = sorted([a, fix.get(a) or DE_NAME.get(v.get("city_name") or a, v.get("city_name") or a), v.get("name") or a, v.get("country_code") or ""]
                   for a, v in data.items() if v.get("routes") and len(a) == 3)
    return {"v": 4, "fetched": int(time.time()), "out": out, "in": inb, "ap": ap, "all": allap}


def load(store: Path):
    """Netz laden: wöchentlich frisch, sonst Cache, sonst mitgelieferter Stand."""
    p = store / "meta" / "routes.json"
    if p.exists():
        sub = json.loads(p.read_text())
        if sub.get("v") == 4 and {C.CAR, *C.HOPS} <= set(sub["out"]) and time.time() - sub["fetched"] < C.ROUTES_MAX_AGE_D * 86400:
            return sub
    try:
        sub = _subset(get_json(C.ROUTES_URL, timeout=120))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(sub, ensure_ascii=False))
        return sub
    except Exception as e:  # Netz weg → alter Stand
        print(f"[routes] Download fehlgeschlagen: {e}")
        if p.exists():
            return json.loads(p.read_text())
        return json.loads((Path(__file__).parent / "routes_fallback.json").read_text())


def city_of(a, ap):
    if a in METRO:
        return METRO[a]
    c = ap.get(a, {}).get("c", a)
    return DE_NAME.get(c, c)


def region_of(cc, airports, city):
    if set(airports) & CANARY:
        return "Kanaren-Hopping"
    if cc == "MA" or "FNC" in airports or city in ("Mailand", "Rom"):
        return "Besondere Ziele"
    if city == "Basel":
        return "Alpen & Osteuropa"
    for name, ccs in REGIONS:
        if cc in ccs:
            return name
    return "Weitere"


def hops(sub, hs):
    """Flughafen-Paare Stopp-Stadt ⇄ Zweitziel (nur Nonstop laut Netz)."""
    aps = {a for h in hs for a in h["airports"]}
    res = {}
    for s_ in C.HOPS:
        res[s_] = {"to": sorted(a for a in aps if a != s_ and a in sub["in"].get(s_, {})),     # X → Zweitziel
                   "from": sorted(a for a in aps if a != s_ and a in sub["out"].get(s_, {}))}  # Zweitziel → X
    return res


def papa(sub):
    """Papa-Reiter: Stopp-Städte mit Flügen ab und nach Hannover (Auto steht dort), nur Flug. Je Stadt die Flughäfen:
    o1 Hannover → Stadt, o2 Stadt → Gran Canaria, r1 Gran Canaria → Stadt, r2 Stadt → Hannover (leer = Richtung geht nicht)."""
    out, inb, ap, car, dest = sub["out"], sub["in"], sub["ap"], C.CAR, C.DEST
    c = {}
    for a in {*out.get(car, {}), *inb.get(car, {})} - {car, dest, C.HOME, *C.ALT_HOME}:
        c.setdefault(city_of(a, ap), set()).add(a)
    for a in {*out[dest], *inb[dest]} - {car, dest, C.HOME, *C.ALT_HOME}:
        if city_of(a, ap) in c:
            c[city_of(a, ap)].add(a)
    res = []
    for city, aps in sorted(c.items()):
        h = {"o1": sorted(a for a in aps if a in out[car]), "o2": sorted(a for a in aps if a in inb[dest]),
             "r1": sorted(a for a in aps if a in out[dest]), "r2": sorted(a for a in aps if a in inb[car])}
        if not (h["o1"] and h["o2"]):
            h["o1"] = h["o2"] = []
        if not (h["r1"] and h["r2"]):
            h["r1"] = h["r2"] = []
        if h["o1"] or h["r1"]:
            res.append({"n": city, "r": region_of(ap.get(sorted(aps)[0], {}).get("cc", ""), aps, city), **h})
    return res


def papa_pairs(P):
    """Teilstrecken des Papa-Reiters ab/nach Hannover samt Anschluss Gran Canaria."""
    x = {(C.CAR, C.DEST), (C.DEST, C.CAR)}
    for h in P:
        x |= {(C.CAR, a) for a in h["o1"]} | {(a, C.DEST) for a in h["o2"]} | {(C.DEST, a) for a in h["r1"]} | {(a, C.CAR) for a in h["r2"]}
    return x


def hubs(sub):
    """Zwischenstopp-Städte: Flüge von/nach Gran Canaria und Hamburg/Lübeck, plus Zug/Fähre (ground.py)."""
    out, inb, ap = sub["out"], sub["in"], sub["ap"]
    homes = [C.HOME, *C.ALT_HOME]
    skip = {C.DEST, *homes}
    nb = {}
    for a_, b_, *_ in LINKS:
        nb.setdefault(a_, set()).add(b_)
        nb.setdefault(b_, set()).add(a_)
    cities = {}
    for a in set(out[C.DEST]) | set(inb[C.DEST]):
        if a not in skip:
            cities.setdefault(city_of(a, ap), set()).add(a)
    for h in homes:  # Flughäfen, die nur Hamburg/Lübeck anfliegen (auch Städte, die man per Zug/Fähre erreicht)
        for a in set(out[h]) | set(inb[h]):
            c = city_of(a, ap)
            if a not in skip and (c in cities or c in nb):
                cities.setdefault(c, set()).add(a)
    legs = {}
    for city, aps in cities.items():
        aps = sorted(aps)
        legs[city] = {
            "ret_in": [a for a in aps if a in out[C.DEST]],                        # LPA → X
            "ret_out": [[a, h_] for h_ in homes for a in aps if a in inb[h_]],     # X → Heim
            "out_in": [[h_, a] for h_ in homes for a in aps if a in out[h_]],      # Heim → X
            "out_out": [a for a in aps if a in inb[C.DEST]],                       # X → LPA
        }
    near = lambda c: [y for y in nb.get(c, ()) if y in legs]
    home_train = lambda c: HOME_CITY in nb.get(c, ())
    ferry = lambda c: DEST_CITY in nb.get(c, ())
    res = []
    for city, L in legs.items():
        aps = sorted(cities[city])
        r_first = L["ret_in"] and (L["ret_out"] or home_train(city) or any(legs[y]["ret_out"] for y in near(city)))
        r_last = L["ret_out"] and (L["ret_in"] or ferry(city) or any(legs[x]["ret_in"] for x in near(city)))
        o_first = L["out_in"] and (L["out_out"] or ferry(city) or any(legs[y]["out_out"] for y in near(city)))
        o_last = L["out_out"] and (L["out_in"] or home_train(city) or any(legs[x]["out_in"] for x in near(city)))
        h = {"id": city, "name": city, "cc": ap.get(aps[0], {}).get("cc", ""), "airports": aps,
             "ret_in": L["ret_in"] if r_first else [], "ret_out": L["ret_out"] if r_last else [],
             "out_in": L["out_in"] if o_first else [], "out_out": L["out_out"] if o_last else [],
             "train_home": home_train(city), "ferry": ferry(city), "near": sorted(near(city))}
        h["region"] = region_of(h["cc"], aps, city)
        h["ret"] = bool(h["ret_in"] or h["ret_out"])
        h["out"] = bool(h["out_in"] or h["out_out"])
        if h["ret"] or h["out"]:
            h["carriers"] = {f"{o}-{d}": (out.get(o, {}).get(d) or inb.get(d, {}).get(o) or [])
                             for o, d in [(C.DEST, a) for a in h["ret_in"]] + [tuple(x) for x in h["ret_out"]]
                             + [tuple(x) for x in h["out_in"]] + [(a, C.DEST) for a in h["out_out"]]}
            res.append(h)
    order = {n: i for i, (n, _) in enumerate(REGIONS)}
    return sorted(res, key=lambda h: (order[h["region"]], h["name"]))
