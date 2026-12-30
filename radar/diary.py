"""Prognose-Tagebuch: hält fest, was die Seite je Abflugtag (Hamburg ⇄ Gran Canaria) geraten hat, und prüft es
später an den echten Preisen – kein nachgestellter Test, sondern der Rat von damals.
- notiert wird je Strecke + Abflugtag, wenn sich der Rat ändert oder 7 Tage seit dem letzten Eintrag vergangen sind
- ausgewertet, sobald das 30-Tage-Fenster vorbei ist (oder der Abflug): ist der Preis darin um mehr als 3 % gefallen?
- Abwarten/beobachten stimmt, wenn es günstiger wurde; buchen/guter Zeitpunkt, wenn nicht"""
import gzip, json
from datetime import date, timedelta
from pathlib import Path

W, TH, GAP = 30, 0.03, 7
GROUP = {"wait": "wait", "watch": "wait", "buy": "buy", "good": "buy"}


def _path(store):
    return Path(store) / "meta" / "diary.json.gz"


def load(store):
    try:
        return json.loads(gzip.decompress(_path(store).read_bytes()))
    except (OSError, ValueError):
        return {"v": 1, "since": None, "open": {}, "stat": {}}


def save(store, d):
    p = _path(store)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.compress(json.dumps(d, separators=(",", ":")).encode()))


def note(d, today, D):
    """D: {strecke: {abflug: [preis, alter, flüge, rat, …]}} → Einträge [Ratstag, Preis, p(noch günstiger)|None, Rat]."""
    t = today.isoformat()
    for r, days in D.items():
        for dep, v in days.items():
            adv = v[3]
            if not v[0] or not adv or adv["s"] not in GROUP or (date.fromisoformat(dep) - today).days < 2:
                continue
            e = [t, v[0], (adv.get("lf") or {}).get("p"), adv["s"]]
            lst = d["open"].setdefault(f"{r}|{dep}", [])
            if lst and lst[-1][0] == t:                                   # heute schon notiert: letzter Stand gilt
                lst[-1] = e
            elif not lst or GROUP[lst[-1][3]] != GROUP[e[3]] or (today - date.fromisoformat(lst[-1][0])).days >= GAP:
                lst.append(e)
            d["since"] = d["since"] or t


def check(d, hist, today):
    """Fertige Einträge auswerten → Zähler je Monat des Rats: Fälle, Treffer, Σ(Tief/Preis − 1); dazu je
    Wahrscheinlichkeitsklasse (0–20 %, …): Fälle, davon wirklich günstiger."""
    for k in list(d["open"]):
        r, dep = k.split("|")
        dd = date.fromisoformat(dep)
        obs = {date(int(x[:4]), int(x[4:6]), int(x[6:])): p for x, p in (hist.get(r, {}).get(dep) or {}).items() if p}
        keep = []
        for e in d["open"][k]:
            d0 = date.fromisoformat(e[0])
            we = min(d0 + timedelta(days=W), dd - timedelta(days=1))
            if we >= today:
                keep.append(e)
                continue
            fut = [p for x, p in obs.items() if d0 < x <= we]
            if len(fut) < 3:                                              # zu wenig beobachtet: nicht auswertbar
                continue
            low, g = min(fut) / e[1] - 1, GROUP[e[3]]
            m = d["stat"].setdefault(e[0][:7], {})
            s = m.setdefault(g, [0, 0, 0.0])
            s[0] += 1
            s[1] += (low < -TH) if g == "wait" else (low >= -TH)
            s[2] = round(s[2] + low, 4)
            if e[2] is not None:
                c = m.setdefault("cal", [[0, 0] for _ in range(5)])[min(4, int(e[2] * 5))]
                c[0] += 1
                c[1] += low < -TH
        if keep:
            d["open"][k] = keep
        else:
            del d["open"][k]


def summary(d):
    """Für die Seite: je Rat [Fälle, Treffer, mittleres Tief ggü. Ratspreis], Klassen, offene Einträge, nächstes Ergebnis."""
    out = {"wait": [0, 0, 0.0], "buy": [0, 0, 0.0], "cal": [[0, 0] for _ in range(5)], "since": d.get("since")}
    for m in d["stat"].values():
        for g in ("wait", "buy"):
            for i, x in enumerate(m.get(g, [0, 0, 0.0])):
                out[g][i] += x
        for i, c in enumerate(m.get("cal", [])):
            out["cal"][i][0] += c[0]
            out["cal"][i][1] += c[1]
    for g in ("wait", "buy"):
        n, h, s = out[g]
        out[g] = [n, h, round(s / n, 3) if n else None]
    ends = [min(date.fromisoformat(e[0]) + timedelta(days=W), date.fromisoformat(k.split("|")[1]) - timedelta(days=1))
            for k, v in d["open"].items() for e in v]
    out["open"] = len(ends)
    out["next"] = (min(ends) + timedelta(days=1)).isoformat() if ends else None
    return out
