"""Buchungs-Prognose: lernt aus der Preis-Historie, wie sich Preise bis zum Abflug entwickeln.

Kern: f(L) = typischer log-Preisaufschlag bei L Tagen Vorlauf (gleicher Abflugtag).
Gelernt aus Tag-zu-Tag-Änderungen aller beobachteten Abflugtage; bis genug Daten da sind,
zieht eine vorsichtige Startannahme (Prior) die Kurve – das Gewicht der Daten wächst täglich.
"""
import math
from datetime import date, timedelta

LMAX = 400
# Startannahme: Vorlauf (Tage) → Aufschlag ggü. Frühbucher-Niveau (log)
PRIOR = {
    "normal": [(0, .48), (7, .38), (14, .28), (21, .20), (30, .13), (45, .07), (60, .03), (90, 0), (LMAX, 0)],
    "holiday": [(0, .65), (7, .56), (14, .47), (21, .39), (30, .31), (45, .22), (60, .16), (90, .09), (120, .05),
                (180, 0), (LMAX, 0)],
}
BINS = [(1, 3), (4, 7), (8, 14), (15, 21), (22, 30), (31, 45), (46, 60), (61, 90), (91, 120), (121, 180),
        (181, 240), (241, LMAX)]
K = 60          # Gewicht der Startannahme (in beobachteten Tagen) je Abschnitt
CLIP = 0.25     # max. |Änderung| pro Tag (Ausreißer)


def _interp(pts, L):
    for (a, fa), (b, fb) in zip(pts, pts[1:]):
        if a <= L <= b:
            return fa + (fb - fa) * (L - a) / (b - a)
    return pts[-1][1]


def _bin(L):
    for i, (a, b) in enumerate(BINS):
        if a <= L <= b:
            return i
    return len(BINS) - 1


def holiday_days(hol):
    """Menge der Tage mit Ferien/Feiertag (±2 Tage Puffer für An-/Abreise)."""
    s = set()
    for h in hol:
        a, b = date.fromisoformat(h["from"]), date.fromisoformat(h["to"])
        d = a - timedelta(days=2)
        while d <= b + timedelta(days=2):
            s.add(d.isoformat())
            d += timedelta(days=1)
    return s


def fit(hist, hdays):
    """hist: {route: {abflug: {JJJJMMTT: preis}}} → Kurven + Lernstand."""
    acc = {g: [[0.0, 0.0] for _ in BINS] for g in PRIOR}
    pairs = 0
    for series in hist.values():
        for dep, obs in series.items():
            g = "holiday" if dep in hdays else "normal"
            dd = date.fromisoformat(dep)
            pts = sorted((date(int(k[:4]), int(k[4:6]), int(k[6:])), v) for k, v in obs.items() if v)
            for (o1, p1), (o2, p2) in zip(pts, pts[1:]):
                gap = (o2 - o1).days
                if not 1 <= gap <= 7:
                    continue
                rate = max(-CLIP, min(CLIP, math.log(p2 / p1) / gap))
                L = (dd - o1).days - gap / 2
                b = acc[g][_bin(max(1, round(L)))]
                b[0] += rate * gap
                b[1] += gap
                pairs += 1
    curves, learn = {}, {}
    for g, pts in PRIOR.items():
        drift = []
        for i, (a, b) in enumerate(BINS):
            prior = (_interp(pts, a - 1) - _interp(pts, b)) / (b - a + 1)   # Prior: Änderung je Tag näher
            s, w = acc[g][i]
            drift.append((s + K * prior) / (w + K))    # beides: Änderung je Tag näher am Abflug
        f = [0.0] * (LMAX + 1)
        for L in range(LMAX - 1, -1, -1):
            f[L] = f[L + 1] + drift[_bin(L + 1)]
        curves[g] = f
        share = [acc[g][i][1] / (acc[g][i][1] + K) for i in range(len(BINS))]
        learn[g] = round(sum(share) / len(share), 3)     # Anteil der Kurve, der aus echten Daten kommt
    prior_f = {g: [_interp(p, L) for L in range(LMAX + 1)] for g, p in PRIOR.items()}
    return {"f": curves, "prior": prior_f, "learn": learn, "pairs": pairs}


LEVEL = {1: "sehr günstig", 2: "günstig", 3: "üblich", 4: "eher teuer", 5: "teuer"}


