"""Zimmernamen (meist deutsch übersetzt) lesen: eigenes Bad? wie viele Personen? Bett im Schlafsaal oder ganzes Zimmer?"""
import re

_BAD_NEG = re.compile(r"gemeinschafts[- ]?(bad|badezimmer|dusche|wc|toilette)|gemeinsam\w*\s+(genutzt\w*\s+)?(bad|badezimmer)|"
                      r"shared\s+bath|etagen(bad|dusche)|extern\w*\s+(\w+\s+)?(bad|badezimmer)|bad\s+auf\s+dem\s+flur", re.I)
_BAD_POS = re.compile(r"eigene[mns]?\s+(bad|badezimmer|dusche)|privat\w*\s+(bad|badezimmer)|en[- ]?suite|private\s+bath|"
                      r"mit\s+(einem\s+)?(bad|badezimmer|dusche)\b|badezimmer\s+im\s+zimmer", re.I)
_ONLY = re.compile(r"frauen|female|women|ladies|damen|mädchen|männer|male\s+only|nur\s+für\s+herren", re.I)
_DORM = re.compile(r"schlafsaal|mehrbett|\bdorm|\bbett\s+im\b|kapsel|\bpod\b|gemischt|\bmixed\b|\bbed\s+in\b", re.I)
_PRIV = re.compile(r"privat|private\b", re.I)
_NUM = re.compile(r"(?<![\d.,])(\d{1,2})\s*(?:-\s*(\d{1,2}))?\s*(?:er[- ]?)?[- ]?(?:bett|betten|personen|pers\.|pods?|kapseln?|beds?|"
                  r"schlafsaal|mehrbettzimmer|-?bett-?zimmer|plätze)", re.I)
_WORD = [(r"einzel|einbett|single", 1), (r"doppel|zweibett|twin|double|king|queen|französisch", 2), (r"dreibett|triple", 3),
         (r"vierbett|quadruple|quad\b", 4), (r"fünfbett", 5), (r"sechsbett", 6)]


def parse(name):
    """→ (eigenes Bad: True/False/None, Personen: int/None, Schlafsaal-Bett: bool, nur Frauen/Männer: bool)"""
    s = name or ""
    bath = False if _BAD_NEG.search(s) else True if _BAD_POS.search(s) else None
    nums = [int(b or a) for a, b in _NUM.findall(s)]
    cap = max(nums) if nums else next((n for p, n in _WORD if re.search(p, s, re.I)), None)
    dorm = bool(_DORM.search(s)) and not _PRIV.search(s)
    return bath, cap, dorm, bool(_ONLY.search(s))


def fits(name, max_cap=6):
    """Hostel-Vorgabe: eigenes Bad und höchstens max_cap Personen im Zimmer, gemischt (nicht nur Frauen/Männer)."""
    bath, cap, dorm, only = parse(name)
    return bath is True and cap is not None and 1 <= cap <= max_cap and not only
