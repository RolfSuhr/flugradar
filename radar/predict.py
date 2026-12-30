"""Buchungs-Prognose: lernt aus der Preis-Historie, wie sich Preise bis zum Abflug entwickeln.

Kern: f(L) = typischer log-Preisaufschlag bei L Tagen Vorlauf (gleicher Abflugtag).
Gelernt aus Tag-zu-Tag-Änderungen aller beobachteten Abflugtage; bis genug Daten da sind,
zieht eine vorsichtige Startannahme (Prior) die Kurve – das Gewicht der Daten wächst täglich.
"""
import math
from datetime import date, timedelta
from statistics import median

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


def advise(dep, today, price, series, curve, neighbors_med, hdays, gi=None, fc=None, lf=None, btl=None, lm=None, fl=0, wr=None):
    """Ampel + Begründung für einen Abflugtag.
    series: {JJJJMMTT: preis}; gi: Googles Einschätzung [stufe, preis, typisch, diff, von, bis];
    lf: low_forecast (binnen W Tagen noch günstiger?), btl: backtest_low; wr: Warte-Bilanz dieser Strecke (wait_record).
    „Abwarten“ nur, wo die Bilanz es belegt; sonst sagt der Text, was nicht belegt ist."""
    dd = date.fromisoformat(dep)
    L0 = (dd - today).days
    g = "holiday" if dep in hdays else "normal"
    f = curve["f"][g]
    L0c = min(L0, LMAX)
    exp = {L: price * math.exp(f[L] - f[L0c]) for L in range(1, L0c)}
    saving = 1 - min(exp.values()) / price if exp else 0.0
    rise14 = (math.exp(f[max(L0c - 14, 0)] - f[L0c]) - 1) if L0c > 1 else 0.0
    vals = [v for v in series.values() if v]
    low, n = (min(vals) if vals else price), len(vals)
    ch7 = None
    recent = [v for k, v in sorted(series.items())
              if date(int(k[:4]), int(k[4:6]), int(k[6:])) >= today - timedelta(days=7)]
    if len(recent) >= 2:
        ch7 = round(price - recent[0], 2)
    rel = price / neighbors_med if neighbors_med else 1.0
    lvl, typ, lo, hi = (gi[0], gi[2], gi[4], gi[5]) if gi and len(gi) >= 6 else (None, None, None, None)
    rng = f" ({lo:.0f}–{hi:.0f} €)" if lo and hi else ""
    p = lf["p"] if lf and low_ok(btl) else None              # nur, wenn das Modell im Rückblick besser als die Pauschalquote war
    wb = next((b for b in (wr or {}).get("bins", []) if b["lo"] <= L0 <= b["hi"]), None)
    proven = [b for b in (wr or {}).get("bins", []) if b["ok"]]
    q25 = (wr or {}).get("q", [None])[0]
    frist = _dm((dd - timedelta(days=FRIST)).isoformat())
    gepr = f"Geprüft nur an Abflügen vom {_dm(wr['from'])} bis {_dm(wr['to'])[:-1]}." if wr else ""
    if L0 <= 3:
        s, t = "buy", "Abflug in wenigen Tagen – jetzt buchen, wenn es passt."
    elif L0 <= 14 and lm and lm["n"] >= 8:
        # Last Minute: kein Modell (zu wenige abgeflogene Tage für einen Rückblick-Test) – ehrlich, was bisher passierte
        sh_, md = lm["k"] / lm["n"], lm.get("med")
        s = "good" if sh_ >= 0.6 and (md is None or md <= 0) else "buy"
        t = (f"Kurz vor Abflug: Bisher gab es auf dieser Strecke in den letzten 14 Tagen in {lm['k']} von {lm['n']} Fällen zwischendurch "
             f"einen mindestens 3 % günstigeren Preis" + (f" (3 Tage vorher im Mittel {_ch(md)} als 14 Tage vorher)" if md is not None else "")
             + " – noch wenig Erfahrung. "
             + ("Wer flexibel ist, schaut täglich; wer fest plant, bucht jetzt – Flüge können ausbuchen." if s == "good"
                else "Jetzt buchen, wenn der Preis passt."))
    elif L0 <= 14:
        s, t = "buy", "Kurz vor Abflug: Jetzt buchen, wenn der Preis passt – Flüge können ausbuchen."
    elif lvl == 1:
        s, t = "buy", f"Ungewöhnlich günstig – unter dem üblichen Preisbereich{rng}. Zuschlagen."
    elif q25 and price <= q25:
        s, t = "buy", (f"Schon sehr günstig: Selbst 14 Tage vor Abflug kostete dieser Flug bisher nur an jedem vierten Abflugtag "
                       f"{q25:.0f} € oder weniger. Zuschlagen.")
    elif wb and wb["ok"] and price <= wr["q"][1]:             # schon unter dem üblichen Preis am Fristtag: eigene Bilanz
        wl = wr.get("low")
        if wl and wl["ok"]:
            s, t = "wait", (f"Spätestens am {frist} buchen (14 Tage vor Abflug). Der Preis ist schon günstig, fiel bei so günstigen Flügen bis dahin "
                            f"aber trotzdem im Schnitt um {_pz(-wl['mean'])}, in {_pct(wl['cheaper'])} der Fälle. {gepr}")
        else:
            s, t = "good", (f"Schon günstig: 14 Tage vor Abflug kostete dieser Flug bisher rund {wr['q'][1]:.0f} €. Buchen ist okay. Ob er von hier aus "
                            f"noch weiter fällt, ist nicht belegt.")
    elif wb and wb["ok"]:
        s, t = "wait", (f"Spätestens am {frist} buchen (14 Tage vor Abflug). Bisher war dieser Flug dann im Schnitt {_pz(-wb['mean'])} günstiger als "
                        f"{wb['lo']}–{wb['hi']} Tage vorher, in {_pct(wb['cheaper'])} der Fälle. Üblich waren dann rund {wr['q'][1]:.0f} €. {gepr}")
    elif p is not None and p >= P_WAIT:
        s = "watch"
        t = (f"Kann noch fallen: In {_pct(p)} ähnlicher Fälle wurde es binnen {W} Tagen günstiger. "
             + (f"Nur wenige Tage beobachten und spätestens am {frist} buchen." if L0 <= 21 else
                f"Beobachten und zugreifen, wenn er fällt. Langes Warten lohnt sich auf dieser Strecke nicht verlässlich: 14 Tage vor Abflug "
                f"war es im Schnitt {_ch(wb['mean'])}, in {_pct(1 - wb['cheaper'])} der Fälle aber nicht günstiger." if wb else "Ob sich langes Warten lohnt, ist so früh noch nicht geprüft."))
    elif lvl == 5 and L0 > 30:
        s, t = "watch", f"Gerade teuer – über dem üblichen Bereich{rng}. Beobachten oder anderen Tag nehmen."
    elif rel >= 1.25 and L0 > 30:
        s, t = "watch", "Die Tage drumherum sind deutlich günstiger – wenn möglich ausweichen, sonst beobachten."
    elif up_ok(btl) and fc and fc["deps"] >= 20 and fc["up"] >= 0.5:
        s, t = "buy", f"Steigt wahrscheinlich: in {_pz(fc['up'])} ähnlicher Fälle binnen 14 Tagen teurer."
    elif L0 > 21 and not wb and proven:                        # früher als je geprüft, näher am Abflug wurde es aber günstiger
        s, t = "watch", (f"Noch zu früh für ein Urteil: So weit vor Abflug fehlt die Erfahrung. Bei Abflügen bis {_dm(wr['to'])} wurde es auf dieser "
                         f"Strecke bis 14 Tage vorher deutlich günstiger – kein Grund zur Eile.")
    elif lvl == 2:
        s, t = ("buy" if wb or L0 <= 21 else "good"), f"Günstig: unter dem typischen Preis von rund {typ:.0f} €. Gute Gelegenheit."
    elif L0 > 21 and not wb:
        s, t = "good", "Noch zu früh für ein Urteil: So weit vor Abflug fehlt die Erfahrung. Buchen ist okay, wenn der Preis passt."
    elif p is not None and p < P_BUY:
        s, t = "buy", (f"Günstiger wird es selten: nur in {_pct(p)} ähnlicher Fälle binnen {W} Tagen"
                       + (", und langes Warten hat auf dieser Strecke nicht verlässlich gespart" if wb else "") + ". Jetzt buchen ist eine gute Wahl.")
    elif wb:
        s, t = "good", (f"Buchen ist okay. Warten lohnt sich auf dieser Strecke nicht verlässlich: 14 Tage vor Abflug war es bisher im Schnitt "
                        f"{_ch(wb['mean'])}, in {_pct(1 - wb['cheaper'])} der Fälle nicht günstiger.")
    elif p is not None:
        s, t = "good", f"Offen: In {_pct(p)} ähnlicher Fälle wurde es binnen {W} Tagen noch etwas günstiger. Buchen ist okay."
    else:
        s, t = "good", "Kein klares Signal – buchen, wenn der Preis passt."
    if rel <= 0.85 and s != "wait" and "Nachbartage" not in t:
        t += " Günstiger als die Nachbartage."
    return {"s": s, "t": t, "by": None, "low": round(low, 2), "n": n, "ch7": ch7, "rel": round(rel, 2),
            "save": round(saving, 3), "r14": round(rise14, 3), "g": g, "lvl": lvl, "fc": fc, "lf": lf, "flow": fl}


