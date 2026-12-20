"""Google-Preiskalender über SerpApi (Schlüssel: Umgebungsvariable SERPAPI_KEY).
Ein Abruf = Tagesbestpreise einer Strecke (nur Nonstop, einfach, 1 Person) für bis zu 60 Tage.
Kontingent schlau nutzen (Gratis-Tarif: 250 Abrufe/Monat):
- Restkontingent + Erneuerungsdatum live von der Account-Schnittstelle (kostet nichts); gleichmäßig
  auf die Tage bis zur Erneuerung verteilt, je 4-Stunden-Lauf nur dessen Anteil, kleine Reserve bleibt
- Wichtigkeit: Hamburg ⇄ Gran Canaria vor Last Minute, nah vor fern, Schulferien (SH) höher
- Abstand passt sich an: viel Preisbewegung → öfter, ruhig → seltener, Strecke ohne Flüge → viel seltener
- nichts abfragen, was Google selbst wieder liefert oder der Browser-Sammler gerade frisch geholt hat"""
import json, math, os, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from . import config as C

API = "https://serpapi.com"
WIN = 60                     # Tage je Abruf
RESERVE = 5                  # nie verbrauchen (eigene Tests im SerpApi-Spielplatz)
START = 16                   # einmaliger Startschub: alle Hamburg-Fenster + erste Last-Minute-Strecken
BASE = (1, 2, 4, 7)          # Grundabstand in Tagen je Fenster (0–60, 61–120, 121–180, danach)
MAX_RUN = 25                 # Obergrenze je Lauf (auch bei großem Tarif)


class Stop(Exception):
    """Schlüssel ungültig oder Kontingent/Limit erreicht → Lauf beenden."""


def _get(path, key, **q):
    url = f"{API}{path}?{urllib.parse.urlencode({**q, 'api_key': key})}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "flugradar/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = str(json.loads(e.read().decode("utf-8")).get("error") or "")
        except Exception:
            msg = ""
        msg = msg.replace(key, "***")[:160]
        if e.code in (401, 403, 429):
            raise Stop(f"HTTP {e.code} {msg}")
        raise RuntimeError(f"HTTP {e.code} {msg}")


def _account(key):
    """Nur die nötigen Felder (Antwort enthält auch Schlüssel + E-Mail – nie speichern)."""
    j = _get("/account.json", key)
    num = lambda k: int(j.get(k) or 0)
    return {"left": num("total_searches_left"), "month": num("searches_per_month"),
            "renew": j.get("plan_renewal_date") or "", "plan": str(j.get("plan_name") or "")[:40],
            "hour": num("this_hour_searches"), "rate": num("account_rate_limit_per_hour")}


def _calendar(o, d, lo, hi, key):
    """→ {tag: preis} (leer = keine Nonstop-Flüge im Zeitraum)."""
    j = _get("/search.json", key, engine="google_flights_calendar", departure_id=o, arrival_id=d, type=2,
             date_range_start=lo, date_range_end=hi, stops=1, adults=1, currency=C.CUR, hl=C.LANG, gl=C.GL.lower())
    err = str(j.get("error") or "")
    if err:
        if "any results" in err:
            return {}
        raise RuntimeError(err.replace(key, "***")[:160])
    out = {}
    for x in j.get("prices") or []:
        day, p = x.get("outbound_date"), x.get("price")
        if isinstance(day, str) and len(day) == 10 and isinstance(p, (int, float)) and 5 <= p <= 5000:
            out[day] = float(p)
    return out