def advise(dep, today, price, series, curve, neighbors_med, hdays, gi=None, fc=None):
    """Ampel + Begründung für einen Abflugtag.
    series: {JJJJMMTT: preis}; gi: Googles Einschätzung [stufe, preis, typisch, diff, von, bis]."""
    L0 = (date.fromisoformat(dep) - today).days
    g = "holiday" if dep in hdays else "normal"
    f = curve["f"][g]
    L0c = min(L0, LMAX)
    exp = {L: price * math.exp(f[L] - f[L0c]) for L in range(1, L0c)}
    best_L = min(exp, key=exp.get) if exp else L0c
    saving = 1 - exp[best_L] / price if exp else 0.0
    rise14 = (math.exp(f[max(L0c - 14, 0)] - f[L0c]) - 1) if L0c > 1 else 0.0
    # Spätester sinnvoller Buchungstag: ab dann +5 % laut Kurve
    by = next((L for L in range(L0c - 1, 0, -1) if f[L] - f[L0c] >= math.log(1.05)), None)
    vals = [v for v in series.values() if v]
    low, n = (min(vals) if vals else price), len(vals)
    ch7 = None
    recent = [v for k, v in sorted(series.items())
              if date(int(k[:4]), int(k[4:6]), int(k[6:])) >= today - timedelta(days=7)]
    if len(recent) >= 2:
        ch7 = round(price - recent[0], 2)
    rel = price / neighbors_med if neighbors_med else 1.0
    conf = curve["learn"][g]
    lvl, typ, lo, hi = (gi[0], gi[2], gi[4], gi[5]) if gi and len(gi) >= 6 else (None, None, None, None)
    rng = f" ({lo:.0f}–{hi:.0f} €)" if lo and hi else ""
    solid = lambda k: fc and fc["deps"] >= k
    if L0 <= 14:
        s, t = "buy", "Kurz vor Abflug: Preise steigen jetzt meist schnell."
    elif lvl == 1:
        s, t = "buy", f"Ungewöhnlich günstig – unter dem üblichen Preisbereich{rng}. Zuschlagen."
    elif (solid(30) and fc["months"] >= 3 and fc["lower"] >= 0.6 and fc["save"] >= 0.1
          and lvl not in (1, 2) and L0 > 21):     # nur mit breiter Datenbasis (mehrere Monate)
        s, t = "wait", (f"In {fc['lower']:.0%} ähnlicher Preisverläufe wurde es binnen 30 Tagen noch günstiger "
                        f"(im Schnitt −{fc['save']:.0%}). Abwarten und beobachten.")
    elif saving >= 0.08 and conf >= 0.35 and best_L >= 10:
        wd = (date.fromisoformat(dep) - timedelta(days=best_L)).isoformat()
        s, t = "wait", f"Laut gelernter Kurve oft rund {saving:.0%} günstiger um den {_dm(wd)}"
    elif lvl == 5 and L0 > 30:
        s, t = "watch", f"Gerade teuer – über dem üblichen Bereich{rng}. Beobachten oder anderen Tag nehmen."
    elif rel >= 1.25 and L0 > 30:
        s, t = "watch", "Die Tage drumherum sind deutlich günstiger – wenn möglich ausweichen, sonst beobachten."
    elif solid(20) and fc["up"] >= 0.5:
        s, t = "buy", f"Steigt wahrscheinlich: in {fc['up']:.0%} ähnlicher Fälle binnen 14 Tagen teurer."
    elif lvl == 2:
        s, t = "buy", f"Günstig: unter dem typischen Preis von rund {typ:.0f} €. Gute Gelegenheit."
    elif rise14 >= 0.05 or (by and by >= L0c - 14):
        s, t = "buy", f"Jetzt buchen: in den nächsten 2 Wochen typischerweise +{rise14:.0%}."
    elif n >= 3 and price > low * 1.15 and solid(20) and fc["lower"] >= 0.4:
        s, t = "watch", (f"War schon bei {low:.0f} €. In {fc['lower']:.0%} ähnlicher Fälle ging es "
                         f"binnen 30 Tagen nochmal runter – beobachten.")
    else:
        s, t = "good", "Guter Zeitpunkt – kein deutlicher Preisrückgang zu erwarten."
    if rel <= 0.85 and "Nachbartage" not in t:
        t += " Günstiger als die Nachbartage."
    by_date = (date.fromisoformat(dep) - timedelta(days=by)).isoformat() if by else None
    return {"s": s, "t": t, "by": by_date, "low": round(low, 2), "n": n, "ch7": ch7, "rel": round(rel, 2),
            "save": round(saving, 3), "r14": round(rise14, 3), "g": g, "lvl": lvl, "fc": fc}


def _dm(iso):
    return f"{iso[8:10]}.{iso[5:7]}."