def _pz(x):
    return f"{100 * x:.0f} %"


def _pct(p):
    return "über 90 %" if p > 0.9 else "unter 10 %" if p < 0.1 else _pz(p)


def _ch(x):
    """mittlere Änderung in Worten: −0,05 → „5 % günstiger“"""
    return "gleich teuer" if abs(x) < 0.005 else f"{_pz(abs(x))} {'günstiger' if x < 0 else 'teurer'}"


def _sav(x):
    return "über 25% weniger" if x > 0.25 else f"rund {max(x, 0.03):.0%} weniger"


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
    """Je (Abflugtag, Beobachtungstag): Merkmale + was in den 14 (y) bzw. 30 Tagen (low) danach passierte."""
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
    """Aussage wie im Kalender: ("up", p) = steigt eher · ("low", p) = binnen 14 Tagen noch günstiger · None"""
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


# ---------------- „Wird es binnen 14 Tagen noch günstiger?“ – logistische Regression (Rückblick-getestet) ----------------
# 30.12.2026, nach einer Zweitprüfung: vorher 30 Tage, damit war aber nur EIN Stichtag prüfbar. Mit 14 Tagen sind es 6 Wochen-
# Stichtage (Skill 0,23, in jeder Woche besser als die Pauschalquote, gut geeicht). Fast alles davon kommt aus Vorlauf und Ferien;
# Marktbewegung, Preisstufen, Wochentag, eigener Verlauf brachten nichts. Kurzfristiges „steigt“ ist nicht vorhersagbar.
W = 14                    # Fenster „noch günstiger“ (Tage)
FRIST = 14                # „Abwarten“ endet so viele Tage vor Abflug
L2 = 20.0                 # Strafe gegen Überanpassung (im Test bewährt)
P_WAIT, P_BUY = 0.6, 0.3  # ab P_WAIT „abwarten“, unter P_BUY „jetzt buchen“
UP_SKILL = 0.05           # „steigt“-Aussagen nur, wenn das Fächer-Modell im Rückblick so viel besser war


