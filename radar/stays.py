"""Unterkünfte je Stopp-Stadt über Google Hotels (Booking.com, Hostelworld, Expedia … in einem).
- Hostel: nur Zimmer mit eigenem Bad und höchstens 6 Personen (aus den Zimmernamen geprüft)
- Hotel: Doppelzimmer ohne Gemeinschaftsbad · Ferienwohnung: Google-Ferienunterkünfte (kein Airbnb)
- Pro Stadt alle 3 Tage: Suche → Zimmer prüfen → Preiskalender (~8 Monate) der besten Häuser
- Tagespreis eines Zimmers = Kalenderpreis des Hauses × Zimmerfaktor (gemessen, Median über mehrere Läufe)"""
import argparse, gzip, json, re, statistics, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from . import routes, rooms

QUERY = {"Mallorca": "Palma de Mallorca", "Madeira": "Funchal", "Jerez": "Jerez de la Frontera", "Bergen": "Bergen Norwegen",
         "Luxemburg": "Luxemburg Stadt", "Gran Canaria": "Las Palmas de Gran Canaria"}
EXTRA = ["Gran Canaria"]          # zusätzlich zu den Stopp-Städten
EVERY = 3                          # Tage bis zur Auffrischung
CAL = 240                          # Kalendertage
KEEP = 4                           # Häuser je Art mit Kalender
CHECK = {"h": 20, "o": 10}         # Häuser, deren Zimmer geprüft werden
HOTEL_F = 1.6                      # Hotel: Doppelzimmer höchstens 1,6 × Hauspreis (sonst eher Hostel)
MIN_RATING = 3.5
PROBE = [21, 40, 60, 90, 130]      # Stichtag der Zimmerprüfung, wechselt alle EVERY Tage
_HOSTELISH = re.compile(r"hostel|backpacker|youth|jugendherberge|herberge|albergu|\bdorm|capsule|kapsel|pod\b", re.I)
_local = threading.local()


def _gh():
    from google_hotels import GoogleHotels
    if not hasattr(_local, "gh"):
        _local.gh = GoogleHotels(currency="EUR", language="de", country="de")
    return _local.gh


def _total(x):
    v = x.get("totalRate") if isinstance(x, dict) else None
    return v if isinstance(v, (int, float)) and v > 0 else None


def _cal(token, adults, nights):
    """Preiskalender → [Starttag, [Preis pro Nacht oder None …]]"""
    days = _gh().price_calendar(token, days=CAL, nights=nights, adults=adults)
    span = lambda d: (date.fromisoformat(d["checkOutDate"]) - date.fromisoformat(d["checkInDate"])).days
    pts = {d["checkInDate"]: _total(d) / nights for d in days if _total(d) and span(d) == nights}
    if pts:   # Ausreißer (anderer Zimmertyp, Fehlpreis) raus: unter 40 % oder über 400 % des Medians
        med = statistics.median(pts.values())
        pts = {k: v for k, v in pts.items() if 0.4 * med <= v <= 4 * med}
    if not pts:
        return None
    s, e = min(pts), max(pts)
    n = (date.fromisoformat(e) - date.fromisoformat(s)).days + 1
    return [s, [round(pts[(date.fromisoformat(s) + timedelta(i)).isoformat()], 1)
                if (date.fromisoformat(s) + timedelta(i)).isoformat() in pts else None for i in range(n)]]


def _options(full, ok, rej):
    """Zimmer, die passen → [{nm, cap, dorm, p}] (günstigster Tarif je Zimmerart); abgelehnte Namen in rej"""
    best = {}
    for src in full.get("bookingSources") or []:
        for r in src.get("rooms") or []:
            nm = (r.get("name") or "").strip()
            ps = [_total(x) for x in r.get("rates") or [] if _total(x)]
            if not nm or not ps:
                continue
            if not ok(nm):
                rej.add(nm)
                continue
            bath, cap, dorm, _ = rooms.parse(nm)
            k = (cap or 2, dorm)
            if k not in best or min(ps) < best[k]["p"]:
                best[k] = {"nm": nm, "cap": cap or 2, "dorm": dorm, "p": min(ps)}
    return list(best.values())


