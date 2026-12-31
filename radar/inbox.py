"""Lieferungen des Browser-Sammlers (Chrome-Erweiterung) einlesen – Branch `inbox`, Ordner in/.
Übernommen wird nur Geprüftes: bekannte Strecke, einfach, 1 Person, EUR, plausibler Preis, Kalender nur Nonstop.
Quelle 'b'. Frisch erfasste Kalendertage zählen für SerpApi als geprüft (spart Kontingent)."""
import gzip, json, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from . import config as C

AP, DAY, HM = re.compile(r"^[A-Z]{3}$"), re.compile(r"^\d{4}-\d{2}-\d{2}$"), re.compile(r"^\d{2}:\d{2}$")
AL, FN = re.compile(r"^[A-Z0-9]{2}$"), re.compile(r"^[A-Z0-9]{2}\d{1,5}[A-Z]?$")
KEEP_DEBUG = 10


def _route_ok(o, d, pairs):
    """Bekannte Strecke – oder jede andere, die du selbst in Google Flights angesehen hast (Flugsuche)."""
    return (o, d) in pairs or (isinstance(o, str) and isinstance(d, str) and AP.match(o) and AP.match(d) and o != d)


def _num(x, lo, hi):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and lo <= x <= hi


def _ok_ctx(x):
    """Suche passt zum Radar: einfach, 1 Erwachsener, Euro."""
    return x.get("trip") == 2 and x.get("pax") == [1, 0, 0, 0] and x.get("cur") == "EUR"