def low_ok(btl):
    """Modell im Rückblick sicher besser als die Pauschalquote? (untere Grenze des zweifach gruppierten 95-%-Bereichs)"""
    return bool(btl and btl.get("ci") and btl["ci"][0] > 0)


def up_ok(btl):
    """„Steigt“ nur, wenn auch das im Rückblick sicher besser als die Pauschalquote war."""
    return bool(btl and (btl.get("up_bss") or 0) >= UP_SKILL and btl.get("up_ci") and btl["up_ci"][0] > 0)


def _boot2(f, ga, gb, n=300):
    """95-%-Bereich, zweifach gruppiert (z. B. Abflugwoche × Beobachtungswoche): Alle Abflugtage erleben dieselben Marktwellen,
    einfach gruppierte Bereiche sind deshalb viel zu eng. f(Gewichte) → Kennzahl."""
    import numpy as np
    rng = np.random.default_rng(1)
    ia = np.unique([str(x) for x in ga], return_inverse=True)[1]
    ib = np.unique([str(x) for x in gb], return_inverse=True)[1]
    A, B, out = ia.max() + 1, ib.max() + 1, []
    for _ in range(n):
        w = np.bincount(rng.integers(0, A, A), minlength=A)[ia] * np.bincount(rng.integers(0, B, B), minlength=B)[ib]
        if w.sum():
            out.append(f(w.astype(float)))
    return [round(float(x), 3) for x in np.percentile(out, [2.5, 97.5])]


