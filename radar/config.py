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
    "lm": [(7, 0.15), (21, 0.5)],      # Last Minute: nächste 7 Tage bei jedem Lauf, bis 21 Tage zweimal täglich
}
WEIGHT = {"direct": 3.0, "ret": 1.0, "out": 1.0, "hop": 1.0, "lm": 2.0}
# Browser-Sammler (Chrome-Erweiterung, lädt Google-Suchseiten ohne Tab): Wunsch-Aktualität in Tagen,
# Reihenfolge der Auftragsliste: zuerst Zwischenstopps Hamburg/Lübeck ⇄ Gran Canaria, der Rest mit jedem 10. Platz
SAM_FRESH = {
    "out": [(30, 3), (60, 5), (999, 10)],
    "ret": [(30, 3), (60, 5), (999, 10)],
    "lm": [(7, 0.5), (21, 1)],
    "direct": [(60, 2), (999, 7)],
    "hop": [(60, 7), (999, 14)],
}
SAM_H = {"direct": 120}         # Direktflüge holt SerpApi ohnehin; der Sammler nur die nächsten 4 Monate
SAM_REST_W = {"lm": 2.0, "direct": 1.0, "hop": 0.5}
SAM_LIST = 1500                 # Einträge in data/sammler_jobs.json
MIN_SHARE = 0.15         # jede Art mit fälligen Abfragen bekommt mind. 15 % eines Laufs (keine verhungert)

NIGHTS = (2, 5)           # Nächte am Zwischenstopp

# Zweitziele: Flüge von allen Stopp-Städten dorthin und zurück werden mitgesammelt
# (z. B. Gran Canaria → Stadt X → Mallorca → Hamburg). Weitere Flughäfen einfach ergänzen.
HOPS = ["PMI"]
H_HOP = 180

# Last Minute / Restplätze: einfache Flüge Gran Canaria ⇄ Flughäfen rund um Kiel (max. 7 je Suche)
LM = ["HAM", "HAJ", "BER", "DUS", "CPH", "BLL"]
H_LM = 21
# Weiterfahrt Flughafen ⇄ Kiel (Richtwerte): [Verkehrsmittel, Minuten, € von, € bis, nur mit Deutschlandticket (dann 0 €)]
KIEL = {
    "HAM": [["Kielius-Bus", 75, 19, 23, 0], ["Regionalzüge über Hamburg Hbf", 105, 0, 0, 1]],
    "HAJ": [["Bahn IC/ICE über Hamburg", 180, 25, 60, 0], ["Regionalzüge", 280, 0, 0, 1]],
    "BER": [["Bahn ICE/IC über Hamburg", 240, 30, 70, 0], ["Regionalzüge", 360, 0, 0, 1]],
    "DUS": [["Bahn ICE/IC über Hamburg", 300, 40, 90, 0]],
    "CPH": [["Bahn über Fredericia/Flensburg", 330, 40, 100, 0]],
    "BLL": [["Bus nach Vejle + Bahn über Flensburg", 290, 40, 80, 0]],
}

# Entdecken („Überall“ in der Flugsuche, kostenlos): alle Ziele je Monat ab den Flughäfen rund um Kiel + Gran Canaria
EXPLORE_FROM = ["HAM", "LBC", "BRE", "HAJ", "BER", "CPH", "BLL", "LPA"]
EXPLORE_MONTHS = 6
# Tagespreise inkl. Umstieg (Flugsuche „Alle Flüge“ auch ohne Browser-Erweiterung)
ANY_ROUTES = [("HAM", "LPA"), ("LPA", "HAM"), ("LBC", "LPA"), ("LPA", "LBC")]
ANY_MONTHS = 11

# Strecken, die im Routen-Datensatz noch fehlen (Ryanair ab 30.03.2027)
EXTRA_ROUTES = [("ALC", "LBC", "Ryanair"), ("LBC", "ALC", "Ryanair")]

ROUTES_URL = "https://raw.githubusercontent.com/Jonty/airline-route-data/main/airline_routes.json"
ROUTES_MAX_AGE_D = 7

# Schulferien, die Preise treiben (eigene Familie: SH; Nachfrage: HH, NI)
HOLIDAY_REGIONS = ["DE-SH", "DE-HH", "DE-NI"]
