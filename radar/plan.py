"""Abfrageplan: welche Suchen sind wie dringend?"""
import math
from datetime import datetime, timedelta
from . import config as C

HORIZON = {"direct": C.H_DIRECT, "ret": C.H_RET, "out": C.H_OUT, "hop": C.H_HOP, "lm": C.H_LM,
           "zw": max(C.H_RET, C.H_OUT, C.H_HOP)}


def _chunks(xs, n=C.CHUNK):
    return [tuple(xs[i:i + n]) for i in range(0, len(xs), n)]


def groups(hubs, sub):
    """Alle Abfrage-Gruppen (Art, Abflughäfen, Zielflughäfen)."""
    out = sub["out"]
    rank = {a: i for i, h in enumerate(hubs) for a in h["airports"]}
    srt = lambda xs: sorted(set(xs), key=lambda a: (rank.get(a, 999), a))
    G = [("direct", (C.HOME,), (C.DEST,)), ("direct", (C.DEST,), (C.HOME,))]
    for a in C.ALT_HOME:  # falls Lübeck mal direkt fliegt
        if C.DEST in out.get(a, {}):
            G.append(("direct", (a,), (C.DEST,)))
        if a in out.get(C.DEST, {}):
            G.append(("direct", (C.DEST,), (a,)))
    R = [h for h in hubs if h["ret"]]
    O = [h for h in hubs if h["out"]]
    G += [("ret", (C.DEST,), c) for c in _chunks(srt(a for h in R for a in h["ret_in"]))]
    for home in [C.HOME, *C.ALT_HOME]:
        G += [("ret", c, (home,)) for c in _chunks(srt(a for h in R for a, x in h["ret_out"] if x == home))]
        G += [("out", (home,), c) for c in _chunks(srt(a for h in O for x, a in h["out_in"] if x == home))]
    G += [("out", c, (C.DEST,)) for c in _chunks(srt(a for h in O for a in h["out_out"]))]
    from .routes import hops
    for s_, hp in hops(sub, hubs).items():   # Stadt X ⇄ Zweitziel (z. B. Mallorca)
        G += [("hop", c, (s_,)) for c in _chunks(srt(hp["to"]))]
        G += [("hop", (s_,), c) for c in _chunks(srt(hp["from"]))]
    G += [("lm", (C.DEST,), c) for c in _chunks(C.LM)] + [("lm", c, (C.DEST,)) for c in _chunks(C.LM)]   # Last Minute
    return G


def interval(kind, lead):
    for upto, iv in C.FRESH[kind]:
        if lead <= upto:
            return iv
    return C.FRESH[kind][-1][1]


def _age_days(px, o, d, day, now):
    """Alter der ältesten Strecke in der Gruppe (nie abgerufen = ∞)."""
    worst = 0.0
    for a in o:
        for b in d:
            e = px.get(f"{a}-{b}|{day}", {}).get("g")
            if not e:
                return math.inf
            t = datetime.strptime(e[0], "%Y-%m-%dT%H:%MZ")
            worst = max(worst, (now - t).total_seconds() / 86400)
    return worst


def queue(G, px, today, now, budget):
    """→ [(kind, o, d, day)] nach Dringlichkeit; erst fällige, dann fast fällige."""
    items = []
    for kind, o, d in G:
        for lead in range(1, HORIZON[kind] + 1):
            day = (today + timedelta(days=lead)).isoformat()
            od = _age_days(px, o, d, day, now) / interval(kind, lead)
            if od < 0.6:
                continue
            lf = 1.5 if lead <= 30 else 1.2 if lead <= 90 else 1.0
            items.append((od >= 1, C.WEIGHT[kind] * min(od, 6.0) * lf, -lead, (kind, o, d, day)))
    key = lambda x: (x[0], x[1], x[2])
    items.sort(key=key, reverse=True)
    # Mindestanteil je Art mit fälligen Abfragen, Rest nach Dringlichkeit
    share, picked, by = max(1, int(budget * C.MIN_SHARE)), set(), {}
    for i, x in enumerate(items):
        if x[0]:
            by.setdefault(x[3][0], []).append(i)
    for idx in by.values():
        picked.update(idx[:share])
    for i in range(len(items)):
        if len(picked) >= budget:
            break
        picked.add(i)
    sel = sorted((items[i] for i in picked), key=key, reverse=True)[:budget]
    return [x[3] for x in sel], sum(1 for x in items if x[0])


def _gage(px, o, d, day, now, sdone=None, need=None):
    """Alter der neuesten Google-Daten: Suchseite g (auch „kein Flug“), Kalender s/b, von SerpApi geprüfte Tage.
    Das älteste Paar der Suche zählt (need: nur diese Paare); nie geprüft = ∞."""
    worst = 0.0
    for a in o:
        for b in d:
            if a == b or (need is not None and (a, b) not in need):
                continue
            e = px.get(f"{a}-{b}|{day}", {})
            ts = [x[0] for k in ("g", "s", "b") if (x := e.get(k)) and (k == "g" or x[1])]
            if sdone and (t := (sdone.get(f"{a}-{b}") or {}).get(day)):
                ts.append(t)
            if not ts:
                return math.inf
            worst = max(worst, (now - datetime.strptime(max(ts), "%Y-%m-%dT%H:%MZ")).total_seconds() / 86400)
    return worst