def _ts(at, now):
    try:
        t = datetime.strptime(str(at)[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return now.strftime("%Y-%m-%dT%H:%MZ")
    if t < now - timedelta(days=7):
        return None                                   # zu alt (z. B. liegengebliebene Lieferung) → verwerfen
    return min(t, now).strftime("%Y-%m-%dT%H:%MZ")


def _flight(f):
    """[von, nach, preis, airline, flugnr, ab, an, dauer, name] → Radar-Format oder None."""
    if not (isinstance(f, list) and len(f) >= 9):
        return None
    o, d, p, al, fn, dep, arr, dur, an = f[:9]
    if not (isinstance(o, str) and AP.match(o) and isinstance(d, str) and AP.match(d) and _num(p, 5, 5000)
            and isinstance(al, str) and AL.match(al) and isinstance(fn, str) and FN.match(fn)
            and isinstance(dep, str) and HM.match(dep) and isinstance(arr, str) and HM.match(arr)
            and _num(dur, 20, 1500)):
        return None
    return o, d, [round(float(p), 2), al, fn, dep, arr, int(dur), str(an or "")[:40]]


def _insight(x):
    if not isinstance(x, dict):
        return None
    v = x.get("v")
    h = x.get("hist") or []
    if not (isinstance(v, list) and len(v) == 5 and all(y is None or _num(y, 1, 9999) for y in v)):
        return None
    hist = [[int(t), float(p)] for t, p in h[:500] if _num(t, 1.5e12, 2.2e12) and _num(p, 5, 5000)] \
        if isinstance(h, list) and all(isinstance(z, list) and len(z) == 2 for z in h[:500]) else []
    lvl = x.get("lvl")
    return {"lvl": lvl if isinstance(lvl, int) and 0 <= lvl <= 5 else None, "v": v, "hist": hist}


def _debug(store, name, dbg):
    p = Path(store) / "debug" / "browser"
    p.mkdir(parents=True, exist_ok=True)
    for i, x in enumerate(dbg[:5]):
        if isinstance(x, dict):
            (p / f"{name}-{i}.json").write_text(json.dumps({k: str(x.get(k) or "")[:300000]
                                                            for k in ("m", "url", "href", "body", "text")},
                                                           ensure_ascii=False))
    for old in sorted(p.glob("*.json"), key=lambda q: q.stat().st_mtime)[:-KEEP_DEBUG]:
        old.unlink()


def _diag(store, ts, d):
    """Tempo und Bremsereignisse des Sammlers [Zeit ms, Art 1/2/3, Tempo davor je s, Seiten und Sek. im Abschnitt]."""
    keep = {k: d[k] for k in ("ver", "rate", "ceil", "n", "ok", "secs") if isinstance(d.get(k), (int, float, str)) and not isinstance(d.get(k), bool)}
    brk = [x[:5] for x in (d.get("brk") or [])[:200]
           if isinstance(x, list) and len(x) >= 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in x[:5])]
    p = Path(store) / "meta" / "sammler_diag.jsonl"
    lines = p.read_text().splitlines()[-1999:] if p.exists() else []
    lines.append(json.dumps({"ts": ts, **keep, "brk": brk}, separators=(",", ":")))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n")


def run(store, inbox, st, pairs, rows, today, stats):
    """Neue Lieferungen übernehmen → stats['inbox']."""
    files = sorted((Path(inbox) / "in").glob("*.json.gz")) if inbox else []
    seen = st.flags.setdefault("inbox", {})
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for k in [k for k, t in seen.items() if t < (now - timedelta(days=90)).strftime("%Y-%m-%d")]:
        del seen[k]                                   # Branch behält Lieferungen nur 30 Tage
    s = {"files": 0, "cal": 0, "fl": 0, "pg": 0, "ins": 0, "bad": 0, "test": 0}
    lo, hi = (today + timedelta(days=1)).isoformat(), (today + timedelta(days=366)).isoformat()
    direct = {(C.HOME, C.DEST), (C.DEST, C.HOME)}
    sdone = st.flags.setdefault("serp", {}).setdefault("done", {})
    for f in files:
        if f.name in seen:
            continue
        seen[f.name] = now.strftime("%Y-%m-%d")
        s["files"] += 1
        try:
            j = json.loads(gzip.decompress(f.read_bytes()).decode("utf-8"))
            assert isinstance(j, dict) and j.get("v") == 1
        except Exception:
            s["bad"] += 1
            continue
        if j.get("test"):
            s["test"] += 1
            continue
        ts = _ts(j.get("at"), now)
        if not ts:
            s["bad"] += 1
            continue
        od = datetime.strptime(ts, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc).astimezone(ZoneInfo(C.TZ)).date().isoformat()
        if isinstance(j.get("dbg"), list) and j["dbg"]:
            _debug(store, f.name.split(".")[0], j["dbg"])
        if isinstance(j.get("diag"), dict):                    # Sammler-Messwerte (Tempo, Bremsungen) für die Auswertung
            _diag(store, ts, j["diag"])
        # Kalender: Tagesbestpreis (nur Nonstop-Suchen)
        for c in j.get("cal") or []:
            if not (isinstance(c, dict) and _ok_ctx(c) and c.get("stops") == 1 and _route_ok(c.get("o"), c.get("d"), pairs)):
                s["bad"] += 1
                continue
            o, d = c["o"], c["d"]
            for x in c.get("days") or []:
                if not (isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and DAY.match(x[0])
                        and lo <= x[0] <= hi and _num(x[1], 5, 5000)):
                    continue
                day, p = x[0], round(float(x[1]), 2)
                e = st.px.setdefault(f"{o}-{d}|{day}", {})
                old = e.get("b")
                if old and old[0] > ts:
                    continue
                if old and old[1] and old[1][0][1] and abs(old[1][0][0] - p) <= 1:
                    e["b"] = [ts, old[1]]                         # gleicher Preis: Flugdetails behalten
                else:
                    e["b"] = [ts, [[p, "", "", "", "", 0, ""]]]
                rows.append({"ts": ts, "src": "b", "o": o, "d": d, "day": day, "min": p, "al": "", "n": 1})
                if (o, d) in direct:
                    st.add_hist(f"{o}-{d}", day, od, p)
                dd = sdone.setdefault(f"{o}-{d}", {})
                dd[day] = max(dd.get(day, ""), ts)
                s["cal"] += 1
        # Suchergebnisse eines Tages: Nonstop-Flüge mit Airline + Zeiten (+ Googles Preis-Einschätzung)
        for x in j.get("fl") or []:
            if not (isinstance(x, dict) and _ok_ctx(x) and isinstance(x.get("day"), str) and DAY.match(x["day"])
                    and lo <= x["day"] <= hi):
                s["bad"] += 1
                continue
            day, by = x["day"], {}
            for g in x.get("f") or []:
                r = _flight(g)
                if r and _route_ok(r[0], r[1], pairs):
                    by.setdefault((r[0], r[1]), {})[(r[2][2], r[2][3])] = r[2]
            for (o, d), m in by.items():
                fl = sorted(m.values(), key=lambda y: y[0])[:8]
                e = st.px.setdefault(f"{o}-{d}|{day}", {})
                if e.get("b") and e["b"][0] > ts:
                    continue
                e["b"] = [ts, fl]
                rows.append({"ts": ts, "src": "b", "o": o, "d": d, "day": day, "min": fl[0][0], "al": fl[0][1], "n": len(fl)})
                if (o, d) in direct:
                    st.add_hist(f"{o}-{d}", day, od, fl[0][0])
                    st.add_ladder(f"{o}-{d}", [{"p": y[0], "al": y[1]} for y in fl])
                s["fl"] += 1
            _ins(st, x.get("ins"), day, ts, pairs, direct, s)
        # Suchseiten, die der Sammler selbst geladen hat (ohne Tab, wie Quelle g): jede gesuchte Strecke zählt –
        # ohne Flug in der Liste heißt „kein Nonstop-Flug an diesem Tag“
        for x in j.get("pg") or []:
            o_, d_ = x.get("o") if isinstance(x, dict) else None, x.get("d") if isinstance(x, dict) else None
            if not (isinstance(o_, list) and isinstance(d_, list) and 0 < len(o_) <= 7 and 0 < len(d_) <= 7
                    and all(isinstance(a, str) and AP.match(a) for a in o_ + d_)
                    and isinstance(x.get("day"), str) and DAY.match(x["day"]) and lo <= x["day"] <= hi
                    and isinstance(x.get("f"), list)):
                s["bad"] += 1
                continue
            day, by = x["day"], {}
            for g in x["f"]:
                r = _flight(g)
                if r and r[0] in o_ and r[1] in d_:
                    by.setdefault((r[0], r[1]), {})[(r[2][2], r[2][3])] = r[2]
            for o in o_:
                for d in d_:
                    if o == d or not _route_ok(o, d, pairs):
                        continue
                    fl = sorted(by.get((o, d), {}).values(), key=lambda y: y[0])[:8]
                    if not fl and (o, d) not in pairs:       # „kein Flug“ nur für Strecken, die der Radar braucht
                        continue
                    e = st.px.setdefault(f"{o}-{d}|{day}", {})
                    if e.get("g") and e["g"][0] > ts:
                        continue
                    st.put_google(ts, o, d, day, [{"p": y[0], "al": y[1], "fn": y[2], "dep": y[3], "arr": y[4],
                                                   "dur": y[5], "an": y[6]} for y in fl])
                    rows.append({"ts": ts, "src": "g", "o": o, "d": d, "day": day, "min": fl[0][0] if fl else "",
                                 "al": fl[0][1] if fl else "", "n": len(fl), "p2": fl[1][0] if len(fl) > 1 else "", "dep": fl[0][3] if fl else ""})
                    if (o, d) in direct:
                        if fl:
                            st.add_hist(f"{o}-{d}", day, od, fl[0][0])
                            st.add_ladder(f"{o}-{d}", [{"p": y[0], "al": y[1]} for y in fl])
                        dd = sdone.setdefault(f"{o}-{d}", {})
                        dd[day] = max(dd.get(day, ""), ts)
                    s["pg"] += 1
            _ins(st, x.get("ins"), day, ts, pairs, direct, s)
    stats["inbox"] = s
    return s


def _ins(st, raw, day, ts, pairs, direct, s):
    """Googles Preis-Einschätzung (nur Suchen mit genau einer Strecke) übernehmen."""
    r = raw if isinstance(raw, dict) else {}
    ins, io, idd = _insight(raw), r.get("o"), r.get("d")
    if ins and _route_ok(io, idd, pairs):
        st.put_insight(ts, io, idd, day, ins)
        if (io, idd) in direct:
            for t, v in ins["hist"]:
                hd = datetime.fromtimestamp(t / 1000, ZoneInfo(C.TZ)).date().isoformat()
                if hd < day:
                    st.add_hist(f"{io}-{idd}", day, hd, v)
        s["ins"] += 1
