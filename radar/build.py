"""Webseite bauen: aktuelle Preise, Prognose, Zwischenstopps, Datenstand → _site/."""
import argparse, csv, gzip, json, shutil, statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from . import stays, config as C, diary, eurostat, ground, holidays, plan, predict, routes, kiwi
from .store import State, read_runs

AL = {  # Anzeigenamen (Google/fli-Namen teils veraltet, z. B. DI = Marabu)
    "DE": "Condor", "EW": "Eurowings", "DI": "Marabu", "FR": "Ryanair", "RK": "Ryanair UK", "EI": "Aer Lingus",
    "NT": "Binter", "VY": "Vueling", "IB": "Iberia", "I2": "Iberia Express", "UX": "Air Europa", "TP": "TAP",
    "U2": "easyJet", "EC": "easyJet", "DS": "easyJet", "W6": "Wizz Air", "W4": "Wizz Air", "HV": "Transavia",
    "TO": "Transavia", "X3": "TUIfly", "OR": "TUI fly NL", "TB": "TUI fly BE", "BA": "British Airways",
    "LS": "Jet2", "SK": "SAS", "DY": "Norwegian", "D8": "Norwegian", "AY": "Finnair", "KL": "KLM",
    "AF": "Air France", "LH": "Lufthansa", "4Y": "Discover", "OS": "Austrian", "LX": "Swiss", "WK": "Edelweiss",
    "LG": "Luxair", "SN": "Brussels Airlines", "NO": "Neos", "BT": "airBaltic", "QS": "Smartwings",
    "AZ": "ITA Airways", "V7": "Volotea", "PM": "Canaryfly", "XQ": "SunExpress", "WF": "Widerøe",
    "XC": "Corendon", "XR": "Corendon", "CD": "Corendon", "BY": "TUI Airways", "RC": "Atlantic Airways", "SR": "Sundair", "W9": "Wizz Air", "2W": "World2Fly", "EN": "Air Dolomiti", "VL": "Lufthansa City", "2L": "Helvetic",
}


KIWI_AFTER = 3        # Tage: erst wenn alle anderen Quellen älter sind, zählt der Kiwi-Preis


def _merged(e, now=None, after=KIWI_AFTER):
    """Neueste Quelle je Strecke+Tag – Google (g), Aviasales (a), Google-Kalender über SerpApi (s),
    Browser-Sammler (b) – plus neuere Ryanair-Tagespreise → (flüge, zeitstempel, quelle).
    Kalenderpreise ohne Flugdetails übernehmen Airline/Zeiten aus einer anderen Quelle mit gleichem Preis."""
    tg, gl, src = None, [], "g"
    for k in ("g", "a", "s", "b"):
        x = e.get(k)
        if x and (k == "g" or x[1]) and (tg is None or x[0] > tg):
            tg, gl, src = x[0], x[1], k
    fl = [list(x) for x in (gl or [])]
    if fl and not fl[0][1]:
        for k in ("b", "a", "g"):
            m = next((f for f in ((e.get(k) or [None, []])[1] or []) if f[1] and abs(f[0] - fl[0][0]) <= 1), None)
            if k != src and m:
                fl[0] = [fl[0][0], *m[1:]]
                break
    r = e.get("r")
    if r and (tg is None or r[0] > tg or not any(x[1] == "FR" for x in fl)):
        fl = [x for x in fl if x[1] != "FR"]
        if r[1]:
            p, dep, arr, fn = r[1]
            fl.append([p, "FR", fn or "FR", dep, arr, 0, "Ryanair"])
    ts = max(t for t in (tg, r[0] if r else None) if t) if (tg or r) else None
    k = e.get("k")
    if now and k and k[1] and (tg is None or (k[0] > tg and _age_h(tg, now) > after * 24)):
        p = k[1][0][0]                                         # Lückenfüller Kiwi: eigene Flugdetails (Strecken ab Hannover), sonst vom alten Fund, wenn der Preis passt
        own = [list(x) for x in k[1]] if k[1][0][1] else None
        m = min((f for f in fl if f[1] and abs(f[0] - p) <= max(8, 0.1 * p)), key=lambda f: abs(f[0] - p), default=None)
        fr = [x for x in fl if x[1] == "FR" and r and r[1] and _age_h(r[0], now) <= after * 24]
        if fr and fr[0][0] <= p + 2:
            fl, src = fr, "g"
        else:
            fl, src = (own or [[p, *(m[1:] if m else ["", "", "", "", 0, ""])]]) + [x for x in fr if x is not m], "k"
        ts = max(k[0], ts or "")
    fl.sort(key=lambda x: x[0])
    return fl, ts, src


