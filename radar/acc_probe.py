"""Test 2: Zimmertypen von Hostels (eigenes Bad, Bettenzahl) und Kalenderlänge."""
import argparse, json, time, traceback
from datetime import date, timedelta
from pathlib import Path
from google_hotels import GoogleHotels


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--store", default="store"); a = ap.parse_args()
    out, d = {}, (date.today() + timedelta(days=45)).isoformat()
    with GoogleHotels(currency="EUR", language="de", country="de") as gh:
        for city in ("Valencia", "London", "Dublin"):
            t = time.time()
            try:
                hs = gh.search(f"Hostels in {city}", check_in=d, nights=1, adults=1, hotel_types=["hostels"],
                               sort_by="lowest_price", max_results=8)
                res = []
                for h in hs[:4]:
                    try:
                        full = gh.hotel(h["propertyToken"], check_in=d, nights=1, adults=1)
                        rooms = sorted({(r.get("name"), min([x.get("ratePerNight") or 9e9 for x in r.get("rates") or []] or [9e9]))
                                        for o in full.get("bookingSources") or [] for r in o.get("rooms") or []}, key=lambda x: x[1])
                        res.append({"n": h["name"], "p": h.get("ratePerNight"), "rooms": rooms[:25],
                                    "src": [o.get("source") for o in full.get("bookingSources") or []][:8]})
                    except Exception as e:
                        res.append({"n": h["name"], "err": f"{type(e).__name__}: {e}"})
                cal = gh.price_calendar(hs[0]["propertyToken"], days=330, nights=1, adults=1)
                out[city] = {"ok": True, "hostels": res, "cal_n": len(cal), "cal_last": cal[-1]["checkInDate"] if cal else None}
            except Exception as e:
                out[city] = {"ok": False, "err": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-500:]}
            out[city]["secs"] = round(time.time() - t, 1)
    p = Path(a.store) / "debug"; p.mkdir(parents=True, exist_ok=True)
    (p / "acc_probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print({k: (v.get("ok"), v.get("secs"), v.get("cal_n"), v.get("err")) for k, v in out.items()})


if __name__ == "__main__":
    main()