# ---------------- Prognose „steigt oder fällt?“ (empirisch aus echten Preisverläufen) ----------------
H = 14                                   # Prognose-Horizont (Tage)
LBK = [(2, 14), (15, 30), (31, 60), (61, 90), (91, 150), (151, LMAX)]
TH = 0.03                                # ab ±3 % zählt eine Änderung


def _lbk(L):
    return next(i for i, (a, b) in enumerate(LBK) if L <= b)


def _rbk(rel):
    return 0 if rel < 0.85 else 1 if rel < 1.15 else 2 if rel < 1.5 else 3


def _mbk(m):
    return 0 if m < -TH else 2 if m > TH else 1


def _dt(k):
    return date(int(k[:4]), int(k[4:6]), int(k[6:]))


def _near(pm, d, back=False, tol=2):
    """Preis an Tag d oder dem nächsten bekannten Tag (±tol)."""
    for k in range(tol + 1):
        x = pm.get(d - timedelta(days=k) if back else d + timedelta(days=k))
        if x:
            return x
    return None


def _samples(hist, typ, hdays, keep=None):
    """Je (Abflugtag, Beobachtungstag): Merkmale + was in den 14/30 Tagen danach passierte."""
    for route, ser in hist.items():
        for dep, obs in ser.items():
            if keep and not keep(dep):
                continue
            dd = date.fromisoformat(dep)
            pm = {_dt(k): v for k, v in obs.items() if v}
            if len(pm) < 10:
                continue
            last = max(pm)
            T = typ.get((route, dep))
            hol = dep in hdays
            for d0, p in pm.items():
                L = (dd - d0).days
                if L < 2 or d0 + timedelta(days=H) > last or d0 + timedelta(days=H) >= dd:
                    continue
                p1 = _near(pm, d0 + timedelta(days=H))
                prev = _near(pm, d0 - timedelta(days=7), back=True)
                if not p1:
                    continue
                fut = [v for d, v in pm.items() if d0 < d <= min(d0 + timedelta(days=30), dd - timedelta(days=1))]
                yield {"key": (_lbk(L), _rbk(p / T) if T else 1, _mbk(math.log(p / prev)) if prev else 1, hol),
                       "y": math.log(p1 / p), "low": (min(fut) / p - 1) if fut else 0.0, "dep": dep}


def _keys(k):
    lb, rb, mb, hol = k
    return [(lb, rb, mb, hol), (lb, rb, mb), (lb, rb), (lb,), ()]


def train(hist, typ, hdays, keep=None):
    tab = {}
    for s in _samples(hist, typ, hdays, keep):
        y = s["y"]
        for k in _keys(s["key"]):
            # n, rauf, runter, Σy, später günstiger, Σ Ersparnis, Abflugtage, Abflugmonate
            t = tab.setdefault(k, [0, 0, 0, 0.0, 0, 0.0, set(), set()])
            t[6].add(s["dep"])
            t[7].add(s["dep"][:7])
            t[0] += 1
            t[1] += y > TH
            t[2] += y < -TH
            t[3] += y
            if s["low"] < -TH:
                t[4] += 1
                t[5] += -s["low"]
    return tab


def forecast(tab, key, nmin=40):
    """→ {up, down, flat, exp, lower, save, n} aus dem spezifischsten Topf mit genug Fällen."""
    for k in _keys(key):
        t = tab.get(k)
        if t and t[0] >= nmin and len(t[6]) >= 15:     # genug verschiedene Abflugtage
            n = t[0]
            return {"up": round(t[1] / n, 2), "down": round(t[2] / n, 2), "flat": round(1 - (t[1] + t[2]) / n, 2),
                    "exp": round(math.exp(t[3] / n) - 1, 3), "lower": round(t[4] / n, 2),
                    "save": round(t[5] / t[4], 3) if t[4] else 0.0, "n": n, "lvl": len(k),
                    "deps": len(t[6]), "months": len(t[7])}
    return None


# ---------------- Konfidenz: Wie verlässlich ist „steigt“ bzw. „wird noch günstiger“? ----------------
CONF_LB = [0.0, 0.35, 0.45, 0.55, 1.01]   # Klassen der unteren 80-%-Grenze der Wahrscheinlichkeit
CONF_MIN = 25                             # Testfälle, ab denen die Trefferquote zählt


def _neff(fc):
    """Wirksame Fallzahl: Beobachtungen desselben Fluges hängen zusammen → höchstens 3 je Abflugtag."""
    return max(1, min(fc["n"], 3 * fc["deps"]))