def _age_h(ts, now):
    return round((now - datetime.strptime(ts, "%Y-%m-%dT%H:%MZ")).total_seconds() / 3600, 1)


def _med(xs):
    xs = [x for x in xs if x]
    return statistics.median(xs) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="store")
    ap.add_argument("--out", default="_site")
    a = ap.parse_args()
    store, out = Path(a.store), Path(a.out)
    (out / "data" / "hist").mkdir(parents=True, exist_ok=True)
    today = datetime.now(ZoneInfo(C.TZ)).date()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sub = routes.load(store)
    hubs = routes.hubs(sub)
    st = State(store)
    hall = holidays.load(store, today)
    hol = [h for h in hall if h["to"] >= today.isoformat()]
    hdays = predict.holiday_days(hall)                   # auch vergangene Ferien – sonst lernt das Modell Weihnachten als normale Woche
    direct = [f"{C.HOME}-{C.DEST}", f"{C.DEST}-{C.HOME}"]
    dhist = {r: st.hist.get(r, {}) for r in direct}
    curve = predict.fit(dhist, hdays)
    # Googles „typischer Preis“ bleibt aus den Modellen draußen: gespeichert ist nur der heutige Stand (Wissen aus der Zukunft für
    # vergangene Tage), und er bringt nichts (Skill 0,232 mit und ohne)
    typ = {}
    tab = predict.train(dhist, typ, hdays)
    lowm = predict.train_low(dhist, typ, hdays)          # „binnen 14 Tagen noch günstiger?“ (Regression)
    btl = predict.backtest_low(dhist, typ, hdays)         # Rückblick wie im echten Leben (nur damals bekanntes Wissen)
    bt = predict.backtest(dhist, typ, hdays) if predict.up_ok(btl) else None
    wroh = predict._wait_rows(dhist, today)
    wrec = predict.wait_record(dhist, today, roh=wroh)    # Warte-Bilanz: Preis 14 Tage vor Abflug gegenüber früher
    wwo, wmin = {}, min((d for e, _ in wroh.values() for d in e), default=None)

    def bilanz(r, d0):                                    # je Abflugwoche eigene Bilanz, sobald es dieselbe Jahreszeit schon einmal gab
        k = d0 - timedelta(days=d0.weekday() - 3) if wmin and (d0 - date.fromisoformat(wmin)).days > 300 else None
        if k not in wwo:
            wwo[k] = predict.wait_record(dhist, today, k, wroh) if k else wrec
        return predict.wait_fuer(wwo[k][r], d0) if r in wwo[k] else None
    later = predict.wait_later(dhist, today)
    sh = [h for h in holidays.load(store, today) if h.get("reg") == "DE-SH" and h.get("type") == "school"]   # Ferienstrom (Familie: SH)
    lms = predict.lastminute_stats(dhist, today, f"{C.HOME}-{C.DEST}", sh)

    # Aktuelle Preise je Strecke und Tag
    cur, names = {}, {}
    lmp, lm_end = kiwi.lm_pairs(), (today + timedelta(days=C.H_LM)).isoformat()
    for key, e in st.px.items():
        route, day = key.split("|")
        if day <= today.isoformat():
            continue
        lm = tuple(route.split("-")) in lmp and day <= lm_end          # Last Minute: Kiwi schon nach 1 Tag
        fl, ts, src = _merged(e, None if route in direct else now, 1 if lm else KIWI_AFTER)   # Direktstrecke: Kiwi nur als Vergleich
        if ts is None:
            continue
        for x in fl:
            names.setdefault(x[1], AL.get(x[1]) or x[6] or x[1])
        cur.setdefault(route, {})[day] = [fl[0][0] if fl else None, _age_h(ts, now), [x[:6] for x in fl], src]

    # Preisstufen: gespeicherte + alle aktuell sichtbaren Preise je Airline
    lad = {r: {al: dict(v) for al, v in st.ladder.get(r, {}).items()} for r in direct}
    for r in direct:
        for day, (p, age, fl, _) in cur.get(r, {}).items():
            for x in fl:
                k = str(int(round(x[0])))
                lad[r].setdefault(x[1], {})[k] = lad[r].setdefault(x[1], {}).get(k, 0) + 1
    # Direktflüge mit Ampel
    D = {}
    for r in direct:
        days = cur.get(r, {})
        D[r] = {}
        for day, (p, age, fl, src) in sorted(days.items()):
            adv = None
            gi = (st.px.get(f"{r}|{day}") or {}).get("i")
            gi = gi[1:] if gi and gi[2] == p else None   # nur gültig, wenn zum aktuellen Preis
            if p:
                d0 = date.fromisoformat(day)
                nb = _med([days.get((d0 + timedelta(days=k)).isoformat(), [None])[0] for k in range(-10, 11) if k])
                ser = dhist[r].get(day, {})
                fc = predict.forecast(tab, predict.feature_key(r, day, today, p, ser, typ, hdays))
                # nur mit Zeit zum Warten (das Modell ist für > 14 Tage vor Abflug getestet)
                lf = predict.low_forecast(lowm, r, day, today, p, ser, typ, hdays, dhist[r]) if (d0 - today).days > 14 else None
                cf = predict.confidence_low(lf, btl) if predict.low_ok(btl) else None
                if fc:
                    # „noch günstiger“ kommt jetzt aus dem besseren Modell (kurz vor Abflug keine Aussage)
                    fc["lower"], fc["save"] = (lf["p"], predict.exp_saving(lf, btl)) if lf else (None, None)
                    if not cf and predict.up_ok(btl):
                        cf = predict.confidence(fc, bt)
                        cf = cf if cf and cf["k"] == "up" else None
                    fc["cf"] = cf
                elif lf:
                    fc = {"deps": 0, "lower": lf["p"], "save": predict.exp_saving(lf, btl), "cf": cf}
                adv = predict.advise(day, today, p, ser, curve, nb, hdays, gi, fc, lf, btl, lms.get(r),
                                     predict.flow(r == f"{C.HOME}-{C.DEST}", day, sh), bilanz(r, d0))
                adv["next"] = _next_step(lad[r], fl)
                adv["yoy"] = _yoy(dhist[r], d0, today)
            e = st.px.get(f"{r}|{day}") or {}
            kw = [((e.get(k) or [None, None])[1] or [[None]])[0][0] for k in ("k", "kz")]
            D[r][day] = [p, age, fl[:6], adv, gi, src, kw + [max((e[k][0] for k in ("k", "kz") if e.get(k)), default=None)]
                         if any(kw) else None]

    lern = _lernstand(store, today, dhist, wrec, btl, [d for e, _ in wroh.values() for d in e])
    dia = diary.load(store)                       # Prognose-Tagebuch: heutigen Rat notieren, fällige Räte prüfen
    diary.note(dia, today, D)
    diary.check(dia, dhist, today)
    diary.save(store, dia)

    # Zwischenstopp-Strecken (nur das Nötigste)
    legs = {r: {day: [v[0], v[1], [x[:6] for x in v[2][:4]], v[3]] for day, v in days.items()}   # bis 4 Flüge mit Dauer (Flugsuche)
            for r, days in cur.items() if r not in direct}
    GR = plan.groups(hubs, sub)
    SG, need = plan.sam_groups(GR, hubs)
    papa = _papa(st, sub, legs, need, now, names)         # Papa-Reiter: Strecken nur ab/nach Hannover wandern in eine eigene Datei

    # Preisverlauf je Abflugmonat (wird bei Bedarf nachgeladen)
    for r in direct:
        by_m = {}
        for day, obs in st.hist.get(r, {}).items():
            if day > today.isoformat():
                by_m.setdefault(day[:7], {})[day] = sorted([int(k), v] for k, v in obs.items())
        for m, v in by_m.items():
            (out / "data" / "hist" / f"{r}-{m}.json").write_text(json.dumps(v, separators=(",", ":")))

    ins = _insights(D, legs, hubs, hol, today)
    runs = read_runs(store, 40)
    sdone = st.flags.get("serp", {}).get("done", {})
    last_px = {}
    for e in st.px.values():                                  # letzte neue Daten je Quelle
        for k in ("g", "s", "b", "a", "r", "k"):
            if (x := e.get(k)) and x[0] > last_px.get(k, ""):
                last_px[k] = x[0]
    core = {
        "generated": now.strftime("%Y-%m-%dT%H:%MZ"), "today": today.isoformat(),
        "home": C.HOME, "alt": C.ALT_HOME, "car": C.CAR, "dest": C.DEST, "nights": C.NIGHTS,
        "horizon": {"direct": C.H_DIRECT, "ret": C.H_RET, "out": C.H_OUT},
        "airports": {k: v for k, v in sub["ap"].items()}, "airlines": names, "hubs": hubs, "holidays": hol,
        "direct": D, "insights": ins, "health": {**_health(runs, D, legs, now), "stays": _stays_health(store), "sdiag": _sdiag(store, now),
                                                 "source": _source(store, read_runs(store, 600)),
                                                 "fresh": plan.freshness(GR, st.px, today, now, sdone, st.flags.get("kiwi_legs", {}).get("done")), "last_px": last_px,
                                                 "runs24": sum(1 for r in read_runs(store, 60)
                                                               if r.get("ts", "") >= (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%MZ")),
                                                 "gok": next((r["ts"] for r in reversed(read_runs(store, 600)) if r.get("found")), None)},
        "ground": [list(x) for x in ground.LINKS],
        "lm": {"aps": C.LM, "kiel": C.KIEL, "h": C.H_LM},
        "model": {"backtest": bt, "cases": (tab.get(()) or [0])[0], "h": predict.H,
                  "wait": wrec, "later": later, "learn": lern, "reicht": predict.REICHT, "low": {**(btl or {}), "n_train": (lowm or {}).get("n"), "deps": (lowm or {}).get("deps"),
                          "base_train": (lowm or {}).get("base"), "p_wait": predict.P_WAIT, "p_buy": predict.P_BUY, "up_ok": predict.up_ok(btl)},
                  "diary": diary.summary(dia),
                  "lm": lms, "flow": predict.flow_tips(D, f"{C.HOME}-{C.DEST}", f"{C.DEST}-{C.HOME}", sh, today),
                  "ladder": {r: {al: sorted(int(k) for k, n in v.items() if n >= 2)
                                 for al, v in lad[r].items()} for r in direct}},
        "demand": eurostat.load(store),
        "load": eurostat.load_routes(store),
        "curve": {"normal": [round(x, 4) for x in curve["f"]["normal"][:C.H_DIRECT + 1]],
                  "holiday": [round(x, 4) for x in curve["f"]["holiday"][:C.H_DIRECT + 1]],
                  "prior_normal": [round(x, 4) for x in curve["prior"]["normal"][:C.H_DIRECT + 1]],
                  "prior_holiday": [round(x, 4) for x in curve["prior"]["holiday"][:C.H_DIRECT + 1]],
                  "learn": curve["learn"], "pairs": curve["pairs"]},
    }
    (out / "data" / "core.json").write_text(json.dumps(core, ensure_ascii=False, separators=(",", ":")))
    (out / "data" / "legs.json").write_text(json.dumps(legs, separators=(",", ":")))
    (out / "data" / "papa.json").write_text(json.dumps(papa, ensure_ascii=False, separators=(",", ":")))
    # Auftragsliste für den Browser-Sammler (lädt Google-Suchseiten ohne Tab, Zwischenstopps zuerst)
    sj = plan.sam_jobs(SG, st.px, today, now, sdone, need)
    (out / "data" / "sammler_jobs.json").write_text(json.dumps({"v": 1, "at": now.strftime("%Y-%m-%dT%H:%MZ"), "jobs": sj},
                                                               separators=(",", ":")))
    print(f"[build] Sammler-Aufträge: {len(sj)} – Prio 1: {sum(x[0] == 'direct' for x in sj)}, "
          f"Prio 2: {sum(x[0] in ('out', 'ret', 'hop', 'zw') for x in sj)}, Prio 3: {sum(x[0] == 'lm' for x in sj)}, "
          f"Suchen je Tag: {len(SG)} statt {len(GR)}")
    sx = _stays(store, today)
    (out / "data" / "stays.json").write_text(json.dumps(sx, ensure_ascii=False, separators=(",", ":")))
    site = Path(__file__).parent.parent / "site"
    for f in site.iterdir():
        if f.is_file():
            shutil.copy(f, out / f.name)
    page = out / "index.html"   # Bauzeit in die Seite: so erkennt sie, wenn der Browser eine alte Fassung zwischengespeichert hat
    page.write_text(page.read_text().replace("__BUILD__", now.strftime("%Y-%m-%dT%H:%MZ")))
    print(f"[build] direkt: {sum(len(v) for v in D.values())} Tage, Strecken: {len(legs)}, "
          f"Lernpaare: {curve['pairs']}, Lernstand: {curve['learn']}")


def _papa(st, sub, legs, need, now, names):
    """Daten nur für den Papa-Reiter. Entfernt aus `legs`, was kein anderer Reiter kennt (sonst kämen dort Flüge ab Hannover dazu).
    hubs: Städte mit Flügen ab/nach Hannover · legs: diese Strecken · bag: Kofferpreis je Strecke und Airline [€, kg, € zweiter Koffer]
    umst: einmal umsteigen je Strecke und Tag [Preis mit 1 Koffer, davon Koffer, über, Airlines, ab, an, getrennte Tickets, € zweiter Koffer, Alter in Std.]"""
    P = routes.papa(sub)
    only = {f"{o}-{d}" for o, d in routes.papa_pairs(P) - need}
    u = {}
    for key, e in st.px.items():
        if (x := e.get("u")) and x[1]:
            r, day = key.split("|")
            u.setdefault(r, {})[day] = [*(x[1] + [None])[:8], _age_h(x[0], now)]
            for al in x[1][3].split("+"):
                names.setdefault(al, AL.get(al) or al)
    return {"hubs": P, "legs": {r: legs.pop(r) for r in sorted(only) if r in legs},
            "bag": {r: b["a"] for r, b in sorted(st.flags.get("bags", {}).items()) if b.get("a")}, "umst": u}


def _stays(store, today):
    """Unterkünfte für die Seite: je Stadt Hostels (h), Hotels (o), Ferienwohnungen (a), Kalender ab heute, ganze Euro.
    h/o: [Name, Token, Bewertung, Start, Preise, [[Personen, Schlafsaalbett 0/1, Faktor, Zimmername] …]]
    a:   [Name, Token, Bewertung, Start, Preise, Schläft, Anbieter]"""
    S, t = stays.load(store), today.isoformat()

    def cal(c):
        if not c:
            return None
        s, ps = c
        cut = max(0, (today - date.fromisoformat(s)).days)
        ps = [None if p is None else round(p) for p in ps[cut:]]
        return [max(s, t), ps] if any(p for p in ps) else None

    out = {}
    for name, r in S.get("c", {}).items():
        rec = {"ts": r.get("ts"), "q": r.get("q")}
        for k in ("h", "o"):
            rec[k] = [[p["n"], p["t"], p.get("r"), *c, [[o["cap"], int(o["dorm"]), o["f"], o["nm"]] for o in p["opt"]]]
                      for p in r.get(k) or [] if (c := cal(p.get("cal"))) and p.get("opt")]
        rec["a"] = [[p["n"], p["t"], p.get("r"), *c, p.get("sl"), p.get("by")]
                    for p in r.get("a") or [] if (c := cal(p.get("cal")))]
        if rec["h"] or rec["o"] or rec["a"]:
            out[name] = rec
    return {"ts": (S.get("run") or {}).get("ts"), "c": out}


def _stays_health(store):
    S = stays.load(store)
    c = S.get("c", {})
    return {"cities": len(c), "hostel": sum(1 for r in c.values() if r.get("h")), "run": S.get("run")}


def _next_step(lad, fl):
    """Nächste Tarifstufe der günstigsten Airline (aus allen bisher gesehenen Preisen)."""
    if not fl:
        return None
    p, al = fl[0][0], fl[0][1]
    up = sorted(int(k) for k, n in lad.get(al, {}).items() if int(k) > p * 1.02)
    return [al, up[0]] if up else None


def _yoy(series, d0, today):
    """Vorjahr: gleicher Wochentag 52 Wochen früher, Preis bei gleichem Vorlauf + Tiefstpreis."""
    prev = series.get((d0 - timedelta(days=364)).isoformat())
    if not prev:
        return None
    same = (today - timedelta(days=364)).strftime("%Y%m%d")
    vals = sorted(prev.items())
    at = next((v for k, v in reversed(vals) if k <= same), None)
    return {"at": at, "low": min(v for _, v in vals), "last": vals[-1][1]}


def _source(store, runs):
    """Liefert Google noch Flüge? → Beginn der aktuellen Störung (None = läuft) und letzter guter Lauf.
    Ältere Läufe ohne Kennzeichen: Anteil Seiten mit Preis in obs/ unter 20 % = gestört."""
    share = {}
    for p in sorted((Path(store) / "obs").glob("*/*/*.csv.gz"))[-80:]:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            g = [r for r in csv.DictReader(f) if r["src"] == "g"]
        if g:
            share[g[0]["ts"]] = sum(1 for r in g if r["min"]) / len(g)
    asked = lambda r: r.get("ok", 0) + r.get("blocked", 0) + r.get("fail", 0) > 0   # Läufe ohne Google-Abfrage sagen nichts
    seq = [(r["ts"], r["outage"] if "outage" in r else share[r["ts"]] < 0.2)
           for r in runs if ("outage" in r and asked(r)) or ("outage" not in r and r.get("ts") in share)]
    since = None
    for ts, bad in reversed(seq):
        if not bad:
            break
        since = ts
    return {"outage_since": since, "last_ok": next((ts for ts, bad in reversed(seq) if not bad), None)}


def _lernstand(store, today, hist, wrec, btl, deps):
    """Lerntagebuch: ein Eintrag je Tag (Preise, ausgewertete Abflugtage, was belegt ist) → Stand heute und vor 7 Tagen für die Seite."""
    p = Path(store) / "meta" / "learn.json"
    try:
        J = json.loads(p.read_text())
    except (OSError, ValueError):
        J = {}
    k = today.strftime("%Y%m%d")
    J[today.isoformat()] = {"obs": sum(len(o) for m in hist.values() for o in m.values()),
                            "neu": sum(k in o for m in hist.values() for o in m.values()),
                            "deps": len(deps), "wk": len({date.fromisoformat(d).isocalendar()[:2] for d in deps}), "bss": (btl or {}).get("bss"),
                            "ok": {r: [f"{b['lo']}–{b['hi']}" for b in w["bins"] if b["ok"]] for r, w in wrec.items()}}
    J = dict(sorted(J.items())[-800:])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":")))
    alt = [d for d in J if d <= (today - timedelta(days=7)).isoformat()]
    return {"now": J[today.isoformat()], "week": J[alt[-1]] if alt else None, "since": min(J)}


