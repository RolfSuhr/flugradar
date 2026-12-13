"""Zimmernamen (meist deutsch übersetzt) lesen: eigenes Bad? wie viele Personen? Bett im Schlafsaal oder ganzes Zimmer?"""
import re

_BAD_NEG = re.compile(r"gemeinschafts[- ]?(bad|badezimmer|dusche|wc|toilette)|gemeinsam\w*\s+(genutzt\w*\s+)?(bad|badezimmer)|"
                      r"shared\s+bath|etagen(bad|dusche)|extern\w*\s+(\w+\s+)?(bad|badezimmer)|bad\s+auf\s+dem\s+flur", re.I)
_BAD_POS = re.compile(r"eigene[mns]?\s+(bad|badezimmer|dusche)|privat\w*\s+(bad|badezimmer)|en[- ]?suite|private\s+bath|"
                      r"(mit|und)\s+(einem\s+|eigene[mns]?\s+)?(bad|badezimmer|dusche)\b|badezimmer\s+im\s+zimmer", re.I)
_ONLY = re.compile(r"frauen|female|women|ladies|damen|mädchen|männer|male\s+only|nur\s+für\s+herren", re.I)
_DORM = re.compile(r"schlafsaal|mehrbett|\bdorm|\bbett\s+im\b|kapsel|\bpod\b|gemischt|\bmixed\b|\bbed\s+in\b", re.I)
_PRIV = re.compile(r"privat|private\b", re.I)
# Zimmergröße ausdrücklich genannt: „6-Bett-Zimmer“, „6er-Schlafsaal“, „mit 6 Betten“, „für 4 Personen“, „4-Pod-Raum“
_CAP = re.compile(r"(?<![\d.,])(\d{1,2})\s*(?:-\s*(\d{1,2}))?\s*(?:er\b|er-|-)?\s*(?:bett(?:en)?\b|bett-|personen|pers\.|pods?\b|"
                  r"kapseln?\b|beds?\b|plätze|schlafsaal|mehrbettzimmer|zimmer\b|-?bett-?zimmer)", re.I)
# sonst aus den Betten: „1 Doppelbett oder 2 Einzelbetten“
_BEDS = re.compile(r"(\d{1,2})\s+(doppel|queen|king|französisch|etagen|stock|einzel|single|double|bunk|twin)\w*", re.I)
_WORD = [(r"einzelzimmer|einbett|single\s+room", 1), (r"doppel|zweibett|twin|double|king|queen|französisch", 2),
         (r"dreibett|triple", 3), (r"vierbett|quadruple|quad\b", 4), (r"fünfbett", 5), (r"sechsbett", 6)]


def _cap(s):
    nums = [int(b or a) for a, b in _CAP.findall(s)]
    if nums:
        return max(nums)
    groups = [[(int(n), 1 if t.lower() in ("einzel", "single") else 2) for n, t in _BEDS.findall(part)]
              for part in re.split(r"\boder\b|\bor\b|/", s)]
    tot = [sum(n * k for n, k in g) for g in groups if g]
    if tot:
        return max(tot)
    return next((n for p, n in _WORD if re.search(p, s, re.I)), None)


def parse(name):
    """→ (eigenes Bad: True/False/None, Personen: int/None, Schlafsaal-Bett: bool, nur Frauen/Männer: bool)"""
    s = name or ""
    bath = False if _BAD_NEG.search(s) else True if _BAD_POS.search(s) else None
    cap = _cap(s)
    dorm = bool(_DORM.search(s)) and not _PRIV.search(s)
    return bath, cap, dorm, bool(_ONLY.search(s))


def fits(name, max_cap=6):
    """Hostel-Vorgabe: eigenes Bad und höchstens max_cap Personen im Zimmer, gemischt (nicht nur Frauen/Männer)."""
    bath, cap, dorm, only = parse(name)
    return bath is True and cap is not None and 1 <= cap <= max_cap and not only
