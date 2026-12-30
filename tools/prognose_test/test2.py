"""Korrigierter Rückblick-Test der Kaufempfehlung – nur Python + numpy. Start: python test2.py
Liegt neben prognose.py (unverändert) und den CSV-Dateien. Testfälle und Aufteilung sind dieselben wie in test.py
(Fenster 14 Tage, 6 Stichtage ab 02.11., je 7 Testtage), damit alle Zahlen direkt vergleichbar sind.

Was gegenüber test.py anders ist:
 1. Unsicherheit zweifach gruppiert (Strecke+Abflugwoche × Stichtagswoche). test.py gruppiert nur nach Abflugwoche,
    obwohl alle Abflugtage dieselben Marktwellen erleben (z. B. 27.11.) – das macht die Bereiche zu eng.
 2. Treffsicherheit getrennt nach „Vorlauf schon gelernt“ und „Vorlauf kürzer als je gelernt“.
 3. Jede Kaufregel auf denselben Fällen, mit Differenz zu „blind warten“ und mit dem unerreichbaren Bestwert (Orakel).
 4. Gesamtstrategie über ALLE Fälle (nicht nur über die Fälle mit Warte-Rat).
 5. Kauf-Frist wahlweise als fester Kalendertag (test.py kauft am letzten BEOBACHTETEN Tag, weiß also, dass nichts mehr kommt).
 6. Zusatzmerkmale, Stoppregeln, Quantile und Last Minute als fertige Versuche – beim nächsten Lauf mit mehr Daten
    zeigt dieselbe Tabelle, ob sich etwas geändert hat.
"""
import collections, csv, os, time
from datetime import date, timedelta
import numpy as np
import prognose as P

ZEIT = time.time()
HIER = os.path.dirname(os.path.abspath(__file__))
D, td = date.fromisoformat, lambda n: timedelta(days=int(n))
rd = lambda f: list(csv.DictReader(open(os.path.join(HIER, f), encoding="utf-8")))
hist = collections.defaultdict(lambda: collections.defaultdict(dict))
for x in rd("preise.csv"):
    hist[x["strecke"]][x["abflug"]][x["beobachtet"].replace("-", "")] = float(x["preis_eur"])
typ = {(x["strecke"], x["abflug"]): float(x["typischer_preis_eur"]) for x in rd("typische_preise.csv")}
ferien = {x["datum"] for x in rd("ferientage.csv")}
ENDE = P._data_end(hist)
W, STARTS, NB = 14, [date(2026, 11, 2) + timedelta(days=7 * k) for k in range(6)], 400      # NB = Bootstrap-Ziehungen
OHNE_TYP = [0, 1, 2, 3, 6, 7, 8, 9, 10]            # Grundmerkmale ohne „Preis/typisch“ und „typisch bekannt“

# ---------------- Preis-Matrix [Strecke, Abflugtag, Beobachtungstag] + Grundmerkmale je Beobachtung ----------------
T0 = min(P._dt(k) for s in hist.values() for o in s.values() for k in o)
ND = (ENDE - T0).days + 1
ROUTES, DEPS = sorted(hist), sorted({d for r in hist for d in hist[r]})
DI, NJ = {d: i for i, d in enumerate(DEPS)}, len(DEPS)
DEPO = np.array([(D(d) - T0).days for d in DEPS])
M = np.full((len(ROUTES), NJ, ND), np.nan)
FEAT = {}
for ri, r in enumerate(ROUTES):
    for dep, obs in hist[r].items():
        pm, lo = {P._dt(k): v for k, v in obs.items() if v}, None
        for d in sorted(pm):
            lo = pm[d] if lo is None else min(lo, pm[d])
            M[ri, DI[dep], (d - T0).days] = pm[d]
            FEAT[(ri, DI[dep], (d - T0).days)] = np.array(P._feat(r, dep, d, pm, lo, typ, ferien, hist[r]))
OBS = ~np.isnan(M)
LOGM = np.log(np.where(OBS, M, 1.0))
sig = lambda z: 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def boot2(f, ga, gb, n=NB):
    """95-%-Bereich, zweifach gruppiert: Gruppen A und B werden unabhängig mit Zurücklegen gezogen, Gewicht je Fall =
    Ziehungen(A) × Ziehungen(B). f(Gewichte) → Kennzahl. Mit gb = lauter Nullen ist es der einfache Bootstrap aus test.py."""
    rng = np.random.default_rng(1)
    ua, ia = np.unique(np.array([str(x) for x in ga]), return_inverse=True)
    ub, ib = np.unique(np.array([str(x) for x in gb]), return_inverse=True)
    out = []
    for _ in range(n):
        w = np.bincount(rng.integers(0, len(ua), len(ua)), minlength=len(ua))[ia] * np.bincount(rng.integers(0, len(ub), len(ub)), minlength=len(ub))[ib]
        if w.sum() > 0:
            out.append(f(w.astype(float)))
    return tuple(np.percentile(out, [2.5, 97.5]))