def _hotel_ok(nm):
    bath, cap, dorm, only = rooms.parse(nm)
    return not dorm and bath is not False and not only and (cap or 2) <= 4


def _merge(new, old):
    """Zimmerfaktor glätten: Median der letzten 5 Messungen je Zimmerart; nicht mehr gesehene Zimmer 30 Tage behalten."""
    today = date.today().isoformat()
    old = {(o["cap"], o["dorm"]): o for o in old or []}
    out = []
    for o in new:
        k = (o["cap"], o["dorm"]); fh = (old.pop(k, {}).get("fh") or []) + [o["f"]]
        out.append({**o, "fh": fh[-5:], "f": round(statistics.median(fh[-5:]), 3), "seen": today})
    out += [o for o in old.values() if (date.fromisoformat(today) - date.fromisoformat(o.get("seen", today))).days <= 30]
    return out


def _kind(city, q, probe, kind, prev, skip=frozenset()):
    """Eine Art (h = Hostel, o = Hotel) einer Stadt → Häuser mit passenden Zimmern, Faktor und Kalender.
    skip: Häuser, die schon als Hostel gefunden wurden (nicht doppelt als Hotel)"""
    gh, adults = _gh(), (1 if kind == "h" else 2)
    args = dict(check_in=probe, nights=1, adults=adults, sort_by="lowest_price", max_results=20)
    hs = (gh.search(f"Hostels in {q}", hotel_types=["hostels"], **args) if kind == "h"
          else gh.search(f"Hotels in {q}", property_mode="hotels", **args))
    hs = [h for h in hs if h.get("propertyToken") and _total(h) and (h.get("overallRating") or 5) >= MIN_RATING
          and (kind == "h" or not _HOSTELISH.search(h.get("name") or "")) and h["propertyToken"] not in skip]
    seen = {h["propertyToken"] for h in hs}
    old = {p["t"]: p for p in prev or []}
    found, checked, rej = [], 0, set()
    for h in hs[:CHECK[kind]]:
        if len(found) >= KEEP + 2:
            break
        checked += 1
        try:
            full = gh.hotel(h["propertyToken"], check_in=probe, nights=1, adults=adults)
        except Exception:
            continue
        opts = _options(full, rooms.fits if kind == "h" else _hotel_ok, rej)
        base = _total(h)
        for o in opts:
            o["f"] = round(o["p"] / base, 3)
        if kind == "o":
            opts = [o for o in opts if o["f"] <= HOTEL_F]
        if not opts:
            continue
        found.append({"n": h["name"], "t": h["propertyToken"], "r": h.get("overallRating"), "rc": h.get("reviewsCount"),
                      "cls": h.get("hotelClass"), "p0": base, "opt": _merge(opts, old.get(h["propertyToken"], {}).get("opt")),
                      "pmin": min(o["p"] for o in opts)})
    found.sort(key=lambda p: p["pmin"])
    out = []
    for p in found[:KEEP]:
        try:
            p["cal"] = _cal(p["t"], adults, 1)
        except Exception:
            p["cal"] = None
        if p["cal"]:
            out.append(p)
    return out, {"checked": checked, "fit": len(found), "rej": sorted(rej)[:40]}, seen


def _apts(q, probe):
    hs = _gh().search(q, check_in=probe, nights=2, adults=2, property_mode="vacation_rentals", min_bathrooms=1,
                      sort_by="lowest_price", max_results=20)
    shared = lambda h: rooms.parse(f"{h.get('name') or ''} {h.get('listedBy') or ''}")[0] is False
    hs = [h for h in hs if h.get("propertyToken") and _total(h) and (h.get("overallRating") or 5) >= MIN_RATING
          and not shared(h) and (h.get("sleeps") or 2) <= 8]
    out = []
    for h in hs[:KEEP + 2]:
        if len(out) >= KEEP:
            break
        try:
            cal = _cal(h["propertyToken"], 2, 2)
        except Exception:
            cal = None
        if cal:
            out.append({"n": h["name"], "t": h["propertyToken"], "r": h.get("overallRating"), "sl": h.get("sleeps"),
                        "br": h.get("bedrooms"), "by": h.get("listedBy"), "p0": _total(h) / 2, "cal": cal})
    return out


