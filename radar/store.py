"""Datenablage im Branch `data`: Zustand (aktuelle Preise) + unveränderliche Beobachtungen."""
import csv, gzip, io, json
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ["ts", "src", "o", "d", "day", "min", "al", "n", "p2", "dep"]   # min leer = geprüft, kein Direktflug · p2 = zweitgünstigster Preis · dep = Abflugzeit des günstigsten


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _rj(p, default):
    if not p.exists():
        return default
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def _wj(p, obj):
    """Erst vollständig daneben schreiben, dann ersetzen – ein abgebrochener Lauf hinterlässt nie eine halbe Datei."""
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + ".neu")
    with gzip.open(t, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    t.replace(p)


def hist_n(h):
    """Anzahl gelernter Preise (Strecke × Abflugtag × Beobachtungstag) – darf nie kleiner werden."""
    return sum(len(o) for m in h.values() for o in m.values())


class State:
    """px: aktuelle Flüge je Strecke+Tag (g = Google, r = Ryanair); hist: Tagesminimum je Abruftag."""

    def __init__(self, store: Path):
        self.dir = Path(store) / "state"
        self.px = _rj(self.dir / "prices.json.gz", {}).get("px", {})
        self.hist = self._hist()
        self.ladder = _rj(self.dir / "ladder.json.gz", {})    # Preisstufen je Strecke/Airline: {preis: anzahl}
        self.typ = _rj(self.dir / "typ.json.gz", {})     # Googles üblicher Preis je Strecke+Tag (bleibt fürs Lernen)
        self.flags = _rj(self.dir / "flags.json.gz", {})  # einmalige Reparaturen

    def _hist(self):
        """Preisverläufe laden – die Grundlage allen Lernens. Fehlt oder schrumpft die Datei, aus dem letzten Wochenstand ergänzen."""
        try:
            h = _rj(self.dir / "hist.json.gz", {})
        except (OSError, EOFError, ValueError):
            h = {}
        for p in sorted((self.dir.parent / "archive").glob("hist-*.json.gz"), reverse=True):
            try:
                a = _rj(p, {})
            except (OSError, EOFError, ValueError):           # Sicherung selbst unlesbar → die Woche davor
                continue
            if hist_n(h) < hist_n(a):
                print(f"[hist] WARNUNG: {hist_n(h)} Preise statt mindestens {hist_n(a)} – ergänze aus {p.name}")
                for r, m in a.items():
                    for d, o in m.items():
                        h.setdefault(r, {})[d] = {**o, **h.get(r, {}).get(d, {})}
            break
        return h

    def _archiv(self, today):
        """Je Kalenderwoche ein Sicherungsstand der Preisverläufe, die letzten 8 bleiben."""
        y, w, _ = datetime.fromisoformat(today).isocalendar()
        A = self.dir.parent / "archive"
        p = A / f"hist-{y}-{w:02d}.json.gz"
        if not p.exists():
            _wj(p, self.hist)
            for x in sorted(A.glob("hist-*.json.gz"))[:-8]:
                x.unlink()

    def save(self, today: str):
        self._archiv(today)
        # Vergangene Tage aufräumen (Historie bleibt fürs Lernen)
        self.px = {k: v for k, v in self.px.items() if k.rsplit("|", 1)[1] >= today}
        _wj(self.dir / "prices.json.gz", {"v": 1, "px": self.px})
        _wj(self.dir / "hist.json.gz", self.hist)
        _wj(self.dir / "ladder.json.gz", self.ladder)
        _wj(self.dir / "typ.json.gz", self.typ)
        _wj(self.dir / "flags.json.gz", self.flags)

    def add_ladder(self, route, flights):
        """Jeder gesehene Preis einer Airline = mögliche Tarifstufe."""
        for f in flights:
            lad = self.ladder.setdefault(route, {}).setdefault(f["al"], {})
            k = str(int(round(f["p"])))
            lad[k] = lad.get(k, 0) + 1

    def put_google(self, ts, o, d, day, flights):
        e = self.px.setdefault(f"{o}-{d}|{day}", {})
        e["g"] = [ts, [[f["p"], f["al"], f["fn"], f["dep"], f["arr"], f["dur"], f["an"]] for f in flights[:8]]]

    def repair_outage(self, store, since):
        """Einmalig: leere Google-Ergebnisse ab `since` (Quelle lieferte keine Flüge) durch die letzte echte
        Beobachtung aus obs/ ersetzen – Preis + Airline, ohne Uhrzeiten. Ihr Alter bleibt sichtbar."""
        key = f"outage:{since}"
        if self.flags.get(key):
            return
        last = {}
        for p in sorted((Path(store) / "obs").glob("*/*/*.csv.gz")):
            with gzip.open(p, "rt", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["src"] == "g" and r["min"]:
                        last[f"{r['o']}-{r['d']}|{r['day']}"] = (r["ts"], float(r["min"]), r["al"])
        fixed = 0
        for k, e in self.px.items():
            g = e.get("g")
            if g and not g[1] and g[0] >= since and k in last and last[k][0] < g[0]:
                ts, p, al = last[k]
                e["g"] = [ts, [[p, al, "", "", "", 0, ""]]]
                fixed += 1
        self.flags[key] = {"fixed": fixed}
        print(f"[repair] {fixed} Strecken-Tage mit letztem echten Preis wiederhergestellt")

    def put_insight(self, ts, o, d, day, ins):
        """Google-Einschätzung: [ts, stufe, aktuell, v2, v3, v4, v5] (Rohwerte)."""
        self.px.setdefault(f"{o}-{d}|{day}", {})["i"] = [ts, ins.get("lvl"), *ins.get("v", [])]
        v = ins.get("v") or []
        if len(v) > 1 and v[1]:
            self.typ.setdefault(f"{o}-{d}", {})[day] = v[1]

    def put_ryanair(self, ts, o, d, day, fare):
        e = self.px.setdefault(f"{o}-{d}|{day}", {})
        e["r"] = [ts, None] if fare is None else [ts, [fare["p"], fare["dep"], fare["arr"], fare["fn"]]]

    def add_hist(self, route, day, obs_day, price):
        """Tagesminimum je Abruftag (für Verlauf + Lernkurve)."""
        if price is None:
            return
        h = self.hist.setdefault(route, {}).setdefault(day, {})
        k = obs_day.replace("-", "")
        h[k] = min(price, h.get(k, price))


def write_obs(store: Path, ts: str, rows):
    """Eine Datei je Lauf: obs/JJJJ/MM/TT-HHMM.csv.gz (nie überschrieben)."""
    if not rows:
        return None
    p = Path(store) / "obs" / ts[:4] / ts[5:7] / f"{ts[8:10]}-{ts[11:13]}{ts[14:16]}.csv.gz"
    p.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(buf.getvalue())
    return p


def append_run(store: Path, info: dict):
    p = Path(store) / "meta" / "runs.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(json.dumps(info, ensure_ascii=False) + "\n")


def read_runs(store: Path, n=60):
    p = Path(store) / "meta" / "runs.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text().splitlines()[-n:] if x.strip()]


if __name__ == "__main__":                      # python3 -m radar.store <ablage> → Anzahl gelernter Preise (Prüfung in radar.yml)
    import sys
    try:
        print(hist_n(_rj(Path(sys.argv[1]) / "state" / "hist.json.gz", {})))
    except (OSError, EOFError, ValueError):
        print(0)
