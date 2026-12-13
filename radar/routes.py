"""Streckennetz: welche Städte haben Nonstop-Flüge mit Gran Canaria UND Hamburg/Lübeck."""
import json, time
from pathlib import Path
from . import config as C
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
    "Palma de Mallorca": "Mallorca", "Ibiza": "Ibiza", "Brussels": "Brüssel",
}
CANARY = {"ACE", "FUE", "TFS", "TFN", "SPC", "VDE", "GMZ"}
REGIONS = [  # Reihenfolge = Anzeige
    ("Irland & UK", {"IE", "GB"}), ("Spanien & Portugal", {"ES", "PT"}), ("Kanaren-Hopping", set()),
    ("Besondere Ziele", set()), ("Italien", {"IT"}), ("Norden & Benelux", {"DK", "SE", "NO", "FI", "IS", "NL", "BE", "LU"}),
    ("Alpen & Osteuropa", {"CH", "AT", "CZ", "PL", "HU", "SK", "SI", "HR", "RO", "BG", "LV", "LT", "EE"}),
    ("Frankreich", {"FR"}), ("Deutschland", {"DE"}), ("Weitere", set()),
]


def _subset(data):
    """Nur die Strecken von/nach LPA, HAM, LBC behalten."""
    keys = {C.HOME, C.DEST, *C.ALT_HOME}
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
    return {"fetched": int(time.time()), "out": out, "in": inb, "ap": ap}


def load(store: Path):
    """Netz laden: wöchentlich frisch, sonst Cache, sonst mitgelieferter Stand."""
    p = store / "meta" / "routes.json"
    if p.exists():
        sub = json.loads(p.read_text())
        if time.time() - sub["fetched"] < C.ROUTES_MAX_AGE_D * 86400:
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


def hubs(sub):
    """Zwischenstopp-Städte mit Hin- und Weiterflug (je Richtung)."""
    out, inb, ap = sub["out"], sub["in"], sub["ap"]
    homes = [C.HOME, *C.ALT_HOME]
    skip = {C.DEST, *homes}
    cities = {}
    for a in set(out[C.DEST]) | set(inb[C.DEST]):
        if a not in skip:
            cities.setdefault(city_of(a, ap), set()).add(a)
    for h in homes:  # Flughäfen derselben Stadt, die nur Hamburg/Lübeck haben
        for a in set(out[h]) | set(inb[h]):
            if a not in skip and city_of(a, ap) in cities:
                cities[city_of(a, ap)].add(a)
    res = []
    for city, aps in cities.items():
        aps = sorted(aps)
        h = {
            "id": city, "name": city, "cc": ap.get(aps[0], {}).get("cc", ""), "airports": aps,
            "ret_in": [a for a in aps if a in out[C.DEST]],                        # LPA → X
            "ret_out": [[a, h_] for h_ in homes for a in aps if a in inb[h_]],     # X → Heim
            "out_in": [[h_, a] for h_ in homes for a in aps if a in out[h_]],      # Heim → X
            "out_out": [a for a in aps if a in inb[C.DEST]],                       # X → LPA
        }
        h["region"] = region_of(h["cc"], aps, city)
        h["ret"] = bool(h["ret_in"] and h["ret_out"])
        h["out"] = bool(h["out_in"] and h["out_out"])
        if h["ret"] or h["out"]:
            h["carriers"] = {f"{o}-{d}": (out.get(o, {}).get(d) or inb.get(d, {}).get(o) or [])
                             for o, d in [(C.DEST, a) for a in h["ret_in"]] + [tuple(x) for x in h["ret_out"]]
                             + [tuple(x) for x in h["out_in"]] + [(a, C.DEST) for a in h["out_out"]]}
            res.append(h)
    order = {n: i for i, (n, _) in enumerate(REGIONS)}
    return sorted(res, key=lambda h: (order[h["region"]], h["name"]))