def logit(A, y, l2=P.L2):
    w = np.zeros(A.shape[1])
    for _ in range(30):
        q = sig(A @ w)
        w -= np.linalg.solve(A.T @ (A * (q * (1 - q))[:, None]) + l2 * np.eye(len(w)), A.T @ (q - y) + l2 * w)
    return w


def qreg(A, y, q, l2=1.0):
    """Lineare Quantils-Regression (Pinball-Verlust) per gewichteter Kleinste-Quadrate-Schleife."""
    w = np.linalg.solve(A.T @ A + l2 * np.eye(A.shape[1]), A.T @ y)
    for _ in range(60):
        r = y - A @ w
        g = np.where(r >= 0, q, 1 - q) / np.maximum(np.abs(r), 1e-3)
        w = np.linalg.solve(A.T @ (A * g[:, None]) + l2 * np.eye(A.shape[1]), A.T @ (g * y))
    return w


# ---------------- Zusatzmerkmale (nur Daten bis zum Beobachtungstag) ----------------
def _markt(k):
    m, dn, up = np.zeros((len(ROUTES), ND)), np.zeros((len(ROUTES), ND)), np.zeros((len(ROUTES), ND))
    for ri in range(len(ROUTES)):
        for t in range(k, ND):
            ok = OBS[ri, :, t] & OBS[ri, :, t - k]
            if ok.sum() >= 20:
                lr = LOGM[ri, ok, t] - LOGM[ri, ok, t - k]
                m[ri, t], dn[ri, t], up[ri, t] = lr.mean(), np.mean(lr < -0.03), np.mean(lr > 0.03)
    return m, dn, up
MK3, MK7 = _markt(3), _markt(7)
WD_DEP = np.array([D(d).weekday() for d in DEPS])
GRUPPEN = {"Marktbewegung aller Abflugtage": range(0, 6), "eigener Verlauf (letzte Änderung, Unruhe)": range(6, 11),
           "Preisstufen": range(11, 15), "Wochentag": range(15, 17)}


def nachbarn(ri, j, t):
    return [k for k in range(max(0, j - 15), min(NJ, j + 16)) if k != j and abs(DEPO[k] - DEPO[j]) <= 21 and OBS[ri, k, t]]


def extra(ri, j, t):
    p, nb = M[ri, j, t], nachbarn(ri, j, t)
    nb7 = [k for k in nb if t >= 7 and OBS[ri, k, t - 7]]
    d7 = LOGM[ri, nb7, t] - LOGM[ri, nb7, t - 7] if len(nb7) >= 3 else np.zeros(1)
    f = [MK3[0][ri, t], MK7[0][ri, t], MK3[1][ri, t], MK3[2][ri, t], float(d7.mean()), float(np.mean(d7 < -0.03))]     # Markt
    s, idx = M[ri, j, :t + 1], np.where(OBS[ri, j, :t + 1])[0]
    seit, groesse, anz = 30, 0.0, 0
    for a, b in zip(idx[::-1][1:], idx[::-1][:-1]):
        if s[a] != s[b]:
            if groesse == 0.0:
                seit, groesse = min(30, t - b), np.log(s[b] / s[a])
            anz += t - b < 14
        if t - a > 30:
            break
    rec = s[max(0, t - 14):]; rec = rec[~np.isnan(rec)]
    f += [np.log1p(seit), max(groesse, 0.0), min(groesse, 0.0), float(anz), np.log(p / rec.max())]                      # eigener Verlauf
    cur, own = (M[ri, nb, t] if nb else np.array([p])), s[~np.isnan(s)]
    f += [float(np.mean(cur < p)), np.log(p / cur.min()), float(len(set(own[own < p]))), float(p % 10 == 0)]           # Preisstufen
    return f + [float(WD_DEP[j] >= 4), float((T0 + td(t)).weekday() in (1, 2, 3))]                                      # Wochentag


