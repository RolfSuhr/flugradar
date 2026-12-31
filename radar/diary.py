"""Prognose-Tagebuch: hält fest, was die Seite je Abflugtag (Hamburg ⇄ Gran Canaria) geraten hat, und prüft es
später an den echten Preisen – kein nachgestellter Test, sondern der Rat von damals.
- notiert wird je Strecke + Abflugtag, wenn sich der Rat ändert oder 7 Tage seit dem letzten Eintrag vergangen sind
- geprüft wird genau das, was der Rat sagt: am Fristtag (14 Tage vor Abflug; bei späterem Rat: beim Abflug)
  Abwarten stimmt, wenn der Preis dann mehr als 3 % niedriger ist · Beobachten, wenn er bis dahin irgendwann so tief war
  Buchen/guter Zeitpunkt stimmt, wenn er am Fristtag nicht mehr als 3 % niedriger ist
- dazu nach 14 Tagen: War „binnen 14 Tagen günstiger“ so oft richtig, wie die Seite sagte?
Fassung 2 (30.12.2026): Neustart, weil der Rat jetzt der Warte-Bilanz folgt (vorher 30-Tage-Modell, nur wenige Stunden notiert)."""
import gzip, json
from datetime import date, timedelta
from pathlib import Path

V, W, FRIST, TH, GAP = 2, 14, 14, 0.03, 7
GROUP = {"wait": "wait", "watch": "watch", "buy": "buy", "good": "buy"}
CAL, RAT = 1, 2                                   # Merker je Eintrag: Eichung bzw. Rat schon ausgewertet


def _path(store):
    return Path(store) / "meta" / "diary.json.gz"


def load(store):
    try:
        d = json.loads(gzip.decompress(_path(store).read_bytes()))
        if d.get("v") == V:
            return d
    except (OSError, ValueError):
        pass
    return {"v": V, "since": None, "open": {}, "stat": {}}


def save(store, d):
    p = _path(store)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.compress(json.dumps(d, separators=(",", ":")).encode()))


def note(d, today, D):
    """D: {strecke: {abflug: [preis, alter, flüge, rat, …]}} → Einträge [Ratstag, Preis, p(14 Tage)|None, Rat, Merker]."""
    t = today.isoformat()
    for r, days in D.items():
        for dep, v in days.items():
            adv = v[3]
            if not v[0] or not adv or adv["s"] not in GROUP or (date.fromisoformat(dep) - today).days < 2:
                continue
            e = [t, v[0], (adv.get("lf") or {}).get("p"), adv["s"], 0]
            lst = d["open"].setdefault(f"{r}|{dep}", [])
            if lst and lst[-1][0] == t:                                   # heute schon notiert: letzter Stand gilt
                lst[-1] = e
            elif not lst or GROUP[lst[-1][3]] != GROUP[e[3]] or (today - date.fromisoformat(lst[-1][0])).days >= GAP:
                lst.append(e)
            d["since"] = d["since"] or t


def _ziel(e, dd):
    """Tag, an dem der Rat geprüft wird: Fristtag, bei Rat innerhalb der letzten 14 Tage der Abflug."""
    f = dd - timedelta(days=FRIST)
    return f if date.fromisoformat(e[0]) < f else dd


def check(d, hist, today):
    """Fertige Einträge auswerten → Zähler je Monat des Rats: Fälle, Treffer, Σ(Preis dann/Preis am Ratstag − 1);
    dazu je Wahrscheinlichkeitsklasse (0–20 %, …): Fälle, davon binnen 14 Tagen wirklich günstiger."""
    for k in list(d["open"]):
        r, dep = k.split("|")
        dd = date.fromisoformat(dep)
        obs = {date(int(x[:4]), int(x[4:6]), int(x[6:])): p for x, p in (hist.get(r, {}).get(dep) or {}).items() if p}
        keep = []
        for e in d["open"][k]:
            d0, m = date.fromisoformat(e[0]), d["stat"].setdefault(e[0][:7], {})
            we = min(d0 + timedelta(days=W), dd - timedelta(days=1))
            if not e[4] & CAL and we < today:
                fut = [p for x, p in obs.items() if d0 < x <= we]
                if e[2] is not None and len(fut) >= 3:                    # sonst zu wenig beobachtet: nicht auswertbar
                    c = m.setdefault("cal", [[0, 0] for _ in range(5)])[min(4, int(e[2] * 5))]
                    c[0] += 1
                    c[1] += min(fut) < e[1] * (1 - TH)
                e[4] |= CAL
            z = _ziel(e, dd)
            if not e[4] & RAT and z <= today:
                g = GROUP[e[3]]
                am = [x for x in obs if z <= x < dd]                      # erster Preis ab dem Fristtag
                bis = [p for x, p in obs.items() if d0 < x <= (min(am) if am else z)]
                x = None
                if z == dd or g == "watch":
                    x = min(bis) / e[1] - 1 if bis and (am or z == dd or dd <= today) else None
                elif am:
                    x = obs[min(am)] / e[1] - 1
                if x is not None:
                    s = m.setdefault(g, [0, 0, 0.0])
                    s[0] += 1
                    s[1] += x >= -TH if g == "buy" else x < -TH
                    s[2] = round(s[2] + x, 4)
                if x is not None or dd <= today:                          # am Fristtag noch kein Preis: bis zum Abflug weiter warten
                    e[4] |= RAT
            if e[4] != CAL | RAT:
                keep.append(e)
        if keep:
            d["open"][k] = keep
        else:
            del d["open"][k]


def summary(d):
    """Für die Seite: je Rat [Fälle, Treffer, mittlere Änderung], Eichung, offene Einträge, nächstes Ergebnis."""
    G = ("wait", "watch", "buy")
    out = {**{g: [0, 0, 0.0] for g in G}, "cal": [[0, 0] for _ in range(5)], "since": d.get("since")}
    for m in d["stat"].values():
        for g in G:
            for i, x in enumerate(m.get(g, [0, 0, 0.0])):
                out[g][i] += x
        for i, c in enumerate(m.get("cal", [])):
            out["cal"][i][0] += c[0]
            out["cal"][i][1] += c[1]
    for g in G:
        n, h, s = out[g]
        out[g] = [n, h, round(s / n, 3) if n else None]
    ends = [_ziel(e, date.fromisoformat(k.split("|")[1])) for k, v in d["open"].items() for e in v if not e[4] & RAT]
    out["open"] = len(ends)
    out["next"] = min(ends).isoformat() if ends else None
    return out
