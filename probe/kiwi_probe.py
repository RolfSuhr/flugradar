"""Probelauf Papa-Reiter: neuer Kiwi-Weg (Strecken ab/nach Hannover, Kofferpreise, einmal Umsteigen) auf einer Kopie der Ablage.
Schreibt nichts zurück, gibt die Daten gepackt im Protokoll aus."""
import base64, collections, gzip, json, sys, time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).parent.parent))
from radar import config as C, kiwi, plan, routes
from radar.store import State, now_iso

store = Path("store")
today, ts = datetime.now(ZoneInfo(C.TZ)).date(), now_iso()
sub = routes.load(store)
hubs, P = routes.hubs(sub), routes.papa(sub)
print("Netz v", sub["v"], "Städte ab Hannover", len(P), "Papa-Strecken", len(routes.papa_pairs(P)))
WAHL = {"Málaga", "Barcelona", "Mallorca", "Lissabon", "Madeira", "Teneriffa", "Fuerteventura", "Lanzarote", "Alicante", "London", "Amsterdam", "Frankfurt", "Färöer", "Glasgow"}
PP = routes.papa_pairs([h for h in P if h["n"] in WAHL])
st = State(store)
need = plan.sam_groups(plan.groups(hubs, sub), hubs)[1]
nb = {a for h in hubs if h["name"] in WAHL | {"Madrid", "Dublin", "Rom", "Mailand"} for a in h["airports"]}
teil = {p for p in need if set(p) & nb}
C.H_RET = C.H_OUT = C.H_HOP = 124
kiwi.LEG_RUN = 700
rows, stats, t0 = [], {}, time.time()
kiwi.legs(st, sorted(teil), rows, ts, today, stats, PP)
print("Ergebnis", stats, f"{time.time() - t0:.0f} s, LM-Zeilen {len(rows)}")
F = st.flags["kiwi_legs"]
print("Fehlerfenster", F.get("bad"))

print("== Vollständig? Angebote gegen Kalender (Fenster 2), nur Strecken mit weniger als 50 Angeboten")
fehlt = collections.Counter()
for o, d in sorted(PP)[::2]:
    a, b = (datetime.fromordinal(today.toordinal() + k).date().isoformat() for k in (32, 62))
    try:
        got, fl, L, n = kiwi._month(o, d, a, b)
        time.sleep(1)
        cal = kiwi._graph(o, d, a, b, True)
        time.sleep(1)
    except Exception as e:
        print(o, d, type(e).__name__, str(e)[:100])
        continue
    diff = [round(got[k] - cal[k]) for k in got.keys() & cal.keys()]
    print(f"{o}-{d}: {len(L)} Angebote, Tage {len(got)}/{len(cal)}, fehlen {sorted(cal.keys() - got.keys())[:4]}, zu viel {sorted(got.keys() - cal.keys())[:3]}, Abweichung {collections.Counter(diff).most_common(3)}")
    if n == 1:
        fehlt["fehlt"] += len(cal.keys() - got.keys()); fehlt["da"] += len(got.keys() & cal.keys())
print("Summe ohne Kalender-Ergänzung:", dict(fehlt))

ks = {f"{o}-{d}" for o, d in PP}
px = {k: {q: e[q] for q in ("k", "u") if q in e} for k, e in st.px.items() if k.split("|")[0] in ks or "u" in e}
z = base64.b64encode(gzip.compress(json.dumps({"px": px, "bags": st.flags["bags"], "F": F, "sub": sub}, ensure_ascii=False, separators=(",", ":")).encode(), 9)).decode()
print("DATEN-ANFANG", len(px), len(z))
for i in range(0, len(z), 4000):
    print("D:" + z[i:i + 4000])
print("DATEN-ENDE")
