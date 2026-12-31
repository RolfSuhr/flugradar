"""Google-Preiskalender über SerpApi (Schlüssel: Umgebungsvariable SERPAPI_KEY).
Ein Abruf = Tagesbestpreise einer Strecke (nur Nonstop, einfach, 1 Person) für bis zu 60 Tage.
Kontingent bis zum letzten Abruf nutzen (Gratis-Tarif: 250 Abrufe/Monat):
- Restkontingent + Erneuerungsdatum live von der Account-Schnittstelle (kostet nichts); Rest
  bis zur Erneuerung gleichmäßig nach Zeit verteilt (ausgefallene GitHub-Läufe holt der nächste nach) – der letzte Tag nimmt alles
- Wichtigkeit wie beim Radar: 1 Hamburg ⇄ Gran Canaria, 2 Zwischenstopps + Multistopp, 3 Last Minute; nah vor fern
- Abstand passt sich an: viel Preisbewegung → öfter, ruhig → seltener, Strecke ohne Flüge → viel seltener
- nichts abfragen, was Google selbst wieder liefert oder der Browser-Sammler gerade frisch geholt hat"""
import json, math, os, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from . import config as C

API = "https://serpapi.com"
WIN = 60                     # Tage je Abruf
RESERVE = 0                  # nichts zurückhalten – Ziel: Kontingent bis zur Erneuerung aufbrauchen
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


def _allowance(a, F, today, now):
    """Abrufe für diesen Lauf: Rest gleichmäßig über die Zeit bis zur Erneuerung – je Lauf der Anteil der Stunden
    seit dem letzten Lauf (fällt ein GitHub-Lauf aus, holt der nächste ihn nach; Läufe kurz hintereinander kosten
    nichts extra). Am letzten Tag vor der Erneuerung alles, was übrig ist."""
    left = a["left"] - RESERVE
    room = a["rate"] - a["hour"] if a["rate"] else left          # Stundenlimit des Kontos
    if left <= 0 or room <= 0:
        return 0
    if not F.get("started"):
        return min(left, START, room)
    try:
        renew = date.fromisoformat(a["renew"][:10])
    except ValueError:
        renew = None
    if not renew or renew <= today:
        renew = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    days = (datetime.combine(renew, datetime.min.time()) - now).total_seconds() / 86400
    last, F["paced"] = F.get("paced"), now.strftime("%Y-%m-%dT%H:%MZ")
    if days <= 1.0:                                              # letzter Tag: alles
        return min(left, room)
    gap = min(24.0, (now - _ts(last)).total_seconds() / 3600) if last else 4.0
    want = left / days * gap / 24 + F.get("carry", 0.0)
    F["carry"] = round(want - math.floor(want), 3)
    return min(math.floor(want), left, room, MAX_RUN)

def _tasks(G, big=True):
    """→ [(von, nach, erster, letzter Vorlauftag, Grundabstand, Gewicht, Fenster-Nr.)]
    Gewichte nach der Reihenfolge des Radars: 1 Direkt (3.0 …), 2 Zwischenstopps + Multistopp (0.9), 3 Last Minute (0.6)."""
    T = []
    for o, d in ((C.HOME, C.DEST), (C.DEST, C.HOME)):
        for i, lo in enumerate(range(1, C.H_DIRECT + 1, WIN)):
            T.append((o, d, lo, min(lo + WIN - 1, C.H_DIRECT), BASE[min(i, 3)], 3.0 / (1 + 0.4 * i), i))
    for a in C.LM:
        if a != C.HOME:
            T += [(C.DEST, a, 1, C.H_LM, 4, 0.6, 0), (a, C.DEST, 1, C.H_LM, 4, 0.6, 0)]
    if big:                                       # Zwischenstopp- und Multistopp-Strecken: füllen den Rest des Kontingents
        H = {"ret": C.H_RET, "out": C.H_OUT, "hop": C.H_HOP}
        seen = {(t[0], t[1]) for t in T}
        for kind, os_, ds in G:
            for o in os_:
                for d in ds:
                    if kind in H and o != d and (o, d) not in seen:
                        seen.add((o, d))
                        T += [(o, d, lo, min(lo + WIN - 1, H[kind]), 7, 0.9 / (1 + 0.3 * i), i)
                              for i, lo in enumerate(range(1, H[kind] + 1, WIN))]
    return T


def _ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ")


