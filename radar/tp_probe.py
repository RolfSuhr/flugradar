"""Einmaliger Test: welche Aviasales-Abfrage liefert die meisten Direktflug-Tage? (nur Zählungen, kein Schlüssel im Log)"""
import json, os, time, urllib.parse, urllib.request
from pathlib import Path

T = os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip()
H = "https://api.travelpayouts.com"


def get(path, **q):
    q["token"] = T
    req = urllib.request.Request(f"{H}{path}?{urllib.parse.urlencode(q)}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:200]}
    finally:
        time.sleep(1.1)


def days_direct(path, j, o, d):
    data = j.get("data") if isinstance(j, dict) else None
    out = set()
    if path.endswith("prices_for_dates"):
        out = {x["departure_at"][:10] for x in data or [] if not x.get("transfers")}
    elif path.endswith("calendar"):
        out = {k for k, x in (data or {}).items() if not x.get("transfers")}
    elif path.endswith("month-matrix"):
        out = {x["depart_date"] for x in data or [] if not x.get("number_of_changes")}
    elif path.endswith("direct"):
        out = {x["departure_at"][:10] for x in ((data or {}).get(d) or {}).values()}
    elif path.endswith("cheap"):
        out = {x["departure_at"][:10] for x in ((data or {}).get(d) or {}).values()}
    return sorted(out)


res = {}
for o, d in (("HAM", "LPA"), ("LPA", "HAM"), ("LPA", "DUB")):
    for ym in ("2027-01", "2027-02", "2027-04"):
        tests = {
            "v3 prices_for_dates de": ("/aviasales/v3/prices_for_dates", dict(origin=o, destination=d, departure_at=ym, one_way="true", direct="true", sorting="price", unique="false", limit=1000, currency="eur", market="de")),
            "v3 prices_for_dates": ("/aviasales/v3/prices_for_dates", dict(origin=o, destination=d, departure_at=ym, one_way="true", direct="true", sorting="price", unique="false", limit=1000, currency="eur")),
            "v1 calendar": ("/v1/prices/calendar", dict(origin=o, destination=d, depart_date=ym, calendar_type="departure_date", currency="eur")),
            "v2 month-matrix": ("/v2/prices/month-matrix", dict(origin=o, destination=d, month=f"{ym}-01", one_way="true", currency="eur", show_to_affiliates="false")),
            "v1 direct": ("/v1/prices/direct", dict(origin=o, destination=d, depart_date=ym, currency="eur")),
        }
        for name, (path, q) in tests.items():
            j = get(path, **q)
            ds = days_direct(path, j, o, d) if "error" not in j else []
            res[f"{o}-{d} {ym} | {name}"] = {"tage": len(ds), "beispiel": ds[:4], "fehler": j.get("error"), "keys": list(j.keys())[:5] if isinstance(j, dict) else None,
                                            "probe": json.dumps(j.get("data"), ensure_ascii=False)[:300] if isinstance(j, dict) else None}
p = Path("store/debug"); p.mkdir(parents=True, exist_ok=True)
(p / "tp_probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
for k, v in res.items():
    print(k, "→", v["tage"], "Tage", v["fehler"] or "")
