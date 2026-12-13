"""Einstellungen des Flugradars – hier anpassen, alles andere rechnet sich daraus."""

HOME = "HAM"              # Heimatflughafen für Direktflüge
ALT_HOME = ["LBC"]        # Lübeck: zusätzlich als Start/Ziel bei Zwischenstopp-Reisen
DEST = "LPA"              # Gran Canaria
TZ = "Europe/Berlin"
CUR, LANG, GL = "EUR", "de", "DE"

# Wie weit voraus gesucht wird (Tage)
H_DIRECT = 330
H_RET = 180               # Rückweg mit Zwischenstopp
H_OUT = 120               # Hinweg mit Zwischenstopp

# Google-Abfragen
CHUNK = 7                 # Flughäfen je Abfrage (Google-Maximum)
BUDGET = 500              # Seiten je Lauf
MAX_MIN = 25              # Zeitdeckel fürs Sammeln (Minuten)
WORKERS = 4

# Wunsch-Aktualität: (Vorlauf bis Tag, maximales Alter in Tagen)
FRESH = {
    "direct": [(45, 1), (120, 2), (200, 4), (999, 7)],
    "ret": [(60, 4), (120, 7), (999, 14)],
    "out": [(60, 7), (999, 14)],
    "hop": [(60, 7), (999, 14)],
}
WEIGHT = {"direct": 3.0, "ret": 1.0, "out": 1.0, "hop": 1.0}
MIN_SHARE = 0.15         # jede Art mit fälligen Abfragen bekommt mind. 15 % eines Laufs (keine verhungert)

NIGHTS = (2, 5)           # Nächte am Zwischenstopp

# Zweitziele: Flüge von allen Stopp-Städten dorthin und zurück werden mitgesammelt
# (z. B. Gran Canaria → Stadt X → Mallorca → Hamburg). Weitere Flughäfen einfach ergänzen.
HOPS = ["PMI"]
H_HOP = 180

# Strecken, die im Routen-Datensatz noch fehlen (Ryanair ab 30.03.2027)
EXTRA_ROUTES = [("ALC", "LBC", "Ryanair"), ("LBC", "ALC", "Ryanair")]

ROUTES_URL = "https://raw.githubusercontent.com/Jonty/airline-route-data/main/airline_routes.json"
ROUTES_MAX_AGE_D = 7

# Schulferien, die Preise treiben (eigene Familie: SH; Nachfrage: HH, NI)
HOLIDAY_REGIONS = ["DE-SH", "DE-HH", "DE-NI"]
