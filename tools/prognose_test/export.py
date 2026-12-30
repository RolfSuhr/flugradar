"""Daten für die Prognose-Tests aus der Datenablage holen. Start im Projektordner:
  git worktree add store origin/data          # oder: git clone --branch data … store
  python tools/prognose_test/export.py store /tmp/ptest && cd /tmp/ptest && python test2.py && python warteregel.py && python dauertest.py
Schreibt preise.csv, typische_preise.csv, ferientage.csv, alle_lpa_strecken.csv, geprueft_ohne_flug.csv, prognose.py (= radar/predict.py) und die Tests."""
import collections, csv, glob, gzip, shutil, sys
from datetime import date
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent.parent))
from radar import holidays, predict           # noqa: E402
from radar.store import State                 # noqa: E402

store, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
st, DIR = State(store), ("HAM-LPA", "LPA-HAM")


def w(name, head, rows):
    with open(out / name, "w", newline="") as f:
        c = csv.writer(f)
        c.writerow(head)
        n = sum(1 for r in rows if c.writerow(r))
    print(name, n, "Zeilen")


iso = lambda k: f"{k[:4]}-{k[4:6]}-{k[6:]}"
w("preise.csv", ["strecke", "abflug", "beobachtet", "preis_eur"],
  ((r, d, iso(k), v) for r in DIR for d, o in sorted(st.hist.get(r, {}).items()) for k, v in sorted(o.items()) if v))
typ = {(r, d): v for r in DIR for d, v in st.typ.get(r, {}).items() if v}     # Stand heute, nicht damals → nur zum Vergleich
typ.update({tuple(k.split("|")): e["i"][3] for k, e in st.px.items() if e.get("i") and e["i"][3] and k.split("|")[0] in DIR})
w("typische_preise.csv", ["strecke", "abflug", "typischer_preis_eur"], ((r, d, v) for (r, d), v in sorted(typ.items())))
w("ferientage.csv", ["datum"], ([d] for d in sorted(predict.holiday_days(holidays.load(store, date.today())))))
Q, ser = {"g": "google", "s": "google_kalender", "b": "google_browser", "r": "ryanair", "k": "kiwi"}, {}
for f in sorted(glob.glob(str(store / "obs/**/*.csv.gz"), recursive=True)):
    for x in csv.DictReader(gzip.open(f, "rt")):
        if x["src"] in Q and "LPA" in (x["o"], x["d"]):                     # Preis leer = geprüft, kein Direktflug → eigene Datei
            k = (f"{x['o']}-{x['d']}", x["day"], x["ts"][:10], Q[x["src"]])
            p = float(x["min"]) if x["min"] else None
            ser[k] = p if ser.get(k) is None else min(ser[k], p) if p is not None else ser[k]
K = ["strecke", "abflug", "beobachtet", "quelle"]
w("alle_lpa_strecken.csv", [*K, "preis_eur"], ((*k, v) for k, v in sorted(ser.items()) if v is not None))
w("geprueft_ohne_flug.csv", K, (k for k, v in sorted(ser.items()) if v is None))
shutil.copy(HIER.parent.parent / "radar" / "predict.py", out / "prognose.py")
for f in ("test2.py", "warteregel.py", "dauertest.py"):
    shutil.copy(HIER / f, out / f)
