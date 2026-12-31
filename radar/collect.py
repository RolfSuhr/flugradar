"""Ein Sammel-Lauf: dringendste Suchen abarbeiten, Ryanair-Kalender holen, alles speichern."""
import argparse, json, time, traceback
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from . import config as C, eurostat, google, holidays, inbox, kiwi, plan, routes, ryanair, serp, tp
from .store import State, append_run, now_iso, read_runs, write_obs


def _google(q, stats, workers, max_sec):
    """Parallel abrufen → [(art, von, nach, tag, flüge, einschätzung)]; bricht ab bei Sperre, Fehlern oder Zeitende."""
    t0, it, busy, out = time.time(), iter(q), {}, []

    def job(item):
        kind, o, d, day = item
        try:
            return item, "ok", *google.fetch(o, d, day), ""
        except google.Blocked as e:
            return item, "blocked", None, None, str(e)
        except Exception as e:
            return item, "fail", None, None, f"{type(e).__name__}: {e}"[:300]

    def stop():
        bad = stats["blocked"] + stats["fail"]
        if stats["ok"] == 0 and stats["blocked"] >= 6:
            return "gesperrt"
        if bad >= 20 and bad > 0.6 * (bad + stats["ok"]):
            return "zu viele Fehler"
        if time.time() - t0 > max_sec:
            return "Zeitdeckel"
        return ""

    with ThreadPoolExecutor(workers) as ex:
        while True:
            reason = stop()
            while not reason and len(busy) < workers * 2:
                item = next(it, None)
                if item is None:
                    break
                busy[ex.submit(job, item)] = item
            if not busy:
                stats["stopped"] = reason
                break
            done, _ = wait(busy, return_when=FIRST_COMPLETED)
            for fut in done:
                busy.pop(fut)
                (kind, o, d, day), status, fl, ins, err = fut.result()
                stats[status] += 1
                if err and len(stats["errors"]) < 8:
                    stats["errors"].append(f"{'+'.join(o)}>{'+'.join(d)} {day}: {err}")
                if status == "ok":
                    out.append((kind, o, d, day, fl, ins))
    return out


def _store(res, st, rows, ts, today, stats, keep_empty=True):
    """Ergebnisse ablegen. keep_empty=False (Quelle gestört): leere Seiten überschreiben keine bekannten Preise."""
    for kind, o, d, day, fl, ins in res:
        stats["found"] = stats.get("found", 0) + bool(fl)
        if not fl and not keep_empty:
            continue
        for a in o:
            for b in d:
                f = [x for x in fl if x["o"] == a and x["d"] == b]
                st.put_google(ts, a, b, day, f)
                rows.append({"ts": ts, "src": "g", "o": a, "d": b, "day": day, "min": f[0]["p"] if f else "",
                             "al": f[0]["al"] if f else "", "n": len(f), "p2": f[1]["p"] if len(f) > 1 else "", "dep": f[0]["dep"] if f else ""})
                if kind == "direct" and f:
                    st.add_hist(f"{a}-{b}", day, today.isoformat(), f[0]["p"])
                    st.add_ladder(f"{a}-{b}", f)
        if ins:  # Googles Preisverlauf nachtragen (Tagesminimum je Abruftag)
            a, b = o[0], d[0]
            st.put_insight(ts, a, b, day, ins)
            if kind == "direct":
                for t, v in ins["hist"]:
                    od = datetime.fromtimestamp(t / 1000, ZoneInfo(C.TZ)).date().isoformat()
                    if od < day:
                        st.add_hist(f"{a}-{b}", day, od, v)
                stats["hist_pts"] = stats.get("hist_pts", 0) + len(ins["hist"])


def _ryanair_legs(hubs, sub):
    """Alle relevanten Strecken, auf denen laut Netz Ryanair fliegt."""
    pairs = {(C.HOME, C.DEST), (C.DEST, C.HOME)}
    for h in hubs:
        pairs |= {(C.DEST, a) for a in h["ret_in"]} | {tuple(x) for x in h["ret_out"]}
        pairs |= {tuple(x) for x in h["out_in"]} | {(a, C.DEST) for a in h["out_out"]}
    car = lambda o, d: sub["out"].get(o, {}).get(d) or sub["in"].get(d, {}).get(o) or []
    return sorted(p for p in pairs if "Ryanair" in car(*p))


