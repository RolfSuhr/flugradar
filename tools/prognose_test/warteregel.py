"""Prüfung der Warte-Regel („Abwarten bis 14 Tage vor Abflug“) – nur Python + numpy, Daten wie test2.py.
1 Regel an jeweils ausgelassenen Abflugwochen (die Woche war beim Festlegen unbekannt)  2 nach heutigem Preis
3 andere Fristen auf denselben Fällen – Kandidat: 10 statt 14 Tage; umstellen erst, wenn der Bereich der Differenz die Null ausschließt
  und mindestens 10 Abflugwochen vorliegen.  Bereiche: 95 %, zweifach gruppiert (Abflugwoche × Beobachtungswoche)."""
import collections, csv
from datetime import date, timedelta
import numpy as np
import prognose as P

D, FR = date.fromisoformat, P.FRIST
hist = collections.defaultdict(lambda: collections.defaultdict(dict))
for x in csv.DictReader(open("preise.csv", encoding="utf-8")):
    hist[x["strecke"]][x["abflug"]][x["beobachtet"].replace("-", "")] = float(x["preis_eur"])
ENDE = P._data_end(hist)
mittel = lambda v: (lambda w: (w * v).sum() / w.sum())
proz = lambda ci: f"[{100 * ci[0]:+.0f}, {100 * ci[1]:+.0f}]"


def faelle(route, frist, lo=29, hi=100):
    """(Abflug, Beobachtungstag, Vorlauf, Preis, Preis am Fristtag) – Fristpreis höchstens 3 Tage nach dem Fristtag, wie in prognose.py"""
    for dep, obs in hist[route].items():
        dd = D(dep)
        if dd - timedelta(days=frist) > ENDE:
            continue
        pm = {P._dt(k): v for k, v in obs.items()}
        z = [d for d in pm if dd - timedelta(days=frist) <= d < dd - timedelta(days=max(0, frist - 4))]
        for d0, p in pm.items():
            if z and lo <= (dd - d0).days <= hi:
                yield dep, d0, (dd - d0).days, p, pm[min(z)]


wo = lambda d: d.isocalendar()[:2]
for r in ("HAM-LPA", "LPA-HAM"):
    F = sorted(faelle(r, FR, 21), key=lambda x: (wo(D(x[0])), x[0], x[1]))
    if not F:
        continue
    wochen, regel, wartet = sorted({wo(D(x[0])) for x in F}), [], 0
    for w in wochen:
        rest = {r: {dep: o for dep, o in hist[r].items() if wo(D(dep)) != w}}
        bins = [b for b in P.wait_record(rest, ENDE).get(r, {}).get("bins", []) if b["ok0"]]      # ok0: ohne die Reichweiten-Grenze
        for dep, d0, L, p, e in (x for x in F if wo(D(x[0])) == w):
            ja = any(b["lo"] <= L <= b["hi"] for b in bins)
            wartet += ja
            regel.append(e / p - 1 if ja else 0.0)
    alle, regel = np.array([x[4] / x[3] - 1 for x in F]), np.array(regel)
    ga, gb = [wo(D(x[0])) for x in F], [wo(x[1]) for x in F]
    print(f"\n=== {r}: {len(F)} Fälle, {len({x[0] for x in F})} Abflugtage, {len(wochen)} Abflugwochen ===")
    for name, v in ((f"Regel (wartet in {wartet / len(F):.0%})", regel), ("immer warten", alle)):
        je = " ".join(f"{100 * v[[g == w for g in ga]].mean():+4.0f}" for w in wochen)
        print(f"  {name:28s} {100 * v.mean():+6.1f} % je Fall {proz(P._boot2(mittel(v), ga, gb))} | je Abflugwoche {je}")
    print("  nach heutigem Preis (29–100 Tage vorher):")
    for lo, hi in ((0, 80), (80, 110), (110, 140), (140, 180), (180, 250), (250, 9999)):
        q = [x for x in F if x[2] >= 29 and lo <= x[3] < hi]
        if len(q) >= 30:
            v = np.array([x[4] / x[3] - 1 for x in q])
            print(f"    {lo:4d}–{hi:4d} €: {100 * v.mean():+6.1f} % {proz(P._boot2(mittel(v), [wo(D(x[0])) for x in q], [wo(x[1]) for x in q]))} günstiger {np.mean(v < -.0001):.0%} (n={len(q)})")
    K = [21, 14, 10, 7, 5, 3]
    je = {k: {(x[0], x[1]): x[4] / x[3] - 1 for x in faelle(r, k)} for k in K}
    gem = sorted(set.intersection(*[set(v) for v in je.values()]))
    if len(gem) >= 50:
        print(f"  andere Fristen, gleiche {len(gem)} Fälle, {len({g[0] for g in gem})} Abflugtage (Differenz zu {FR} Tagen):")
        ga, gb = [wo(D(g[0])) for g in gem], [wo(g[1]) for g in gem]
        for k in K:
            v, d = np.array([je[k][g] for g in gem]), np.array([je[k][g] - je[FR][g] for g in gem])
            print(f"    {k:2d} Tage vorher: {100 * v.mean():+6.1f} % | Differenz {100 * d.mean():+5.1f} {proz(P._boot2(mittel(d), ga, gb))}")
