"""Test: Unterkunftspreise über Google Hotels (Hostels mit Zimmertypen, Hotels, Ferienwohnungen, Kalender)."""
import argparse, json, time, traceback
from datetime import date, timedelta
from pathlib import Path
from google_hotels import GoogleHotels


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--store", default="store"); a = ap.parse_args()
    out, d = {}, (date.today() + timedelta(days=45)).isoformat()
    with GoogleHotels(currency="EUR", language="de", country="de") as gh:
        def run(name, fn):
            t = time.time()
            try:
                out[name] = {"ok": True, "res": fn()}
            except Exception as e:
                out[name] = {"ok": False, "err": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-600:]}
            out[name]["secs"] = round(time.time() - t, 1)
        keep = lambda hs, n=6: [{k: h.get(k) for k in ("name", "ratePerNight", "totalRate", "overallRating", "hotelClass",
                                                      "propertyToken", "type", "address")} |
                                {"rooms": [[o.get("source"), [(r.get("name"), [x.get("ratePerNight") for x in r.get("rates") or []][:2])
                                                               for r in (o.get("rooms") or [])][:8]] for o in (h.get("bookingSources") or [])][:4]}
                                for h in hs[:n]]
        run("hostels", lambda: keep(gh.search("Hostels in Valencia", check_in=d, nights=1, adults=1, hotel_types=["hostels"],
                                              sort_by="lowest_price", max_results=10, with_offers=True)))
        run("hotels", lambda: keep(gh.search("Hotels in Valencia", check_in=d, nights=1, adults=2, property_mode="hotels",
                                             min_rating=4.0, sort_by="lowest_price", max_results=10)))
        run("rentals", lambda: keep(gh.search("Valencia", check_in=d, nights=1, adults=2, property_mode="vacation_rentals",
                                              min_bathrooms=1, sort_by="lowest_price", max_results=10)))
        tok = (out.get("hostels", {}).get("res") or [{}])[0].get("propertyToken")
        if tok:
            run("calendar", lambda: (lambda c: {"n": len(c), "sample": c[:5]})(gh.price_calendar(tok, days=180, nights=1, adults=1)))
        run("city_report", lambda: (lambda r: {k: r.get(k) for k in ("pricesByHotelClass", "months")} if r else None)(
            gh.city_report("Valencia", nights=1)))
    p = Path(a.store) / "debug"; p.mkdir(parents=True, exist_ok=True)
    (p / "acc_probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print({k: (v.get("ok"), v.get("secs"), v.get("err")) for k, v in out.items()})


if __name__ == "__main__":
    main()
