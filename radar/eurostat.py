"""Amtliche Luftverkehrsstatistik (Eurostat, Streckendaten avia_par_*), monatlich neu, ohne Schlüssel:
- Fluggäste Hamburg ⇄ Gran Canaria je Monat (Nachfrage der Vorjahre)
- Fluggäste, angebotene Sitze und Flüge je Monat für alle Direktstrecken nach Gran Canaria → Auslastung"""
import itertools, json, time
from pathlib import Path
from .net import get_json

URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/avia_par_de"
PAIR = "DE_EDDH_ES_GCLP"        # Hamburg – Gran Canaria


def _fetch():
    q = (f"?format=JSON&lang=EN&freq=M&unit=PAS&tra_meas=PAS_CRD_DEP&tra_meas=PAS_CRD_ARR"
         f"&airp_pr={PAIR}&sinceTimePeriod=2018-01")
    j = get_json(URL + q, timeout=60)
    ids, size, dims, val = j["id"], j["size"], j["dimension"], j["value"]
    stride = [1] * len(size)
    for i in range(len(size) - 2, -1, -1):
        stride[i] = stride[i + 1] * size[i + 1]
    pos = {d: dims[d]["category"]["index"] for d in ids}
    out = {}
    for meas in ("PAS_CRD_DEP", "PAS_CRD_ARR"):
        if meas not in pos["tra_meas"]:
            continue
        for t, ti in pos["time"].items():
            idx = sum(stride[i] * (pos[d][meas] if d == "tra_meas" else ti if d == "time" else 0)
                      for i, d in enumerate(ids))
            v = val.get(str(idx))
            if v is not None:
                out.setdefault(t, {})["dep" if meas.endswith("DEP") else "arr"] = int(v)
    return out


def load(store: Path):
    """Monatlich neu laden; bei Fehler alter Stand oder nichts."""
    p = Path(store) / "meta" / "eurostat.json"
    old = json.loads(p.read_text()) if p.exists() else None
    if old and time.time() - old["fetched"] < 30 * 86400:
        return old["months"]
    try:
        months = _fetch()
        if months:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"fetched": int(time.time()), "months": months}))
            print(f"[eurostat] {len(months)} Monate")
            return months
    except Exception as e:
        print(f"[eurostat] {type(e).__name__}: {str(e)[:200]}")
    return old["months"] if old else {}


# ---------------- Auslastung: Fluggäste ÷ angebotene Sitze je Strecke und Monat ----------------
BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ICAO = {"HAM": "EDDH", "LBC": "EDHL", "HAJ": "EDDV", "BER": "EDDB", "DUS": "EDDL", "CPH": "EKCH", "BLL": "EKBI"}
REP = {"avia_par_de": ("DE", ("HAM", "LBC", "HAJ", "BER", "DUS")), "avia_par_dk": ("DK", ("CPH", "BLL"))}
MEAS = {"PAS": ("PAS_BRD_DEP", "PAS_BRD_ARR", "PAS_CRD_DEP", "PAS_CRD_ARR"), "SEAT": ("ST_PAS_DEP", "ST_PAS_ARR"),
        "FLIGHT": ("CAF_PAS_DEP", "CAF_PAS_ARR")}


def _cells(j):
    """JSON-stat → ({dimension: code}, wert) für jede belegte Zelle."""
    ids, size, dims, val = j["id"], j["size"], j["dimension"], j.get("value") or {}
    if isinstance(val, list):
        val = {str(i): x for i, x in enumerate(val) if x is not None}
    stride = [1] * len(size)
    for i in range(len(size) - 2, -1, -1):
        stride[i] = stride[i + 1] * size[i + 1]
    cats = []
    for d in ids:
        ix = dims[d]["category"]["index"]
        cats.append(list(ix.items()) if isinstance(ix, dict) else [(c, i) for i, c in enumerate(ix)])
    for combo in itertools.product(*cats):
        v = val.get(str(sum(st * p for st, (_, p) in zip(stride, combo))))
        if v is not None:
            yield dict(zip(ids, (c for c, _ in combo))), v


def _routes():
    """→ {"HAM-LPA": {"2024-12": {"p": an Bord, "c": befördert, "s": Sitze, "f": Flüge}}, "LPA-HAM": …}"""
    out, err = {}, 0
    for ds, (cc, aps) in REP.items():
        for a in aps:
            pr = f"{cc}_{ICAO[a]}_ES_GCLP"
            for unit, meas in MEAS.items():
                q = (f"?format=JSON&lang=EN&freq=M&unit={unit}&airp_pr={pr}&sinceTimePeriod=2018-01"
                     + "".join(f"&tra_meas={m}" for m in meas))
                try:
                    j = get_json(BASE + ds + q, timeout=60)
                except Exception as e:                      # Strecke/Kennzahl gibt es nicht (z. B. kleiner Flughafen)
                    err += 1
                    print(f"[eurostat] {a} {unit}: {type(e).__name__}: {str(e)[:100]}")
                    continue
                for c, v in _cells(j):
                    m, t = c.get("tra_meas", ""), c.get("time")
                    if not t:
                        continue
                    k = "s" if m.startswith("ST_") else "f" if m.startswith("CAF") else "p" if "BRD" in m else "c"
                    out.setdefault(f"{a}-LPA" if m.endswith("DEP") else f"LPA-{a}", {}).setdefault(t, {})[k] = int(v)
    return out, err


def load_routes(store: Path):
    """Monatlich neu laden → {strecke: {monat: [fluggäste, sitze, flüge]}} (nur Monate mit Sitzen)."""
    p = Path(store) / "meta" / "eurostat_routes.json"
    old = json.loads(p.read_text()) if p.exists() else None
    if not old or time.time() - old["fetched"] >= 30 * 86400:
        try:
            r, err = _routes()
            if r:
                old = {"fetched": int(time.time()), "routes": r}
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(old))
                last = max((t for v in r.values() for t in v), default="–")
                print(f"[eurostat] Auslastung: {len(r)} Strecken, bis {last}, {err} Abfragen ohne Daten")
        except Exception as e:
            print(f"[eurostat] Auslastung: {type(e).__name__}: {str(e)[:200]}")
    out = {}
    for rt, ms in ((old or {}).get("routes") or {}).items():
        for t, x in ms.items():
            pas = x.get("p") or x.get("c")
            if x.get("s") and pas:
                out.setdefault(rt, {})[t] = [pas, x["s"], x.get("f")]
    return out