# ---------------- Warte-Bilanz: Was kostete der Flug 14 Tage vor Abflug, verglichen mit früher? ----------------
WBINS = [(21, 28), (29, 42), (43, 56), (57, 70), (71, 100), (101, 150), (151, 220), (221, 330)]


def wait_record(hist, today):
    """Je Strecke und Vorlauf: Preis am Fristtag (erster beobachteter Preis ab 14 Tagen vor Abflug) ÷ Preis damals − 1, nur Abflüge,
    deren Frist erreicht ist – ohne Modell. ok = belegt: 95-%-Bereich ganz unter −3 % UND in mindestens 80 % der Abflugwochen
    (mindestens 4) im Schnitt mehr als 3 % günstiger. q: Preis am Fristtag, Viertel/Mitte/drei Viertel der Abflugtage;
    low: dieselbe Bilanz nur für Fälle, deren Preis damals schon zwischen Viertel und Mitte lag.
    Test an jeweils ausgelassenen Abflugwochen (30.12.2026, tools/prognose_test/warteregel.py): HAM→LPA −22 % je Fall
    (95 %: −28 bis −14), LPA→HAM kein Gewinn (+1 %)."""
    import numpy as np

    def stat(q):
        wk = sorted({x[2] for x in q})
        if len(q) < 50 or len(wk) < 4:
            return None
        v = np.array([x[1] for x in q])
        ci = _boot2(lambda w: (w * v).sum() / w.sum(), [x[2] for x in q], [x[3] for x in q])
        wm = [float(np.mean([x[1] for x in q if x[2] == w])) for w in wk]
        return {"n": len(q), "mean": round(float(v.mean()), 3), "ci": ci, "cheaper": round(float(np.mean(v < -0.0001)), 2),
                "weeks": [round(x, 2) for x in wm], "ok": ci[1] < -TH and sum(x < -TH for x in wm) >= 0.8 * len(wm)}
    res = {}
    for route, ser in hist.items():
        rows, ends = [], {}
        for dep, obs in ser.items():
            dd = date.fromisoformat(dep)
            f = dd - timedelta(days=FRIST)
            if f > today:
                continue
            pm = {_dt(k): v for k, v in obs.items() if v}
            z = [d for d in pm if f <= d < dd]
            if not z:
                continue
            ends[dep] = pm[min(z)]
            for d0, p in pm.items():
                L = (dd - d0).days
                if d0 < f and L >= WBINS[0][0]:
                    rows.append((L, ends[dep] / p - 1, dd.isocalendar()[:2], d0.isocalendar()[:2], p))
        if not ends:
            continue
        q = [round(float(x)) for x in np.percentile(list(ends.values()), [25, 50, 75])]
        bins = [{"lo": lo, "hi": hi, **b} for lo, hi in WBINS if (b := stat([x for x in rows if lo <= x[0] <= hi]))]
        res[route] = {"bins": bins, "deps": len(ends), "from": min(ends), "to": max(ends), "q": q,
                      "low": stat([x for x in rows if 29 <= x[0] <= 100 and q[0] < x[4] <= q[1]])}   # schon günstiger als üblich
    return res


def _feat(route, dep, d0, pm, lowsofar, typ, hdays, hist):
    """[1, log L, log² L, Ferien, Preis/typisch, typisch bekannt, Trend 7 T., Trend 3 T., über bisherigem Tief,
    über Nachbartagen (±3), Richtung hin] – alles aus Daten bis einschließlich d0."""
    dd = date.fromisoformat(dep)
    p, L, T = pm[d0], max(2, (dd - d0).days), typ.get((route, dep))
    prev, prev3 = _near(pm, d0 - timedelta(days=7), back=True), _near(pm, d0 - timedelta(days=3), back=True)
    k = d0.strftime("%Y%m%d")
    nb = [x for x in (hist.get((dd + timedelta(days=j)).isoformat(), {}).get(k) for j in (-3, -2, -1, 1, 2, 3)) if x]
    return [1.0, math.log(L), math.log(L) ** 2, float(dep in hdays), math.log(p / T) if T else 0.0, float(bool(T)),
            math.log(p / prev) if prev else 0.0, math.log(p / prev3) if prev3 else 0.0, math.log(p / lowsofar),
            math.log(p / median(nb)) if nb else 0.0, float(route.split("-")[0] < route.split("-")[1])]


