"""Google Flights: eine Suchseite je (Abflughäfen, Zielflughäfen, Tag), nur Nonstop."""
from fli.models import (Airport, FlightSearchFilters, FlightSegment, MaxStops, PassengerInfo,
                        SeatType, SortBy, TripType)
from fli.search._decoders import parse_flight_row
from fli.search._tfs import build_tfs, fetch_payload, page_url
from fli.search.client import get_client
from . import config as C


class Blocked(Exception):
    """Seite ohne Daten (Bot-Check, Drosselung, Formatwechsel)."""


def _ap(code):
    return getattr(Airport, code)


def _code(x):
    return (getattr(x, "name", None) or str(x)).removeprefix("_")


def filters(o, d, day):
    seg = FlightSegment(departure_airport=[[_ap(a), 0] for a in o],
                        arrival_airport=[[_ap(a), 0] for a in d], travel_date=day)
    return FlightSearchFilters(trip_type=TripType.ONE_WAY, passenger_info=PassengerInfo(adults=1),
                               flight_segments=[seg], stops=MaxStops.NON_STOP,
                               seat_type=SeatType.ECONOMY, sort_by=SortBy.CHEAPEST)


def url(o, d, day):
    """Direktlink zur identischen Suche (auch für die Webseite)."""
    return page_url(build_tfs(filters(o, d, day)), C.CUR, C.LANG, C.GL)


def _insights(inner):
    """Googles Preis-Einschätzung inkl. Preisverlauf der letzten ~60 Tage (nur Einzelstrecken sinnvoll)."""
    try:
        x = inner[5]
        if not (isinstance(x, list) and len(x) > 10):
            return None
        num = lambda v: v[1] if isinstance(v, list) and len(v) > 1 and isinstance(v[1], (int, float)) else None
        pts = x[10][0] if isinstance(x[10], list) and x[10] and isinstance(x[10][0], list) else []
        hist = [[int(t), float(v)] for t, v in pts if isinstance(t, (int, float)) and isinstance(v, (int, float))]
        return {"lvl": x[0] if isinstance(x[0], int) else None, "v": [num(x[i]) for i in range(1, 6)], "hist": hist}
    except Exception:
        return None


def fetch(o, d, day, raw=False):
    """→ (Nonstop-Flüge [{o,d,p,al,an,fn,dep,arr,dur,cur}], Einschätzung|None); leere Liste = kein Flug."""
    inner = fetch_payload(get_client(), url(o, d, day))
    if inner is None:
        raise Blocked("Seite ohne ds:1-Daten")
    rows = []
    for i in (2, 3):
        blk = inner[i] if len(inner) > i else None
        if isinstance(blk, list) and blk and isinstance(blk[0], list):
            rows += blk[0]
    best = {}
    for row in rows:
        try:
            f = parse_flight_row(row)
        except Exception:
            continue
        if len(f.legs) != 1 or not f.price:
            continue
        L = f.legs[0]
        oo, dd = _code(L.departure_airport), _code(L.arrival_airport)
        if oo not in o or dd not in d or L.departure_datetime.strftime("%Y-%m-%d") != day:
            continue
        al = _code(L.airline)
        fl = {"o": oo, "d": dd, "p": round(float(f.price), 2), "al": al,
              "an": f.primary_airline_name or "", "fn": f"{al}{L.flight_number}",
              "dep": L.departure_datetime.strftime("%H:%M"), "arr": L.arrival_datetime.strftime("%H:%M"),
              "dur": int(L.duration or f.duration or 0), "cur": f.currency or C.CUR}
        k = (oo, dd, fl["fn"], fl["dep"])
        if k not in best or fl["p"] < best[k]["p"]:
            best[k] = fl
    out = sorted(best.values(), key=lambda x: x["p"])
    ins = _insights(inner) if len(o) == 1 and len(d) == 1 else None
    return (out, ins, inner) if raw else (out, ins)