def _wilson_lo(p, n, z=1.2816):
    """Untere Grenze (80 %) einer Quote p aus n Fällen."""
    d = 1 + z * z / n
    return max(0.0, (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d)


def call(fc):
    """Aussage wie im Kalender: ("up", p) = steigt eher · ("low", p) = binnen 30 Tagen noch günstiger · None"""
    if not fc or fc["deps"] < 20:
        return None
    if fc["up"] >= 0.45:
        return "up", fc["up"]
    if fc["lower"] >= 0.5:
        return "low", fc["lower"]
    return None


def _cbin(lb):
    return next(i for i in range(len(CONF_LB) - 1) if lb < CONF_LB[i + 1])


def confidence(fc, bt):
    """→ {k, p, lb, hit, base, hn, lvl}: Trefferquote gleich sicherer oder sicherer Aussagen im Rückblick-Test.
    Stufe 2 hoch: ≥ 65 % und ≥ 15 Punkte über Grundrate · 1 mittel: ≥ 50 % und ≥ 5 Punkte darüber · 0 niedrig"""
    c = call(fc)
    if not c:
        return None
    k, p = c
    lb = _wilson_lo(p, _neff(fc))
    rows = ((bt or {}).get("cal") or {}).get(k) or []
    base = ((bt or {}).get("base") or {}).get(k)
    b, src, n, hits = _cbin(lb), None, 0, 0
    for bb in range(b, 0, -1):            # eigene Klasse, sonst nächst schwächere (Klasse 0 = alles, sagt nichts)
        n, hits = sum(r[0] for r in rows[bb:]), sum(r[1] for r in rows[bb:])
        if n >= CONF_MIN:
            src = bb
            break
    by_lb = 2 if lb >= 0.55 else 1 if lb >= 0.45 else 0
    if src is not None and base is not None:
        hit = hits / n
        lvl = 2 if hit >= max(0.65, base + 0.15) else 1 if hit >= max(0.5, base + 0.05) else 0
        if src < b:                       # geliehene Quote ist eine Untergrenze
            lvl = max(lvl, by_lb)
    else:
        hit, lvl, n = None, by_lb, 0
    return {"k": k, "p": round(p, 2), "lb": round(lb, 2), "hit": None if hit is None else round(hit, 2),
            "min": src is not None and src < b, "base": None if base is None else round(base, 2), "hn": n, "lvl": lvl}


def backtest(hist, typ, hdays):
    """Halbe Abflugtage lernen, andere Hälfte vorhersagen. Brier-Skill > 0 = besser als pauschale Quote.
    Dazu Trefferquoten der Aussagen „steigt“/„wird noch günstiger“ je Sicherheitsklasse (für die Konfidenz)."""
    odd = lambda dep: date.fromisoformat(dep).toordinal() % 2 == 1
    tab = train(hist, typ, hdays, keep=odd)
    g = tab.get(())
    if not g or not g[0]:
        return None
    base_up, base_low = g[1] / g[0], g[4] / g[0]
    e = {"up": [0.0, 0.0], "low": [0.0, 0.0]}
    cal = {k: [[0, 0] for _ in CONF_LB[:-1]] for k in ("up", "low")}
    hit = {"up": 0, "low": 0}
    n = 0
    for s in _samples(hist, typ, hdays, keep=lambda dep: not odd(dep)):
        f = forecast(tab, s["key"])
        if not f:
            continue
        n += 1
        au, al = float(s["y"] > TH), float(s["low"] < -TH)
        hit["up"] += au; hit["low"] += al
        for k, pk, y in (("up", f["up"], au), ("low", f["lower"], al)):   # jede Wahrscheinlichkeit, nicht nur Aussagen
            row = cal[k][_cbin(_wilson_lo(pk, _neff(f)))]
            row[0] += 1; row[1] += int(y)
        e["up"][0] += (f["up"] - au) ** 2
        e["up"][1] += (base_up - au) ** 2
        e["low"][0] += (f["lower"] - al) ** 2
        e["low"][1] += (base_low - al) ** 2
    bss = lambda k: round(1 - e[k][0] / e[k][1], 3) if e[k][1] else None
    return {"n": n, "bss_up": bss("up"), "bss_low": bss("low"), "cal": cal,
            "base": {k: round(v / n, 3) for k, v in hit.items()} if n else None}


def feature_key(route, dep, today, price, series, typ, hdays):
    """Merkmale für den heutigen Stand eines Abflugtags."""
    L = (date.fromisoformat(dep) - today).days
    pm = {_dt(k): v for k, v in series.items() if v}
    prev = _near(pm, today - timedelta(days=7), back=True)
    T = typ.get((route, dep))
    return (_lbk(max(L, 2)), _rbk(price / T) if T else 1, _mbk(math.log(price / prev)) if prev else 1, dep in hdays)