def _lowrows(hist, typ, hdays, keep, end):
    """Je (Abflugtag, Beobachtungstag): Merkmale, ob es binnen W Tagen um > TH günstiger wurde, log(Tief/Preis),
    dazu für Vergleiche: Fächer-Schlüssel und 14-Tage-Änderung. keep(d0, Fensterende) wählt Lern-/Testfälle."""
    for route, ser in hist.items():
        for dep, obs in ser.items():
            pm = {_dt(k): v for k, v in obs.items() if v}
            if len(pm) < 10:
                continue
            dd, T, lo = date.fromisoformat(dep), typ.get((route, dep)), None
            for d0 in sorted(pm):
                p = pm[d0]
                lo = p if lo is None else min(lo, p)
                L, we = (dd - d0).days, min(d0 + timedelta(days=W), dd - timedelta(days=1))
                if L < 2 or we > end or not keep(d0, we):
                    continue
                fut = [v for d, v in pm.items() if d0 < d <= we]
                if len(fut) < 3:
                    continue
                m = min(fut) / p
                prev, p14 = _near(pm, d0 - timedelta(days=7), back=True), _near(pm, d0 + timedelta(days=H))
                yield {"x": _feat(route, dep, d0, pm, lo, typ, hdays, ser), "low": m - 1 < -TH, "s": math.log(min(m, 1.0)),
                       "dep": dep, "d0": d0, "L": L, "p": p, "pm": pm, "route": route, "we": we,
                       "key": (_lbk(max(L, 2)), _rbk(p / T) if T else 1, _mbk(math.log(p / prev)) if prev else 1, dep in hdays),
                       "up": (math.log(p14 / p) > TH) if p14 and d0 + timedelta(days=H) < dd else None}


def _fit_low(rows):
    import numpy as np
    if len(rows) < 200:
        return None
    A = np.array([r["x"] for r in rows])
    t = np.array([float(r["low"]) for r in rows])
    w = np.zeros(A.shape[1])
    for _ in range(30):                                   # Newton/IRLS mit L2-Strafe
        q = 1 / (1 + np.exp(-A @ w))
        H_ = A.T @ (A * (q * (1 - q))[:, None]) + L2 * np.eye(len(w))
        w -= np.linalg.solve(H_, A.T @ (q - t) + L2 * w)
    v = np.linalg.solve(A.T @ A + L2 * np.eye(A.shape[1]), A.T @ np.array([r["s"] for r in rows]))   # erwartete Ersparnis
    return {"w": [round(float(x), 5) for x in w], "v": [round(float(x), 5) for x in v], "n": len(rows),
            "deps": len({r["dep"] for r in rows}), "base": round(float(t.mean()), 3)}


def _data_end(hist):
    ks = [k for ser in hist.values() for obs in ser.values() for k in obs]
    return _dt(max(ks)) if ks else None


def train_low(hist, typ, hdays):
    end = _data_end(hist)
    return _fit_low(list(_lowrows(hist, typ, hdays, lambda d0, we: True, end))) if end else None


def _lowp(M, x):
    z = sum(a * b for a, b in zip(M["w"], x))
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z)))), min(0.0, sum(a * b for a, b in zip(M["v"], x)))


def low_forecast(M, route, dep, today, price, series, typ, hdays, hist):
    """→ {p: Wahrscheinlichkeit, binnen W Tagen noch günstiger, save: erwartete Ersparnis beim Warten}."""
    if not M:
        return None
    pm = {_dt(k): v for k, v in series.items() if v and _dt(k) < today}
    pm[today] = price
    x = _feat(route, dep, today, pm, min(pm.values()), typ, hdays, hist)
    p, s = _lowp(M, x)
    return {"p": round(p, 2), "save": round(1 - math.exp(s), 3)}