# ---------------- Fälle wie in test.py ----------------
P.W = W
R = list(P._lowrows(hist, typ, ferien, lambda d0, we: True, ENDE))
IDX = [(ROUTES.index(r["route"]), DI[r["dep"]], (r["d0"] - T0).days) for r in R]
X, E = np.array([r["x"] for r in R]), np.array([extra(*k) for k in IDX])
Y, LOGTIEF, LL = np.array([float(r["low"]) for r in R]), np.array([r["s"] for r in R]), np.array([r["L"] for r in R])
D0 = np.array([k[2] for k in IDX])
WE = np.array([min(k[2] + W, DEPO[k[1]] - 1) for k in IDX])
DW = np.array([f"{r['route']}{D(r['dep']).isocalendar()[:2]}" for r in R])                    # Strecke + Abflugwoche
CS = [(c - T0).days for c in STARTS]
CUT = np.full(len(R), -1)
for ci, c in enumerate(CS):
    CUT[(D0 >= c) & (D0 < c + 7)] = ci
TEST, EINFACH = CUT >= 0, np.zeros(len(R))
lern = lambda ci: WE < CS[ci]


def prognose(A):
    """Vorhersage für alle Testfälle, je Stichtag nur aus Fällen gelernt, deren Ausgang davor bekannt war."""
    p, b, ws = np.full(len(Y), np.nan), np.full(len(Y), np.nan), {}
    for ci in range(len(CS)):
        lm, tm = lern(ci), CUT == ci
        ws[ci] = logit(A[lm], Y[lm])
        p[tm], b[tm] = sig(A[tm] @ ws[ci]), Y[lm].mean()
    return p, b, ws
skillw = lambda p, y, b: (lambda w: 1 - (w * (p - y) ** 2).sum() / (w * (b - y) ** 2).sum())
mittelw = lambda v: (lambda w: (w * v).sum() / w.sum())
fmt = lambda t: f"[{t[0]:+.3f}, {t[1]:+.3f}]"
pz = lambda t: f"[{t[0]:+.1%}, {t[1]:+.1%}]"

# =========================================== A. Treffsicherheit ===========================================
P0, B0, W0 = prognose(X)
m = TEST
one = np.ones(m.sum())
print(f"=== A. Treffsicherheit „binnen {W} Tagen > 3 % günstiger“ – {m.sum()} Testfälle, {len(CS)} Stichtage ===")
print(f"Modell heute: Brier-Skill {skillw(P0[m], Y[m], B0[m])(one):.3f}")
print(f"  95 % nur nach Abflugwoche gruppiert (wie test.py):   {fmt(boot2(skillw(P0[m], Y[m], B0[m]), DW[m], EINFACH[m]))}")
print(f"  95 % zweifach gruppiert (Abflugwoche × Stichtag):    {fmt(boot2(skillw(P0[m], Y[m], B0[m]), DW[m], CUT[m]))}")
drin = np.zeros(len(Y), bool)
for ci in range(len(CS)):
    drin |= (CUT == ci) & (LL >= LL[lern(ci)].min())
for name, mm in (("Vorlauf lag im Lernbereich", m & drin), ("Vorlauf kürzer als je gelernt", m & ~drin)):
    print(f"  {name:30s} n={mm.sum():5d}, Quote {Y[mm].mean():.2f}, Skill {skillw(P0[mm], Y[mm], B0[mm])(np.ones(mm.sum())):.3f} {fmt(boot2(skillw(P0[mm], Y[mm], B0[mm]), DW[mm], CUT[mm]))}")
print("Versuch                                              Skill   Differenz zu heute  [95 % zweifach]")
for name, A in ([("ohne Googles typischen Preis (heutiger Stand!)", X[:, OHNE_TYP]), ("nur Vorlaufzeit (3 Zahlen)", X[:, :3]),
                 ("nur Vorlaufzeit + Ferien", X[:, :4])]
                + [("+ " + g, np.hstack([X, E[:, list(c)]])) for g, c in GRUPPEN.items()] + [("+ alle Zusatzmerkmale", np.hstack([X, E]))]):
    p1 = prognose(A)[0]
    d = lambda w: skillw(p1[m], Y[m], B0[m])(w) - skillw(P0[m], Y[m], B0[m])(w)
    print(f"  {name:50s} {skillw(p1[m], Y[m], B0[m])(one):.3f}   {d(one):+.3f}  {fmt(boot2(d, DW[m], CUT[m]))}")