def _sam_iv(kind, lead):
    for upto, iv in C.SAM_FRESH[kind]:
        if lead <= upto:
            return iv
    return C.SAM_FRESH[kind][-1][1]


def sam_groups(G, hubs):
    """Suchen für den Browser-Sammler: Zwischenstopps + Multistopp gebündelt (Art „zw“) –
    {Hamburg, Lübeck, Gran Canaria, Zweitziele} → 7 Stopp-Flughäfen und zurück. Kein Flughafen auf beiden Seiten
    einer Suche (sonst lässt Google die Flüge dorthin weg). → (Gruppen, benötigte Paare)"""
    P2 = {"out", "ret", "hop"}
    need = {(a, b) for k, o, d in G if k in P2 for a in o for b in d if a != b}
    ends = [C.HOME, *C.ALT_HOME, C.DEST, *C.HOPS]
    rank = {a: i for i, h in enumerate(hubs) for a in h["airports"]}
    mid = sorted({x for p in need for x in p} - set(ends), key=lambda a: (rank.get(a, 999), a))
    out = [g for g in G if g[0] not in P2]
    for c in _chunks(mid):
        o = tuple(a for a in ends if any((a, h) in need for h in c))
        d = tuple(b for b in ends if any((h, b) in need for h in c))
        if o:
            out.append(("zw", o, c))
        if d:
            out.append(("zw", c, d))
    for a in ends:                                            # z. B. Hamburg ⇄ Mallorca
        d = tuple(b for b in ends if (a, b) in need)
        if d:
            out.append(("zw", (a,), d))
    return out, need


def sam_jobs(G, px, today, now, sdone=None, need=None, limit=C.SAM_LIST):
    """Auftragsliste für den Browser-Sammler → [[art, "von,…", "nach,…", tag, intervall_h]], streng nach Priorität:
    1 Hamburg ⇄ Gran Canaria direkt · 2 Zwischenstopps + Multistopp · 3 Rest; Zwischenstopps: erst Abflug in 30, dann 60, 120 Tagen
    (Google lässt nur ~80 Seiten je Stunde zu, spätere Tage deckt solange Kiwi ab); innerhalb: am stärksten überfällig."""
    items = []
    for kind, o, d in G:
        for lead in range(1, HORIZON[kind] + 1):
            day = (today + timedelta(days=lead)).isoformat()
            iv = _sam_iv(kind, lead)
            od = _gage(px, o, d, day, now, sdone, need if kind == "zw" else None) / iv
            if od < 0.8:
                continue
            lf = 1.5 if lead <= 30 else 1.2 if lead <= 90 else 1.0
            near = (0 if lead <= 30 else 1 if lead <= 60 else 2 if lead <= 120 else 3) if kind == "zw" else 0
            items.append((C.SAM_PRIO.get(kind, 3), near, -min(od, 6.0) * lf, lead,
                          [kind, ",".join(o), ",".join(d), day, round(iv * 24)]))
    items.sort(key=lambda x: x[:4])
    return [x[4] for x in items[:limit]]


def freshness(G, px, today, now, sdone=None, kdone=None):
    """Wie aktuell sind die Preise je Bereich? Anteil der Suchen×Tage mit Google-Daten höchstens 1/3/7 Tage alt."""
    def kw(o, d, k):                                          # Kiwi-Alter der Teilstrecken (ältestes Paar)
        t = [((kdone or {}).get(f"{a}-{b}") or {}).get(str((k - 1) // 31)) for a in o for b in d if a != b and {a, b} != {C.HOME, C.DEST}]   # Direktstrecke: eigener Bereich p1
        return max((now - datetime.strptime(x, "%Y-%m-%dT%H:%MZ")).total_seconds() / 86400 for x in t) if t and all(t) else math.inf

    def band(kinds, lo, hi):
        ages = [min(_gage(px, o, d, (today + timedelta(days=k)).isoformat(), now, sdone), kw(o, d, k) if kinds & {"hop", "lm"} else math.inf)
                for kind, o, d in G if kind in kinds for k in range(lo, min(hi, HORIZON[kind]) + 1)]
        if not ages:
            return None
        n, fin = len(ages), sorted(a for a in ages if a != math.inf)
        r = lambda c: round(sum(a <= c for a in ages) / n, 3)
        return {"n": n, "d1": r(1), "d3": r(3), "d7": r(7), "d14": r(14), "med": round(fin[len(fin) // 2], 1) if fin else None,
                "never": round(sum(a == math.inf for a in ages) / n, 3)}
    return {"p1": {"near": band({"direct"}, 1, 90), "far": band({"direct"}, 91, 330)},
            "p2": {"near": band({"out", "ret", "hop"}, 1, 60), "far": band({"out", "ret", "hop"}, 61, 180)},
            "p3": {"near": band({"lm"}, 1, 21)}}