def backtest_low(hist, typ, hdays, maxcuts=12, step=7, minrows=1500):
    """Rückblick wie im echten Leben: je Montag (Stichtag) nur aus Fällen lernen, deren Ausgang davor bekannt war, testen auf den
    7 Tagen danach. → Treffsicherheit (Brier-Skill) mit zweifach gruppiertem 95-%-Bereich, je Woche, Kalibrierung, „steigt“-Skill."""
    import numpy as np
    end = _data_end(hist)
    if not end:
        return None
    rows = list(_lowrows(hist, typ, hdays, lambda d0, we: True, end))
    c0 = end - timedelta(days=W + step - 1)
    c0 -= timedelta(days=c0.weekday())                       # Montag: die Zahlen springen nicht täglich
    T, U, weeks = [], [], []
    for k in range(maxcuts):
        c = c0 - timedelta(days=step * k)
        lern = [r for r in rows if r["we"] < c]
        test = [r for r in rows if c <= r["d0"] < c + timedelta(days=step)]
        M = _fit_low(lern) if len(lern) >= minrows and test else None
        if not M:
            break
        cut = {r: {dep: {kk: v for kk, v in obs.items() if _dt(kk) < c} for dep, obs in ser.items()} for r, ser in hist.items()}
        tab = train(cut, typ, hdays)
        g = tab.get(())
        base_up = g[1] / g[0] if g and g[0] else None
        t = [(_lowp(M, r["x"])[0], float(r["low"]), M["base"], 1 - math.exp(r["s"]), (r["route"], date.fromisoformat(r["dep"]).isocalendar()[:2]), c)
             for r in test]
        weeks.append([c.isoformat(), len(t), round(1 - sum((p - y) ** 2 for p, y, *_ in t) / sum((b - y) ** 2 for _, y, b, *_ in t), 3)])
        T += t
        for r, x in zip(test, t):
            if r["up"] is not None and base_up is not None:
                f = forecast(tab, r["key"])
                U.append((f["up"] if f else base_up, float(r["up"]), base_up, x[4], c))
    if not T:
        return None

    def skill(S):
        p, y, b = (np.array([x[i] for x in S]) for i in range(3))
        fn = lambda w: 1 - (w * (p - y) ** 2).sum() / max(1e-9, (w * (b - y) ** 2).sum())
        return round(float(fn(np.ones(len(p)))), 3), (_boot2(fn, [x[-2] for x in S], [x[-1] for x in S]) if len(weeks) >= 4 else None)
    cal, sav = [[0, 0] for _ in range(5)], [[0, 0.0] for _ in range(5)]
    for p, y, _, d, *_ in T:
        i = min(4, int(p * 5))
        cal[i][0] += 1
        cal[i][1] += int(y)
        sav[i][0] += 1
        sav[i][1] += d
    bss, ci = skill(T)
    up_bss, up_ci = skill(U) if U else (None, None)
    return {"n": len(T), "bss": bss, "ci": ci, "weeks": weeks[::-1], "cal": cal, "up_bss": up_bss, "up_ci": up_ci,
            "sav": [round(x[1] / x[0], 3) if x[0] >= CONF_MIN else None for x in sav],
            "from": weeks[-1][0], "to": (date.fromisoformat(weeks[0][0]) + timedelta(days=step - 1)).isoformat(), "end": end.isoformat()}


def exp_saving(lf, btl):
    """Erwartete Ersparnis beim Warten: was in derselben Wahrscheinlichkeitsklasse im Rückblick-Test wirklich drin war
    (ehrlicher als die Regressions-Schätzung), sonst die Schätzung."""
    if not lf:
        return None
    sv = ((btl or {}).get("sav") or [None] * 5)[min(4, int(lf["p"] * 5))]
    return sv if sv is not None else lf["save"]


def confidence_low(lf, btl):
    """Konfidenz für „wird binnen 14 Tagen noch günstiger“: Trefferquote derselben Wahrscheinlichkeitsklasse im
    Rückblick-Test. Stufe 2: ≥ 65 % und ≥ 15 Punkte über Grundrate · 1: ≥ 50 % und ≥ 5 Punkte darüber · sonst 0."""
    if not lf or lf["p"] < 0.5 or not btl:
        return None
    b = min(4, int(lf["p"] * 5))
    tot, base = sum(r[0] for r in btl["cal"]), sum(r[1] for r in btl["cal"])
    for bb in range(b, 1, -1):            # eigene Klasse (und sicherere), sonst nächst schwächere – dann „mindestens“
        n, hits = sum(r[0] for r in btl["cal"][bb:]), sum(r[1] for r in btl["cal"][bb:])
        if n >= CONF_MIN and tot:
            hit, base = hits / n, base / tot
            lvl = 2 if hit >= max(0.65, base + 0.15) else 1 if hit >= max(0.5, base + 0.05) else 0
            return {"k": "low", "p": lf["p"], "lb": None, "hit": round(hit, 2), "min": bb < b, "base": round(base, 2),
                    "hn": n, "lvl": lvl}
    return {"k": "low", "p": lf["p"], "lb": None, "hit": None, "min": False, "base": None, "hn": 0, "lvl": 0}