def _sdiag(store, now):
    """Sammler-Messwerte der letzten 24 Std.: Tempo, Seiten, Bremsungen (für Info-Seite und Auswertung)."""
    p = Path(store) / "meta" / "sammler_diag.jsonl"
    L = [json.loads(x) for x in p.read_text().splitlines()[-400:] if x.strip()] if p.exists() else []
    if not L:
        return None
    t24 = now - timedelta(hours=24)
    b = [x for l in L for x in l.get("brk", []) if x[0] >= t24.replace(tzinfo=timezone.utc).timestamp() * 1000]
    return {"ts": L[-1]["ts"], "rate": L[-1].get("rate"), "ver": L[-1].get("ver"),
            "pages24": sum(l.get("ok", 0) for l in L if l["ts"] >= t24.strftime("%Y-%m-%dT%H:%MZ")),
            "brakes24": sum(1 for x in b if x[1] in (1, 3)), "blocked24": sum(1 for x in b if x[1] in (2, 4))}


def _health(runs, D, legs, now):
    last = runs[-1] if runs else {}
    ok_runs = [r for r in runs if r.get("ok")]
    day_runs = [r for r in runs if r.get("ts", "") >= (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%MZ")]
    return {
        "last": last.get("ts"), "lastOk": ok_runs[-1]["ts"] if ok_runs else None,
        "stopped": last.get("stopped", ""), "errors": last.get("errors", [])[:3],
        "day": {k: sum(r.get(k, 0) for r in day_runs) for k in ("ok", "blocked", "fail")},
        "ryanair": next(({**r["ryanair"], "ts": r["ts"]} for r in reversed(runs) if r.get("ryanair")), None),
        "tp": next(({**r["tp"], "ts": r["ts"]} for r in reversed(runs) if (r.get("tp") or {}).get("calls")), None),
        "serp": next(({**r["serp"], "ts": r["ts"]} for r in reversed(runs) if "left" in (r.get("serp") or {})), None),
        "kiwi": next(({**r["kiwi"], "ts": r["ts"]} for r in reversed(runs) if "calls" in (r.get("kiwi") or {})), None),
        "serpDay": sum((r.get("serp") or {}).get("calls", 0) for r in day_runs),
        "inbox": next(({**r["inbox"], "ts": r["ts"]} for r in reversed(runs)
                       if any((r.get("inbox") or {}).get(k) for k in ("cal", "fl", "pg"))), None),
        "runs": len(runs),
        "directDays": sum(1 for r in D.values() for v in r.values() if v[0]),
        "legDays": sum(1 for r in legs.values() for v in r.values() if v[0]),
    }


def _insights(D, legs, hubs, hol, today):
    """Vorberechnete Highlights für die Startseite."""
    out_r, ret_r = f"{C.HOME}-{C.DEST}", f"{C.DEST}-{C.HOME}"
    t = today.isoformat()
    lim = lambda n: (today + timedelta(days=n)).isoformat()
    price = lambda r, d: (D.get(r, {}).get(d) or [None])[0]
    cheap = {r: sorted([(v[0], d) for d, v in D[r].items() if v[0] and d <= lim(60)])[:5] for r in D}
    wd = {}
    for r in D:
        acc = [[] for _ in range(7)]
        for d, v in D[r].items():
            if v[0] and d <= lim(120):
                acc[date.fromisoformat(d).weekday()].append(v[0])
        wd[r] = [round(statistics.mean(x), 2) if x else None for x in acc]
    months = {r: {} for r in D}
    for r in D:
        for d, v in D[r].items():
            if v[0]:
                months[r].setdefault(d[:7], []).append(v[0])
        months[r] = {m: [round(min(x), 2), round(statistics.median(x), 2), len(x)] for m, x in sorted(months[r].items())}
    # Rundreisen direkt (7/10/14 Nächte)
    trips = {}
    for n in (7, 10, 14):
        res = []
        for d, v in D.get(out_r, {}).items():
            back = (date.fromisoformat(d) + timedelta(days=n)).isoformat()
            if v[0] and price(ret_r, back) and d <= lim(180):
                res.append((round(v[0] + price(ret_r, back), 2), d, back))
        trips[n] = sorted(res)[:5]
    # Ferienfenster (Schulferien SH)
    wins, sh = [], {}
    for h in sorted(hol, key=lambda h: (h["from"], h["to"])):
        if h["reg"] == "DE-SH" and h["type"] == "school":
            sh[(h["name"], h["to"][:4])] = h      # Dubletten: spätester Termin = Festland
    for h in sorted(sh.values(), key=lambda h: h["from"]):
        if h["reg"] != "DE-SH" or h["type"] != "school" or h["from"] > lim(C.H_DIRECT) \
                or (date.fromisoformat(h["to"]) - date.fromisoformat(h["from"])).days < 4:
            continue
        f0, t0 = date.fromisoformat(h["from"]), date.fromisoformat(h["to"])
        o = [(D[out_r][d][0], d) for d in ((f0 + timedelta(days=k)).isoformat() for k in range(-2, 4))
             if d > t and (D.get(out_r, {}).get(d) or [None])[0]]
        b = [(D[ret_r][d][0], d) for d in ((t0 + timedelta(days=k)).isoformat() for k in range(-3, 3))
             if d > t and (D.get(ret_r, {}).get(d) or [None])[0]]
        bo, bb = (min(o) if o else None), (min(b) if b else None)
        wins.append({"name": h["name"], "from": h["from"], "to": h["to"],
                     "out": [bo[0], bo[1], D[out_r][bo[1]][3]] if bo else None,
                     "ret": [bb[0], bb[1], D[ret_r][bb[1]][3]] if bb else None})
    # Beste Zwischenstopps (Rückweg)
    stops = []
    for h in hubs:
        if not h["ret"]:
            continue
        best = None
        for a in h["ret_in"]:
            for d, v in legs.get(f"{C.DEST}-{a}", {}).items():
                if not v[0] or d > lim(C.H_RET):
                    continue
                for n in range(C.NIGHTS[0], C.NIGHTS[1] + 1):
                    d2 = (date.fromisoformat(d) + timedelta(days=n)).isoformat()
                    for b, home in h["ret_out"]:
                        w = legs.get(f"{b}-{home}", {}).get(d2)
                        if w and w[0]:
                            tot = round(v[0] + w[0], 2)
                            if not best or tot < best[0]:
                                best = [tot, d, a, d2, b, home, v[0], w[0], price(ret_r, d)]
        if best:
            stops.append({"hub": h["id"], "region": h["region"], "best": best})
    stops.sort(key=lambda x: x["best"][0])
    return {"cheap": cheap, "weekday": wd, "months": months, "trips": trips, "windows": wins, "stops": stops[:12]}


if __name__ == "__main__":
    main()