for q in (0.25, 0.5):
    f, f0 = np.full(len(Y), np.nan), np.full(len(Y), np.nan)
    for ci in range(len(CS)):
        lm, tm = lern(ci), CUT == ci
        f[tm], f0[tm] = np.minimum(0, X[tm][:, OHNE_TYP] @ qreg(X[lm][:, OHNE_TYP], LOGTIEF[lm], q)), np.quantile(LOGTIEF[lm], q)
    pin = lambda v: np.maximum(q * (LOGTIEF[m] - v[m]), (q - 1) * (LOGTIEF[m] - v[m]))
    d = lambda w: 1 - (w * pin(f)).sum() / (w * pin(f0)).sum()
    print(f"  Quantils-Regression des Tiefs, Quantil {q:<4}: Pinball-Skill ggü. festem Quantil {d(one):+.3f} {fmt(boot2(d, DW[m], CUT[m]))}")
    if q == 0.25:
        QZIEL = np.exp(f)

# =========================================== B. Kaufregeln ===========================================
def frist_tag(ri, j, t0):
    return min(t0 + W, DEPO[j] - 1, max(DEPO[j] - 14, t0 + 1))


def kauf(ri, j, t0, regel, fest=False):
    """Preis bei Kauf ÷ Startpreis − 1. regel(t, n, preis, startpreis) → True = kaufen. Spätestens am Fensterende bzw.
    14 Tage vor Abflug. fest=False: wie test.py (letzter beobachteter Tag); fest=True: fester Kalendertag, fehlt dort der
    Preis, zählt der nächste beobachtete Tag vor Abflug."""
    s, dep = M[ri, j], DEPO[j]
    tage = [t for t in range(t0, min(t0 + W, dep - 1) + 1) if OBS[ri, j, t]]
    T = frist_tag(ri, j, t0)
    for t in tage:
        n = t - t0
        if fest and t >= T:
            return s[t] / s[t0] - 1
        if regel(t, n, s[t], s[t0]) or (not fest and (t == tage[-1] or (dep - t <= 14 and n > 0))):
            return s[t] / s[t0] - 1
    for t in range(T, min(dep, ND)):
        if OBS[ri, j, t]:
            return s[t] / s[t0] - 1
    return np.nan


# gestapelte Horizonte: „fällt der Preis binnen h Tagen (bis zur Frist) noch > 3 %?“ und erwartete Änderung nach h Tagen
HS, st = [1, 2, 3, 5, 7, 10, 14], []
for (ri, j, t), x in FEAT.items():
    if DEPO[j] - t < 16:
        continue
    for h in HS:
        e = t + h
        if e > ND - 1 or e > DEPO[j] - 14:
            continue
        seg = M[ri, j, t + 1:e + 1]; seg = seg[~np.isnan(seg)]
        if len(seg) >= max(1, int(0.6 * h)):
            st.append(np.concatenate([x[OHNE_TYP], [np.log(h), np.log(h) ** 2, np.log(h) * x[1], e, seg.min() < 0.97 * M[ri, j, t], np.log(seg[-1] / M[ri, j, t])]]))
st = np.array(st)
AH, HEND, HY, HV = st[:, :12], st[:, 12], st[:, 13], st[:, 14]
hrow = lambda x, h: np.concatenate([x[OHNE_TYP], [np.log(max(h, 1)), np.log(max(h, 1)) ** 2, np.log(max(h, 1)) * x[1]]])
WH = {ci: logit(AH[HEND < c], HY[HEND < c]) for ci, c in enumerate(CS)}
VH = {ci: np.linalg.solve(AH[HEND < c].T @ AH[HEND < c] + 20 * np.eye(12), AH[HEND < c].T @ HV[HEND < c]) for ci, c in enumerate(CS)}

WI = np.where(TEST & (P0 >= P.P_WAIT) & (LL >= 21))[0]


