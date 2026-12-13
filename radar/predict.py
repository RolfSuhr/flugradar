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


def advise(dep, today, price, series, curve, neighbors_med, hdays, gi=None):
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
    if L0 <= 14:
        s, t = "buy", "Kurz vor Abflug: Preise steigen jetzt meist schnell."
    elif lvl == 1:
        s, t = "buy", f"Ungewöhnlich günstig – unter dem üblichen Preisbereich{rng}. Zuschlagen."
    elif saving >= 0.08 and conf >= 0.35 and best_L >= 10:
        wd = (date.fromisoformat(dep) - timedelta(days=best_L)).isoformat()
        s, t = "wait", f"Laut gelernter Kurve oft rund {saving:.0%} günstiger um den {_dm(wd)}"
    elif lvl == 5 and L0 > 30:
        s, t = "watch", f"Gerade teuer – über dem üblichen Bereich{rng}. Beobachten oder anderen Tag nehmen."
    elif n >= 3 and price > low * 1.1 and L0 > 30 and rise14 < 0.06:
        s, t = "watch", f"Lag schon bei {low:.0f} € – gerade {price - low:.0f} € darüber. Beobachten."
    elif rel >= 1.2 and L0 > 30:
        s, t = "watch", "Teurer als die Tage drumherum – ausweichen oder beobachten."
    elif lvl == 2:
        s, t = "buy", f"Günstig: unter dem typischen Preis von rund {typ:.0f} €. Gute Gelegenheit."
    elif rise14 >= 0.05 or (by and by >= L0c - 14):
        s, t = "buy", f"Jetzt buchen: in den nächsten 2 Wochen typischerweise +{rise14:.0%}."
    else:
        s, t = "good", "Guter Zeitpunkt – kein Preisrückgang zu erwarten."
    if rel <= 0.85 and "Nachbartage" not in t:
        t += " Günstiger als die Nachbartage."
    by_date = (date.fromisoformat(dep) - timedelta(days=by)).isoformat() if by else None
    return {"s": s, "t": t, "by": by_date, "low": round(low, 2), "n": n, "ch7": ch7, "rel": round(rel, 2),
            "save": round(saving, 3), "r14": round(rise14, 3), "g": g, "lvl": lvl}


def _dm(iso):
    return f"{iso[8:10]}.{iso[5:7]}."
