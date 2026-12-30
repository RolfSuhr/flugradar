"""Abfrageplan: welche Suchen sind wie dringend?"""
import math
from datetime import datetime, timedelta
from . import config as C

HORIZON = {"direct": C.H_DIRECT, "ret": C.H_RET, "out": C.H_OUT, "hop": C.H_HOP, "lm": C.H_LM}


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


def _gage(px, o, d, day, now):
    """Alter der neuesten Google-Daten (Suchseite g – auch „kein Flug“ –, Kalender s/b); das älteste Paar zählt."""
    worst = 0.0
    for a in o:
        for b in d:
            if a == b:
                continue
            e = px.get(f"{a}-{b}|{day}", {})
            ts = [x[0] for k in ("g", "s", "b") if (x := e.get(k)) and (k == "g" or x[1])]
            if not ts:
                return math.inf
            worst = max(worst, (now - datetime.strptime(max(ts), "%Y-%m-%dT%H:%MZ")).total_seconds() / 86400)
    return worst


def _sam_iv(kind, lead):
    for upto, iv in C.SAM_FRESH[kind]:
        if lead <= upto:
            return iv
    return C.SAM_FRESH[kind][-1][1]


def sam_jobs(G, px, today, now, limit=C.SAM_LIST):
    """Auftragsliste für den Browser-Sammler → [[art, "von,…", "nach,…", tag, intervall_h]].
    Zwischenstopps (Hin- und Rückweg über eine Stadt) zuerst, nahe Tage vor fernen; jeder 10. Platz für den Rest."""
    zw, rest = [], []
    for kind, o, d in G:
        for lead in range(1, min(HORIZON[kind], C.SAM_H.get(kind, 999)) + 1):
            day = (today + timedelta(days=lead)).isoformat()
            iv = _sam_iv(kind, lead)
            od = _gage(px, o, d, day, now) / iv
            if od < 0.8:
                continue
            lf = 1.5 if lead <= 30 else 1.2 if lead <= 90 else 1.0
            sc = min(od, 6.0) * lf * (1 if kind in ("out", "ret") else C.SAM_REST_W.get(kind, 1))
            item = (sc, -lead, [kind, ",".join(o), ",".join(d), day, round(iv * 24)])
            (zw if kind in ("out", "ret") else rest).append(item)
    zw.sort(key=lambda x: (x[0], x[1]), reverse=True)
    rest.sort(key=lambda x: (x[0], x[1]), reverse=True)
    out, i, j = [], 0, 0
    while len(out) < limit and (i < len(zw) or j < len(rest)):
        if j < len(rest) and (i >= len(zw) or len(out) % 10 == 9):
            out.append(rest[j][2])
            j += 1
        else:
            out.append(zw[i][2])
            i += 1
    return out
