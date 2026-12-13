"""Amtliche Passagierzahlen Hamburg ⇄ Gran Canaria je Monat (Eurostat avia_par_de) – Nachfrage der Vorjahre."""
import json, time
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
