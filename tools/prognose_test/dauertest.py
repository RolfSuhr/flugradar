"""Lernt der Radar dauerhaft richtig weiter? Künstliche Preiswelten, deren Wahrheit bekannt ist – nur Python + numpy, neben prognose.py starten.
A Welten ohne Muster: wie oft behauptet die Warte-Bilanz trotzdem „belegt“ (Fehlalarm)? Dazu: erkennt sie ein echtes −25-%-Muster?
B 16 Monate Woche für Woche: Winter-Hinflüge fallen, Sommer-Hinflüge steigen, Rückflüge ohne Richtung – merkt sie, wenn es sich dreht?
C Rechenzeit mit 15 Monaten Daten. Vor jeder Änderung an wait_record / _belegt laufen lassen (rund 5 Minuten)."""
import collections, time
from datetime import date, timedelta as td
import numpy as np
import prognose as P

rund = lambda p, s: float(max(35, round(p / s) * s))


def welt(rng, wochen, effekt, welle, abflug, schock, weit=225):
    """Marktwelle (Zufallsgang je Tag), Trend je Abflugtag, Schock je Abflugwoche; effekt = Änderung von 100 auf 14 Tage vorher (log)."""
    S, n, H = date(2026, 3, 1), wochen * 7, {}
    m, sw = np.cumsum(rng.normal(0, welle, n + weit + 30)), rng.normal(0, schock, wochen + 1)
    for k in range(n):
        dd, tr, z, o = S + td(days=weit + 1 + k), rng.normal(0, abflug) + sw[k // 7], 0.0, {}
        for L in range(weit, 10, -1):
            z = .9 * z + rng.normal(0, .03)
            if rng.random() < .4:
                continue
            d = dd - td(days=L)
            o[d.strftime("%Y%m%d")] = rund(200 * np.exp(m[(d - S).days] + effekt * (100 - max(min(L, 100), 14)) / 86 + tr * (weit - max(L, 14)) / (weit - 14) + z), 5)
        H[dd.isoformat()] = o
    return {"X-Y": H}, S + td(days=weit + 1 + n - 1 - 14)


winter = lambda d: d.month in (11, 12, 1, 2)


def jahre(start, ende, seed):
    rng, n = np.random.default_rng(seed), (ende - start).days
    H, w = {"HAM-LPA": {}, "LPA-HAM": {}}, np.cumsum(rng.normal(0, .012, n + 1))
    w -= np.linspace(0, w[-1], len(w))
    for r in H:
        for k in range(1, n + 331):
            dd, base, tag, z, o = start + td(days=k), rng.uniform(120, 320), rng.normal(0, .10), 0.0, {}
            for L in range(330, 0, -1):
                d, z = dd - td(days=L), .93 * z + rng.normal(0, .035)
                if d < start or d > ende or rng.random() > .7:
                    continue
                f = (-.45 if winter(dd) else .28) * (100 - max(L, 14)) / 86 if r == "HAM-LPA" and L < 100 else 0.0
                o[d.strftime("%Y%m%d")] = rund(base * np.exp(f + tag * (100 - min(L, 100)) / 100 + z + w[(d - start).days]), 10)
            if o:
                H[r][dd.isoformat()] = o
    return H


if __name__ == "__main__":
    print("A. Fehlalarm je Vorlauf | echtes −25-%-Muster erkannt (43–100 Tage)")
    for name, (we, ab, sc) in {"mittel": (.012, .15, .10), "unruhig": (.015, .25, .18)}.items():
        for k in (5, 8, 16):
            rng, Z, T = np.random.default_rng(5), {}, []
            for _ in range(25):
                H, t = welt(rng, k, 0.0, we, ab, sc)
                for b in P.wait_record(H, t).get("X-Y", {}).get("bins", []):
                    Z.setdefault(f"{b['lo']}–{b['hi']}", []).append(b["ok0"])
                H, t = welt(rng, k, -.29, we, ab, sc)
                T += [b["ok0"] for b in P.wait_record(H, t).get("X-Y", {}).get("bins", []) if 43 <= b["lo"] <= 71]
            print(f"  {name:8s} {k:2d} Abflugwochen:", ", ".join(f"{b} {np.mean(v):.0%}" for b, v in Z.items()), f"| erkannt {np.mean(T):.0%}", flush=True)
    S, E = date(2026, 10, 8), date(2028, 2, 28)
    H = jahre(S, E, 3)
    print("B. Anteil „Abwarten“ | Hinflug fällt wirklich | Hinflug steigt (falsch) | Rückflug ohne Muster (falsch)")
    M, t = collections.OrderedDict(), date(2026, 12, 28)
    while t <= E:
        lim, c = t.strftime("%Y%m%d"), {}
        roh = P._wait_rows({r: {d: {k: v for k, v in o.items() if k <= lim} for d, o in m.items() if (date.fromisoformat(d) - t).days <= P.FRIST} for r, m in H.items()}, t)
        for L in range(29, 101, 3):
            dd = t + td(days=L)
            k = dd - td(days=dd.weekday() - 3)            # je Abflugwoche, wie in build.py
            if k not in c:
                c[k] = P.wait_record(None, t, k, roh)
            for r in H:
                w = c[k].get(r)
                b = next((b for b in P.wait_fuer(w, dd)["bins"] if b["lo"] <= L <= b["hi"]), None) if w else None
                art = "offen" if r == "LPA-HAM" else "fällt" if winter(dd) else "steigt"
                M.setdefault(t.strftime("%Y-%m"), collections.Counter())[(art, bool(b and b["ok"]))] += 1
        t += td(days=7)
    q = lambda c, a: f"{c[(a, True)]:3d} von {c[(a, True)] + c[(a, False)]:3d}" if c[(a, True)] + c[(a, False)] else "     –     "
    for k, c in M.items():
        print(f"  {k} | {q(c, 'fällt')} | {q(c, 'steigt')} | {q(c, 'offen')}")
    t0 = time.time()
    P.train(H, {}, set()), P.train_low(H, {}, set()), P.backtest_low(H, {}, set()), P.wait_record(H, E)
    print(f"C. {sum(len(o) for m in H.values() for o in m.values()):,} Preise: Lernen und Prüfen in {time.time() - t0:.0f} s")
