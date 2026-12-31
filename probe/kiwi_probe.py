"""Gegenprobe Kofferpreis: gerechnet (Flug + Koffer je Fluggesellschaft) gegen Kiwis eigenen Preis mit Koffer für denselben Tag. Nur lesen."""
import collections, statistics as S, sys, time
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from radar import kiwi

t = date.today()
iso = lambda k: (t + timedelta(days=k)).isoformat()


def cal(o, d, a, b, bag):
    g = kiwi._post("useQuickNavPricesQuery", kiwi.Q, kiwi._vars(o, d, a, b, True, bag), "itineraryPriceGraph", "ItineraryPriceGraph")
    time.sleep(1)
    return {p["date"][:10]: float(p["price"]["roundedAmount"]) for p in g.get("prices") or [] if (p.get("price") or {}).get("roundedAmount")}


A, W = [], collections.Counter()
for r in ("HAJ-LPA LPA-HAJ HAJ-AGP AGP-HAJ HAJ-BCN BCN-HAJ HAJ-PMI PMI-HAJ HAJ-FUE HAJ-TFS HAM-LPA LPA-HAM HAM-AGP AGP-LPA LPA-AGP HAM-STN STN-LPA LPA-STN STN-LBC "
          "LBC-AGP HAM-MAD MAD-LPA LPA-MAD HAM-DUB DUB-LPA LPA-BCN BCN-LPA BGY-LPA LPA-ALC ALC-LBC").split():
    o, d = r.split("-")
    try:
        smp = kiwi._bag(kiwi._offers(o, d, iso(14), iso(44)))                # Stichprobe wie im Radar
        time.sleep(1)
        for lo in (32, 94):
            got, fl, L, n = kiwi._month(o, d, iso(lo), iso(lo + 30))
            time.sleep(1)
            real, res = cal(o, d, iso(lo), iso(lo + 30), 1), []
            for k in got.keys() & real.keys():
                fs = fl.get(k) or [[got[k], "", "", "", "", 0, ""]]
                c = [f[0] + b[0] for f in fs if (b := smp.get(f[1]) or smp.get(""))]
                if c:
                    res.append(min(c) - real[k])
                    A.append((min(c), real[k], r, k))
            if res:
                print(f"{r} ab Tag {lo}: {len(res)} Tage, Abweichung Median {S.median(res):+.0f} €, größte {max(res, key=abs):+.0f} €", flush=True)
    except Exception as e:
        print(r, type(e).__name__, str(e)[:120])
x = [a - b for a, b, *_ in A]
print(f"GESAMT {len(x)} Tage: Median {S.median(x):+.1f} €, genau (±3 €) {sum(abs(v) <= 3 for v in x) / len(x):.0%}, ±10 € {sum(abs(v) <= 10 for v in x) / len(x):.0%}, ±20 € {sum(abs(v) <= 20 for v in x) / len(x):.0%}, mittlerer Fehler {S.mean(abs(v) for v in x):.1f} €")
print("größte Fehler", sorted(A, key=lambda y: -abs(y[0] - y[1]))[:8])
