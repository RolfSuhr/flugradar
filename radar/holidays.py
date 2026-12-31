"""Schul- und Feiertage (OpenHolidays API, wöchentlich; sonst hinterlegte SH-Termine)."""
import json, time
from datetime import date, timedelta
from pathlib import Path
from . import config as C
from .net import get_json

API = "https://openholidaysapi.org/{kind}"
# Rückfall: Schulferien Schleswig-Holstein (Landesverordnung)
FALLBACK = [
    ("DE-SH", "Weihnachtsferien", "2026-12-21", "2027-01-06"), ("DE-SH", "Osterferien", "2027-03-30", "2027-04-10"),
    ("DE-SH", "Sommerferien", "2027-07-03", "2027-08-14"), ("DE-SH", "Herbstferien", "2027-10-11", "2027-10-23"),
    ("DE-SH", "Weihnachtsferien", "2027-12-23", "2028-01-08"), ("DE-SH", "Osterferien", "2028-04-03", "2028-04-15"),
    ("DE-SH", "Sommerferien", "2028-06-24", "2028-08-04"),
]


def _name(x):
    for n in x.get("name", []):
        if n.get("language") == "DE":
            return n.get("text")
    return (x.get("name") or [{}])[0].get("text", "Ferien")


def _fetch(today):
    frm, to = (today - timedelta(days=30)).isoformat(), (today + timedelta(days=420)).isoformat()
    out = []
    for reg in C.HOLIDAY_REGIONS:
        rows = get_json(API.format(kind="SchoolHolidays"), timeout=30, params={
            "countryIsoCode": "DE", "subdivisionCode": reg, "languageIsoCode": "DE", "validFrom": frm, "validTo": to})
        best = {}
        for r in sorted(rows, key=lambda r: (r["startDate"], r["endDate"])):
            if r.get("groups"):          # Sonderregeln (z. B. Inseln) überspringen
                continue
            # Dubletten (Inseln: Sommer endet / Herbst beginnt eine Woche früher) → spätester Termin = Festland
            best[(_name(r), r["endDate"][:4])] = r
        out += [{"reg": reg, "name": _name(r), "from": r["startDate"], "to": r["endDate"], "type": "school"}
                for r in best.values()]
    rows = get_json(API.format(kind="PublicHolidays"), timeout=30, params={
        "countryIsoCode": "DE", "subdivisionCode": "DE-SH", "languageIsoCode": "DE", "validFrom": frm, "validTo": to})
    out += [{"reg": "DE", "name": _name(r), "from": r["startDate"], "to": r["endDate"], "type": "public"} for r in rows]
    return out


def load(store: Path, today: date):
    p = Path(store) / "meta" / "holidays.json"
    if p.exists():
        h = json.loads(p.read_text())
        if h.get("v") == 3 and time.time() - h["fetched"] < 7 * 86400:
            return h["items"]
    try:
        items = _fetch(today)
        if not any(i["reg"] == "DE-SH" for i in items):
            raise ValueError("keine SH-Ferien geliefert")
        # Abgelaufene Ferien behalten: Das Modell lernt aus alten Abflügen und muss wissen, dass sie in den Ferien lagen
        alt = json.loads(p.read_text())["items"] if p.exists() else []
        neu = {(i["reg"], i["name"], i["from"][:7]) for i in items}
        ab = (today - timedelta(days=30)).isoformat()
        items += [i for i in alt if i["to"] < ab and (i["reg"], i["name"], i["from"][:7]) not in neu]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"v": 3, "fetched": int(time.time()), "items": items}, ensure_ascii=False))
        return items
    except Exception as e:
        print(f"[holidays] {e}")
        if p.exists():
            return json.loads(p.read_text())["items"]
        return [{"reg": r, "name": n, "from": a, "to": b, "type": "school"} for r, n, a, b in FALLBACK]