# ---------------- Last Minute: Ferienstrom + was in den letzten 14 Tagen bisher passierte ----------------
def flow(out, dep, hol):
    """+1 = mit dem Ferienstrom (hin zu Ferienbeginn, zurück zum Ferienende: teuer, bucht aus),
    −1 = dagegen (hin zum Ferienende, zurück zu Ferienbeginn: oft bis zuletzt günstig), 0 = keine Ferien in der Nähe.
    out: Richtung Heimat → Ziel; hol: Schulferien (Familie, SH) mit from/to."""
    d = date.fromisoformat(dep)
    for h in hol:
        a, b = date.fromisoformat(h["from"]), date.fromisoformat(h["to"])
        if (b - a).days < 4:
            continue
        cut1, cut2 = a + timedelta(days=round((b - a).days * 0.4)), a + timedelta(days=round((b - a).days * 0.6))
        if a - timedelta(days=3) <= d <= cut1:
            return 1 if out else -1
        if cut2 <= d <= b + timedelta(days=2):
            return -1 if out else 1
    return 0


def lastminute_stats(hist, today, out_route, hol):
    """Abgeflogene Tage: wurde es in den letzten 13 Tagen noch günstiger als 14 Tage vorher (> 3 %)?
    → je Strecke und gesamt {n, k (günstiger), med (Änderung 14 → 3 Tage vorher), flow: {−1/0/1: [n, k]}}."""
    def at(pm, dd, L):
        for j in range(3):
            for sg in (1, -1):
                x = pm.get(dd - timedelta(days=L + sg * j))
                if x:
                    return x
        return None
    res, ch_all = {}, []
    for route, ser in hist.items():
        n = k = 0
        ch, fl = [], {-1: [0, 0], 0: [0, 0], 1: [0, 0]}
        for dep, obs in ser.items():
            dd = date.fromisoformat(dep)
            if dd >= today:
                continue
            pm = {_dt(x): v for x, v in obs.items() if v}
            p14, p3 = at(pm, dd, 14), at(pm, dd, 3)
            last = [v for d, v in pm.items() if 0 < (dd - d).days <= 13]
            if not p14 or not last:
                continue
            down = min(last) < p14 * (1 - TH)
            n += 1
            k += down
            f = flow(route == out_route, dep, hol)
            fl[f][0] += 1
            fl[f][1] += down
            if p3:
                ch.append(p3 / p14 - 1)
        if n:
            res[route] = {"n": n, "k": k, "med": round(median(ch), 3) if ch else None, "flow": {str(a): b for a, b in fl.items()}}
            ch_all += ch
    n, k = sum(v["n"] for v in res.values()), sum(v["k"] for v in res.values())
    if n:
        res["all"] = {"n": n, "k": k, "med": round(median(ch_all), 3) if ch_all else None}
    return res


def flow_tips(D, out_route, ret_route, hol, today):
    """Je kommende Schulferien: Mittel der aktuellen Preise mit vs. gegen den Ferienstrom, je Richtung."""
    tips = []
    for h in hol:
        a, b = date.fromisoformat(h["from"]), date.fromisoformat(h["to"])
        if b < today or (b - a).days < 4:
            continue
        x = {}
        for route, out in ((out_route, True), (ret_route, False)):
            grp = {1: [], -1: []}
            for day, v in (D.get(route) or {}).items():
                f = flow(out, day, [h])
                if f and v[0] and day > today.isoformat():
                    grp[f].append(v[0])
            x["out" if out else "ret"] = {"with": round(median(grp[1])) if len(grp[1]) >= 2 else None,
                                          "against": round(median(grp[-1])) if len(grp[-1]) >= 2 else None}
        tips.append({"name": h["name"], "from": h["from"], "to": h["to"], **x})
    return tips