def city(name, prev):
    q, t0 = QUERY.get(name, name), time.time()
    probe = (date.today() + timedelta(PROBE[(date.today().toordinal() // EVERY) % len(PROBE)])).isoformat()
    rec = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "q": q, "probe": probe}
    errs, hostels = [], set()
    for k in ("h", "o"):
        try:
            rec[k], rec["chk_" + k], seen = _kind(name, q, probe, k, (prev or {}).get(k), hostels)
            hostels |= seen if k == "h" else set()
        except Exception as e:
            errs.append(f"{k}: {type(e).__name__}: {e}"[:200]); rec[k] = (prev or {}).get(k, [])
    try:
        rec["a"] = _apts(q, probe)
    except Exception as e:
        errs.append(f"a: {type(e).__name__}: {e}"[:200]); rec["a"] = (prev or {}).get("a", [])
    rec["secs"] = round(time.time() - t0, 1)
    if errs:
        rec["err"] = errs
    return rec


def load(store):
    p = Path(store) / "state" / "stays.json.gz"
    try:
        return json.loads(gzip.decompress(p.read_bytes()))
    except Exception:
        return {"v": 1, "c": {}}


def save(store, S):
    p = Path(store) / "state" / "stays.json.gz"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.compress(json.dumps(S, ensure_ascii=False, separators=(",", ":")).encode(), 9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="store"); ap.add_argument("--cities", type=int, default=10)
    ap.add_argument("--workers", type=int, default=2); ap.add_argument("--only", default="")
    a = ap.parse_args()
    S = load(a.store)
    names = [h["name"] for h in routes.hubs(routes.load(Path(a.store)))] + EXTRA
    if a.only:
        todo = [n for n in a.only.split(",") if n in names]
    else:
        age = lambda n: S["c"].get(n, {}).get("ts", "2000-01-01T00:00Z")
        due = [n for n in names if (datetime.now(timezone.utc) - datetime.strptime(age(n), "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc))
               > timedelta(days=EVERY, hours=-2)]
        todo = sorted(due, key=age)[:a.cities]
    ok = bad = streak = 0
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(city, n, S["c"].get(n)): n for n in todo}
        for f in as_completed(futs):
            n = futs[f]
            try:
                rec = f.result()
            except Exception as e:
                rec = {"err": [f"{type(e).__name__}: {e}"[:200]]}
            got = sum(len(rec.get(k) or []) for k in "hoa")
            if rec.get("err") and not got:
                bad += 1; streak += 1
                print(f"[stays] {n}: Fehler {rec['err'][:2]}")
                if streak >= 3:
                    print("[stays] 3 Städte in Folge ohne Ergebnis – Abbruch für diesen Lauf")
                    for g in futs:
                        g.cancel()
                    break
                continue
            streak = 0; ok += 1; S["c"][n] = rec
            print(f"[stays] {n}: Hostel {len(rec['h'])} ({rec.get('chk_h', {}).get('fit', 0)}/{rec.get('chk_h', {}).get('checked', 0)} passend), "
                  f"Hotel {len(rec['o'])}, FeWo {len(rec['a'])} · {rec.get('secs')} s" + (f" · {rec['err']}" if rec.get("err") else ""))
    S["run"] = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "ok": ok, "bad": bad, "todo": len(todo)}
    save(a.store, S)
    print(f"[stays] fertig: {ok} Städte ok, {bad} ohne Ergebnis, {len(S['c'])} Städte im Bestand")


if __name__ == "__main__":
    main()
