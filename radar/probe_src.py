"""Test: öffentliche Preisquellen ohne Anmeldung (einmaliger Diagnoselauf)."""
import json, time, urllib.request, urllib.error
from pathlib import Path

TESTS = {
    "aviasales_calendar": "https://min-prices.aviasales.ru/calendar_preload?origin=HAM&destination=LPA&depart_date=2027-02-05&one_way=true&currency=eur",
    "aviasales_calendar_ret": "https://min-prices.aviasales.ru/calendar_preload?origin=LPA&destination=HAM&depart_date=2027-02-19&one_way=true&currency=eur",
    "aviasales_calendar_stop": "https://min-prices.aviasales.ru/calendar_preload?origin=LPA&destination=DUB&depart_date=2027-03-10&one_way=true&currency=eur",
}


def main():
    out = {}
    for k, url in TESTS.items():
        t = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "flugradar/1.0 (+https://github.com/RolfSuhr/flugradar)",
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
                out[k] = {"status": r.status, "secs": round(time.time() - t, 1), "len": len(body), "head": body[:1500]}
                try:
                    j = json.loads(body)
                    bp = j.get("best_prices") or []
                    out[k]["best_prices"] = len(bp)
                    out[k]["dates"] = sorted({x.get("depart_date") for x in bp})[:3] + ["…"] + sorted({x.get("depart_date") for x in bp})[-3:]
                    out[k]["direct"] = sum(1 for x in bp if x.get("number_of_changes") == 0)
                    out[k]["sample"] = bp[:3]
                    out[k]["keys"] = list(j.keys())
                except Exception as e:
                    out[k]["json_err"] = str(e)
        except urllib.error.HTTPError as e:
            out[k] = {"status": e.code, "body": e.read().decode("utf-8", "replace")[:500]}
        except Exception as e:
            out[k] = {"err": f"{type(e).__name__}: {e}"}
    p = Path("store/debug"); p.mkdir(parents=True, exist_ok=True)
    (p / "sources.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: {x: v.get(x) for x in ("status", "best_prices", "direct", "err")} for k, v in out.items()}))


if __name__ == "__main__":
    main()