def regeln(i):
    ri, j, t0 = IDX[i]
    w, wh, vh, T, z = W0[CUT[i]], WH[CUT[i]], VH[CUT[i]], frist_tag(ri, j, t0), {"t": None, "p": None}
    tief_vorher = np.nanmin(M[ri, j, :t0 + 1])

    def senkung_dann(k):
        def f(t, n, p, p0):
            if z["t"] is None and p < p0 * 0.97:
                z["t"], z["p"] = t, p
            return z["t"] is not None and (p < z["p"] * 0.97 or t - z["t"] >= k)
        return f

    def viertel(t, n, p, p0):
        cur = M[ri, nachbarn(ri, j, t), t]
        return n > 0 and len(cur) >= 3 and p <= np.percentile(cur, 25)
    return z, {
        "sofort kaufen": lambda t, n, p, p0: True,
        "blind bis zur Frist warten": lambda t, n, p, p0: False,
        "Modell heute, täglich neu (Schwelle 60 %)": lambda t, n, p, p0: sig(FEAT[(ri, j, t)] @ w) < P.P_WAIT,
        "erste Senkung > 3 %": lambda t, n, p, p0: p < p0 * 0.97,
        "Zielpreis −10 % vom Startpreis": lambda t, n, p, p0: p <= p0 * 0.90,
        "Zielpreis −20 % vom Startpreis": lambda t, n, p, p0: p <= p0 * 0.80,
        "Zielpreis = 25-%-Quantil des erwarteten Tiefs": lambda t, n, p, p0: n > 0 and p <= p0 * QZIEL[i],
        "bisheriges Tief dieses Abflugtags erreicht": lambda t, n, p, p0: n > 0 and p <= tief_vorher and p < p0,
        "unteres Viertel der Nachbar-Abflugtage (Preisstufe)": viertel,
        "nach Senkung noch 4 Tage auf weitere warten": senkung_dann(4),
        "Hazard: P(weitere Senkung bis Frist) < 30 %, nach Senkung": lambda t, n, p, p0: p < p0 * 0.97 and sig(hrow(FEAT[(ri, j, t)], T - t) @ wh) < 0.3,
        "Erwartungswert: kein Tag mit erwartet niedrigerem Preis": lambda t, n, p, p0: n > 0 and min(hrow(FEAT[(ri, j, t)], h) @ vh for h in range(1, max(2, T - t + 1))) > -0.005,
    }


erg = collections.defaultdict(lambda: np.full(len(WI), np.nan))
for k, i in enumerate(WI):
    z, rg = regeln(i)
    for name, f in rg.items():
        z["t"] = None
        erg[name][k] = kauf(*IDX[i], f)
    ri, j, t0 = IDX[i]
    erg["Orakel: Tiefstpreis bis zur Frist (nicht erreichbar)"][k] = np.nanmin(M[ri, j, t0:frist_tag(ri, j, t0) + 1]) / M[ri, j, t0] - 1
blind, dw, cu = erg["blind bis zur Frist warten"], DW[WI], CUT[WI]
xmas = np.array([D("2026-12-19") <= D(R[i]["dep"]) <= D("2027-01-11") for i in WI])
tage = collections.defaultdict(list)
for k, i in enumerate(WI):
    tage[IDX[i][:2]].append(blind[k])
print(f"\n=== B. Kaufregeln auf den {len(WI)} Fällen mit Rat „abwarten“ ({len(tage)} Abflugtage, davon {len({IDX[i][:2] for i, x in zip(WI, xmas) if x})} in den Weihnachtsferien) ===")
print(f"{'Regel':58s} {'bezahlt':>8s}  {'95 % zweifach':>17s}  {'ggü. blind':>10s}  {'95 % zweifach':>17s}   je Stichtag 09.11.–07.12.")
for name, v in erg.items():
    je = " ".join(f"{v[cu == c].mean():+5.0%}" for c in sorted(set(cu)))
    print(f"{name:58s} {v.mean():+8.1%}  {pz(boot2(mittelw(v), dw, cu)):>17s}  {np.mean(v - blind):+10.1%}  {pz(boot2(mittelw(v - blind), dw, cu)):>17s}   {je}")
fest = np.array([kauf(*IDX[i], lambda *a: False, fest=True) for i in WI])
print(f"blind warten: nur nach Abflugwoche gruppiert {pz(boot2(mittelw(blind), dw, np.zeros(len(WI))))} (so rechnet test.py) | je Abflugtag gleich gewichtet "
      f"{np.mean([np.mean(v) for v in tage.values()]):+.1%} | mit festem Fristtag statt letztem beobachteten Tag {np.nanmean(fest):+.1%}")

# =========================================== C. Gesamtstrategie ===========================================
ab21 = LL >= 21
ERTRAG = np.full(len(Y), np.nan)                              # blindes Warten für jeden Fall ab 21 Tagen (auch Lernfälle)
for i in np.where(ab21)[0]:
    ERTRAG[i] = kauf(*IDX[i], lambda *a: False)
FI = np.where(TEST & ab21)[0]
dw, cu, pay, pp = DW[FI], CUT[FI], ERTRAG[FI], P0[FI]
raster, wf = [0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7], np.zeros(len(Y))
for ci in range(len(CS)):                                     # Schwelle je Stichtag nur aus Lernfällen wählen
    lm, tm = lern(ci) & ab21, (CUT == ci) & ab21
    th = raster[int(np.argmin([np.where(sig(X[lm] @ W0[ci]) >= t, ERTRAG[lm], 0).mean() for t in raster]))]
    wf[tm] = np.where(P0[tm] >= th, ERTRAG[tm], 0)