def _ryanair(hubs, sub, st, rows, ts, today, stats, max_sec):
    legs = _ryanair_legs(hubs, sub)
    last = today + timedelta(days=C.H_RET)
    months, m = [], today.replace(day=1)
    while m <= last:
        months.append(m)
        m = (m + timedelta(days=32)).replace(day=1)
    res, rs = ryanair.run(legs, months, max_sec=max_sec)
    lo, hi = (today + timedelta(days=1)).isoformat(), last.isoformat()
    for (o, d, day), fare in res.items():
        if lo <= day <= hi:
            st.put_ryanair(ts, o, d, day, fare)
            rows.append({"ts": ts, "src": "r", "o": o, "d": d, "day": day, "min": fare["p"] if fare else "",
                         "al": "FR" if fare else "", "n": 1 if fare else 0, "dep": fare["dep"] if fare else ""})
            if fare and {o, d} == {C.HOME, C.DEST}:
                st.add_hist(f"{o}-{d}", day, today.isoformat(), fare["p"])
    stats["ryanair"] = {**rs, "legs": len(legs), "days": len(res)}


def _debug(store, today):
    """Eine Rohseite sichern, um Googles Datenformat zu prüfen."""
    day = (today + timedelta(days=60)).isoformat()
    fl, ins, inner = google.fetch((C.HOME,), (C.DEST,), day, raw=True)
    p = Path(store) / "debug"
    p.mkdir(parents=True, exist_ok=True)
    (p / "payload.json").write_text(json.dumps(inner, ensure_ascii=False, default=str))
    (p / "flights.json").write_text(json.dumps({"url": google.url((C.HOME,), (C.DEST,), day), "flights": fl},
                                               ensure_ascii=False, indent=1))
    # Ganze Seite + Übersicht aller eingebetteten Datenblöcke (prüfen, wo die Flüge stehen)
    import gzip, re
    from fli.search.client import get_client
    r = get_client().get(google.url((C.HOME,), (C.DEST,), day), impersonate="chrome", allow_redirects=True)
    html = r.text
    (p / "page.html.gz").write_bytes(gzip.compress(html.encode()))
    keys = [(m.group(1), len(m.group(0))) for m in re.finditer(r"AF_initDataCallback\(\{key: '([^']+)'.*?\}\);", html, re.S)]
    hits = {w: html.count(w) for w in ("Condor", "Eurowings", "LPA", "Gran Canaria", "€", "batchexecute", "GetShoppingResults")}
    (p / "page_summary.json").write_text(json.dumps({"status": r.status_code, "final_url": str(r.url), "len": len(html),
                                                     "blocks": keys, "hits": hits}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="store")
    ap.add_argument("--budget", type=int, default=C.BUDGET)
    ap.add_argument("--minutes", type=float, default=C.MAX_MIN)
    ap.add_argument("--workers", type=int, default=C.WORKERS)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--no-ryanair", action="store_true")
    ap.add_argument("--inbox", default="", help="Ordner mit Lieferungen des Browser-Sammlers (in/*.json.gz)")
    ap.add_argument("--only-inbox", action="store_true", help="nur Lieferungen einlesen, nichts abfragen")
    ap.add_argument("--only-kiwi", action="store_true", help="Lieferungen einlesen und nur Kiwi-Teilstrecken nachholen")
    a = ap.parse_args()
    store, t0, ts = Path(a.store), time.time(), now_iso()
    today = datetime.now(ZoneInfo(C.TZ)).date()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    stats = {"ts": ts, "ok": 0, "blocked": 0, "fail": 0, "errors": [], "stopped": ""}
    sub = routes.load(store)
    hubs = routes.hubs(sub)
    st = State(store)
    st.repair_outage(store, "2026-12-16T21:00Z")   # einmalig: Ausfall seit 16.12. – letzte echte Preise zurückholen
    rows = []
    try:
        G = plan.groups(hubs, sub)
        pairs = {(x, y) for _, o, d in G for x in o for y in d if x != y}
        inbox.run(store, a.inbox, st, pairs, rows, today, stats)
        print(f"[inbox] {stats['inbox']}")
        if a.only_inbox:
            stats["mode"] = "inbox"
            return
        if a.only_kiwi:
            stats["mode"] = "kiwi"
            kiwi.legs(st, sorted(plan.sam_groups(G, hubs)[1]), rows, ts, today, stats, routes.papa_pairs(routes.papa(sub)))
            print(f"[kiwi] Teilstrecken {stats.get('kiwi_legs')}")
            return
        q, due = plan.queue(G, st.px, today, now, a.budget)
        stats.update(planned=len(q), due=due, hubs=len(hubs))
        print(f"[plan] {len(q)} Suchen geplant, {due} fällig, {len(hubs)} Zwischenstopp-Städte")
        # Probe zuerst: liefern 8 Direktflug-Tage kaum Flüge, ist die Quelle gestört → nichts überschreiben, Lauf beenden
        probe = [x for x in q if x[0] == "direct"][:8] or q[:8]
        res = _google(probe, stats, a.workers, a.minutes * 60)
        if sum(1 for r in res if r[4]) < 2:      # leer oder gesperrt – egal warum: nicht weiter anfragen
            stats.update(outage=True, stopped="Quelle liefert keine Flüge (Probe)")
            _store(res, st, rows, ts, today, stats, keep_empty=False)
        else:
            _store(res, st, rows, ts, today, stats)
            res = _google([x for x in q if x not in probe], stats, a.workers, a.minutes * 60 - (time.time() - t0))
            healthy = not (len(res) >= 30 and sum(1 for r in res if r[4]) < 0.15 * len(res))
            stats["outage"] = not healthy
            _store(res, st, rows, ts, today, stats, keep_empty=healthy)
        print(f"[google] ok={stats['ok']} mit Flügen={stats.get('found', 0)} leer/gesperrt={stats['blocked']} "
              f"fehler={stats['fail']} {stats['stopped']}")
        # Ryanair höchstens einmal je ~20 h (schont die Quelle; bei Sperre einfach aussetzen)
        recent = [r for r in read_runs(store, 12) if (r.get("ryanair") or {}).get("calls")
                  and r["ts"] >= (now - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%MZ")]
        if not a.no_ryanair and not recent:
            _ryanair(hubs, sub, st, rows, ts, today, stats, max_sec=360)
            print(f"[ryanair] {stats['ryanair']}")
        # Aviasales (offizielle Schnittstelle, braucht Schlüssel) – Ersatz, solange Google nichts liefert
        tp.run(G, st, sub.get("ap", {}), rows, ts, today, stats)
        print(f"[aviasales] {stats.get('tp')}")
        # Google-Preiskalender über SerpApi (Kontingent gleichmäßig verteilt, wichtigste Zeitfenster zuerst)
        sh = set()
        for h in holidays.load(store, today):
            if h.get("reg") == "DE-SH" and h.get("type") == "school":
                d0 = date.fromisoformat(h["from"])
                while d0.isoformat() <= h["to"]:
                    sh.add(d0.isoformat())
                    d0 += timedelta(days=1)
        serp.run(G, st, rows, ts, today, stats, google_ok=stats.get("outage") is False, hol=sh)
        print(f"[serpapi] {stats.get('serp')}")
        # Kiwi.com: unabhängiger Reisebüro-Preis Hamburg ⇄ Gran Canaria (nur Vergleich, alle 12 Std.)
        try:
            kiwi.run(st, rows, ts, today, stats)
        except Exception as e:
            stats["kiwi"] = {"stopped": f"{type(e).__name__}: {e}"[:160]}
        print(f"[kiwi] {stats.get('kiwi')}")
        try:                                                     # Teilstrecken der Zwischenstopps, Papa-Reiter (Hannover, Koffer, Umsteigen)
            kiwi.legs(st, sorted(plan.sam_groups(G, hubs)[1]), rows, ts, today, stats, routes.papa_pairs(routes.papa(sub)))
        except Exception as e:
            stats["kiwi_legs"] = {"stopped": f"{type(e).__name__}: {e}"[:160]}
        print(f"[kiwi] Teilstrecken {stats.get('kiwi_legs')}")
        if a.debug:
            _debug(store, today)
    except Exception:
        stats["errors"].append(traceback.format_exc()[-800:])
        print(traceback.format_exc())
    finally:
        st.save(today.isoformat())
        write_obs(store, ts, rows)
        holidays.load(store, today)
        eurostat.load(store)
        eurostat.load_routes(store)
        stats["secs"] = round(time.time() - t0)
        stats["rows"] = len(rows)
        append_run(store, stats)
        print(json.dumps(stats, ensure_ascii=False)[:2000])


if __name__ == "__main__":
    main()