def _allowance(a, used, today, hour, started):
    """Abrufe für diesen Lauf: Tagesbudget = Rest / Tage bis Erneuerung, anteilig bis Ende dieses 4-h-Fensters."""
    left = a["left"] - RESERVE
    if left <= 0:
        return 0
    if not started:
        return min(left, START, a["rate"] or START)
    try:
        renew = date.fromisoformat(a["renew"][:10])
    except ValueError:
        renew = None
    if not renew or renew <= today:
        renew = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    cap = (left + used) / max(1, (renew - today).days)
    upto = math.floor(cap * min(24, (hour // 4 + 1) * 4) / 24 + 1e-9)
    return max(0, min(left, upto - used, MAX_RUN))


def _tasks(G, big):
    """→ [(von, nach, erster, letzter Vorlauftag, Grundabstand, Gewicht, Fenster-Nr.)]"""
    T = []
    for o, d in ((C.HOME, C.DEST), (C.DEST, C.HOME)):
        for i, lo in enumerate(range(1, C.H_DIRECT + 1, WIN)):
            T.append((o, d, lo, min(lo + WIN - 1, C.H_DIRECT), BASE[min(i, 3)], 3.0 / (1 + 0.4 * i), i))
    for a in C.LM:
        if a != C.HOME:
            T += [(C.DEST, a, 1, C.H_LM, 4, 1.1, 0), (a, C.DEST, 1, C.H_LM, 4, 1.0, 0)]
    if big:                                       # großer Tarif: auch Zwischenstopp-Strecken, niedrigste Priorität
        H = {"ret": C.H_RET, "out": C.H_OUT, "hop": C.H_HOP}
        seen = {(t[0], t[1]) for t in T}
        for kind, os_, ds in G:
            for o in os_:
                for d in ds:
                    if kind in H and o != d and (o, d) not in seen:
                        seen.add((o, d))
                        T += [(o, d, lo, min(lo + WIN - 1, H[kind]), 7, 0.4, i)
                              for i, lo in enumerate(range(1, H[kind] + 1, WIN))]
    return T


def _ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ")


def _plan(T, F, today, now, hol):
    """Dringlichkeit = Gewicht × Alter / Abstand. Alter = ältester geprüfte Tag im Fenster; ist mehr als
    ein Viertel des Fensters noch nie geprüft (neue Tage rücken täglich nach), gilt es als sofort fällig."""
    out = []
    for o, d, lo, hi, iv, w, i in T:
        r = f"{o}-{d}"
        done = F["done"].get(r, {})
        days = [(today + timedelta(days=k)).isoformat() for k in range(lo, hi + 1)]
        ages = [(now - _ts(done[x])).total_seconds() / 86400 for x in days if x in done]
        empty = F["empty"].get(r, 0)
        age = max(ages) if ages and (len(ages) >= 0.75 * len(days) or empty >= 2) else math.inf
        v = F["vol"].get(f"{r}|{i}", 0.2)
        iv *= 1.5 if v < 0.05 else 1.0 if v < 0.25 else 0.75 if v < 0.5 else 0.5   # Preisbewegung
        iv *= 8 if empty >= 4 else 4 if empty >= 2 else 1                          # mehrmals nichts gefunden
        if any(x in hol for x in days):
            w *= 1.25                                                                # Schulferien SH
        due = age / iv
        if due >= 0.5:
            out.append((w * min(due, 10), o, d, days[0], days[-1], i))
    out.sort(reverse=True)
    return out


def run(G, st, rows, ts, today, stats, google_ok=False, hol=()):
    key = os.environ.get("SERPAPI_KEY", "").strip()
    if not key:
        stats["serp"] = {"skip": "kein Schlüssel"}
        return
    if google_ok:
        stats["serp"] = {"skip": "Google liefert wieder direkt"}
        return
    F = st.flags.setdefault("serp", {})
    for k in ("done", "vol", "empty"):
        F.setdefault(k, {})
    lo_day = (today + timedelta(days=1)).isoformat()
    for r in F["done"]:                                       # vergangene Tage vergessen
        F["done"][r] = {d: t for d, t in F["done"][r].items() if d >= lo_day}
    if F.get("used", {}).get("day") != today.isoformat():
        F["used"] = {"day": today.isoformat(), "n": 0}
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    hour = datetime.now(ZoneInfo(C.TZ)).hour
    s = {"calls": 0, "found": 0, "days": 0, "changed": 0, "err": 0, "stopped": ""}
    try:
        a = _account(key)
    except Stop as e:
        stats["serp"] = {**s, "stopped": str(e)}
        return
    except Exception as e:
        stats["serp"] = {**s, "stopped": f"Konto: {type(e).__name__}: {e}"[:160]}
        return
    hol = set(hol)
    T = _tasks(G, a["month"] >= 1000)
    todo = _plan(T, F, today, now, hol)
    allow = _allowance(a, F["used"]["n"], today, hour, F.get("started"))
    s.update(todo=len(todo), allow=allow, left=a["left"], month=a["month"], renew=a["renew"], plan=a["plan"])
    direct = {(C.HOME, C.DEST), (C.DEST, C.HOME)}
    for _, o, d, d0, d1, i in todo[:allow]:
        r = f"{o}-{d}"
        try:
            got = _calendar(o, d, d0, d1, key)
        except Stop as e:
            s["stopped"] = str(e)
            break
        except Exception as e:
            s["err"] += 1
            if s["err"] >= 3:
                s["stopped"] = f"{type(e).__name__}: {e}"[:160]
                break
            continue
        s["calls"] += 1
        F["used"]["n"] += 1
        F["started"] = True
        F["empty"][r] = 0 if got else F["empty"].get(r, 0) + 1
        # Preisbewegung gegenüber dem letzten Kalenderabruf (gleitender Anteil geänderter Tage)
        cmp_ = chg = 0
        for day, p in got.items():
            old = (st.px.get(f"{r}|{day}") or {}).get("s")
            if old and old[1]:
                cmp_ += 1
                chg += abs(old[1][0][0] - p) > max(2.0, 0.02 * p)
        if cmp_ >= 5:
            vk = f"{r}|{i}"
            F["vol"][vk] = round(0.5 * F["vol"].get(vk, 0.2) + 0.5 * chg / cmp_, 3)
        s["changed"] += chg
        done = F["done"].setdefault(r, {})
        k = date.fromisoformat(d0)
        while k.isoformat() <= d1:                                  # ganzes Fenster gilt als geprüft
            done[k.isoformat()] = ts
            k += timedelta(days=1)
        s["found"] += bool(got)
        for day, p in got.items():
            if day < lo_day:
                continue
            st.px.setdefault(f"{r}|{day}", {})["s"] = [ts, [[p, "", "", "", "", 0, ""]]]
            rows.append({"ts": ts, "src": "s", "o": o, "d": d, "day": day, "min": p, "al": "", "n": 1})
            if (o, d) in direct:
                st.add_hist(r, day, today.isoformat(), p)
            s["days"] += 1
    s["left"] = a["left"] - s["calls"]
    stats["serp"] = s