PL = prognose(X[:, :3])[0][FI]
heute = np.where(pp >= P.P_WAIT, pay, 0)
print(f"\n=== C. Gesamtstrategie über ALLE {len(FI)} Testfälle ab 21 Tagen Vorlauf (wer nicht wartet, zahlt den Startpreis) ===")
print(f"{'Strategie':50s} {'wartet':>7s}  {'je Fall':>8s}  {'95 % zweifach':>17s}  {'ggü. heute':>10s}  {'95 % zweifach':>17s}")
for name, v, anteil in (("immer sofort kaufen", np.zeros(len(FI)), 0.0), ("immer blind warten", pay, 1.0),
                        ("Modell heute, abwarten ab 60 %", heute, np.mean(pp >= 0.6)),
                        ("Modell heute, abwarten ab 50 % (im Nachhinein)", np.where(pp >= 0.5, pay, 0), np.mean(pp >= 0.5)),
                        ("Schwelle je Stichtag aus Lerndaten gewählt", wf[FI], np.mean(wf[FI] != 0)),
                        ("Modell nur aus Vorlaufzeit, abwarten ab 60 %", np.where(PL >= 0.6, pay, 0), np.mean(PL >= 0.6)),
                        ("Faustregel: warten bei 21–45 Tagen Vorlauf", np.where(LL[FI] <= 45, pay, 0), np.mean(LL[FI] <= 45))):
    print(f"{name:50s} {anteil:7.1%}  {v.mean():+8.2%}  {pz(boot2(mittelw(v), dw, cu)):>17s}  {np.mean(v - heute):+10.2%}  {pz(boot2(mittelw(v - heute), dw, cu)):>17s}")

# =========================================== D. Last Minute ===========================================
reihen = collections.defaultdict(dict)                        # (Quelle, Strecke, Abflug) → {Tag: Preis}
for ri, r in enumerate(ROUTES):
    for j in range(NJ):
        reihen[("HAM", r, DEPS[j])] = {int(t): M[ri, j, t] for t in np.where(OBS[ri, j])[0]}
if os.path.exists(os.path.join(HIER, "alle_lpa_strecken.csv")):
    roh = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in rd("alle_lpa_strecken.csv"):
        if x["quelle"] == "ryanair":
            roh[("Ryanair", x["strecke"], x["abflug"])][(D(x["beobachtet"]) - T0).days].append(float(x["preis_eur"]))
    for k, v in roh.items():
        reihen[k] = {t: min(p) for t, p in v.items()}


def lm_zeile(name, wahl):
    print(name)
    for L0 in (14, 7):
        teile = []
        for L1 in (l for l in (7, 3, 2, 1) if l < L0):
            v, g1, g2 = [], [], []
            for (q, r, dep), s in reihen.items():
                d = (D(dep) - T0).days
                a = s.get(d - L0)
                b = s.get(d - L1) or (L1 > 1 and (s.get(d - L1 - 1) or s.get(d - L1 + 1)))
                if wahl(q, r) and a and b:
                    v.append(b / a - 1); g1.append(r); g2.append(dep)
            v = np.array(v)
            teile.append(f"→ {L1} T.: {v.mean():+.0%} {pz(boot2(mittelw(v), g1, g2)) if len(v) >= 8 else '[zu wenig]'} n={len(v)}/{len(set(g2))} Abflugtage")
        print(f"  ab {L0:2d} Tagen vorher  " + " | ".join(teile))


print("\n=== D. Last Minute: Preis später ÷ Preis am Starttag − 1 (95 % zweifach: Strecke × Abflugtag; alles Abflüge 14.12.–13.01.) ===")
lm_zeile("HAM → LPA", lambda q, r: q == "HAM" and r == "HAM-LPA")
lm_zeile("LPA → HAM", lambda q, r: q == "HAM" and r == "LPA-HAM")
lm_zeile("Ryanair-Strecken nach LPA", lambda q, r: q == "Ryanair" and r.endswith("-LPA"))
lm_zeile("Ryanair-Strecken ab LPA", lambda q, r: q == "Ryanair" and r.startswith("LPA-"))
print(f"\nLaufzeit {time.time() - ZEIT:.1f} s")