def _deals(T, today, px):
    """Zwischenstopp-Strecken, deren günstigste Kombination Hamburg ⇄ Stopp ⇄ Gran Canaria am billigsten ist, zuerst (Faktor 0,5–2)."""
    days, best = [(today + timedelta(days=k)).isoformat() for k in range(1, 61)], {}
    for o, d in {(t[0], t[1]) for t in T}:
        ps = [v[1][0][0] for x in days for k, v in (px.get(f"{o}-{d}|{x}") or {}).items() if k in "gsbak" and v and v[1]]
        if ps:
            best[(o, d)] = min(ps)
    tot = {}
    for o, d in {(t[0], t[1]) for t in T}:
        for a, x, b in ((o, d, C.DEST if o == C.HOME else C.HOME), (C.DEST if d == C.HOME else C.HOME, o, d)):
            if {a, b} == {C.HOME, C.DEST} and x not in (C.HOME, C.DEST) and (a, x) in best and (x, b) in best:
                tot[(o, d)] = min(tot.get((o, d), 1e9), best[(a, x)] + best[(x, b)])
    if not tot:
        return {}
    med = sorted(tot.values())[len(tot) // 2]
    return {k: max(0.5, min(2.0, med / v)) for k, v in tot.items()}


def _plan(T, F, today, now, hol, px=None):
    """Dringlichkeit = Gewicht × Alter / Abstand. Alter = ältester geprüfte Tag im Fenster; ist mehr als
    ein Viertel des Fensters noch nie geprüft (neue Tage rücken täglich nach), gilt es als sofort fällig."""
    out, deal = [], _deals(T, today, px or {})
    for o, d, lo, hi, iv, w, i in T:
        r = f"{o}-{d}"
        done = F["done"].get(r, {})
        days = [(today + timedelta(days=k)).isoformat() for k in range(lo, hi + 1)]
        def last(x):                                   # SerpApi selbst oder frische Google-Seite/Kalender (Sammler)
            t = [done[x]] if x in done else []
            e = (px or {}).get(f"{r}|{x}") or {}
            t += [v[0] for k, v in e.items() if k in ("g", "s", "b") and v and (k == "g" or v[1])]
            return max(t) if t else None
        ages = [(now - _ts(t)).total_seconds() / 86400 for x in days if (t := last(x))]
        empty = F["empty"].get(r, 0)
        age = max(ages) if ages and (len(ages) >= 0.75 * len(days) or empty >= 2) else math.inf
        v = F["vol"].get(f"{r}|{i}", 0.2)
        iv *= 1.5 if v < 0.05 else 1.0 if v < 0.25 else 0.75 if v < 0.5 else 0.5   # Preisbewegung
        iv = 1.0 if i == 0 and {o, d} == {C.HOME, C.DEST} else max(iv, 1.0)        # Direktstrecke, nächste 60 Tage: genau täglich (Lerndaten ohne Lücken)
        w *= deal.get((o, d), 1.0)
        iv *= 8 if empty >= 4 else 4 if empty >= 2 else 1                          # mehrmals nichts gefunden
        if any(x in hol for x in days):
            w *= 1.25                                                                # Schulferien SH
        due = age / iv
        if due >= 0.5:
            out.append((w * min(due, 10), o, d, days[0], days[-1], i))
    lm = {(C.DEST, a) for a in C.LM} | {(a, C.DEST) for a in C.LM}
    pr = lambda x: 1 if {x[1], x[2]} == {C.HOME, C.DEST} else 3 if (x[1], x[2]) in lm else 2
    out.sort(key=lambda x: (pr(x), -x[0]))                         # streng: 1 Direkt, 2 Zwischenstopps/Multistopp, 3 Rest
    return out


def run(G, st, rows, ts, today, stats, google_ok=False, hol=()):
    key = os.environ.get("SERPAPI_KEY", "").strip()
    if not key:
        stats["serp"] = {"skip": "kein Schlüssel"}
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
    F.pop("seen", None)
    T = _tasks(G)
    todo = _plan(T, F, today, now, hol, st.px)
    allow = _allowance(a, F, today, now)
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
        if (o, d) in direct:                                        # geprüft, kein Direktflug
            rows += [{"ts": ts, "src": "s", "o": o, "d": d, "day": x, "min": "", "al": "", "n": 0} for x in done
                     if d0 <= x <= d1 and x not in got and x >= lo_day]
    s["left"] = a["left"] - s["calls"]
    stats["serp"] = s
