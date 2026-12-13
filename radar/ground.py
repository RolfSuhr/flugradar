"""Zug- und Fährverbindungen zwischen Städten (Richtwerte, keine Live-Preise).

Stadtnamen = Namen der Zwischenstopp-Städte; "Hamburg" = nach Hause, "Gran Canaria" = Fähre ab der Insel.
"""
RENFE, CP, TI, EUROSTAR, SBB, OEBB, DB = ("https://www.renfe.com", "https://www.cp.pt", "https://www.trenitalia.com",
                                         "https://www.eurostar.com", "https://www.sbb.ch", "https://www.oebb.at",
                                         "https://www.bahn.de")
# (Stadt A, Stadt B, Art, Minuten, Preis von, Preis bis, Buchung) – gilt in beide Richtungen
LINKS = [
    ("Sevilla", "Málaga", "Zug", 120, 25, 45, RENFE), ("Sevilla", "Jerez", "Zug", 70, 10, 20, RENFE),
    ("Madrid", "Sevilla", "Zug", 150, 30, 70, RENFE), ("Madrid", "Málaga", "Zug", 165, 30, 70, RENFE),
    ("Madrid", "Barcelona", "Zug", 150, 25, 70, RENFE), ("Madrid", "Valencia", "Zug", 110, 20, 50, RENFE),
    ("Madrid", "Alicante", "Zug", 140, 20, 50, RENFE), ("Barcelona", "Valencia", "Zug", 180, 20, 45, RENFE),
    ("Valencia", "Alicante", "Zug", 100, 15, 30, RENFE),
    ("Lissabon", "Porto", "Zug", 170, 25, 40, CP),
    ("Mailand", "Verona", "Zug", 75, 15, 30, TI), ("Mailand", "Venedig", "Zug", 145, 20, 45, TI),
    ("Verona", "Venedig", "Zug", 70, 10, 25, TI), ("Mailand", "Rom", "Zug", 180, 30, 90, TI),
    ("Rom", "Neapel", "Zug", 70, 20, 50, TI),
    ("Brüssel", "Amsterdam", "Zug", 115, 30, 80, EUROSTAR), ("Brüssel", "Paris", "Zug", 85, 30, 90, EUROSTAR),
    ("Amsterdam", "Paris", "Zug", 200, 40, 110, EUROSTAR), ("Luxemburg", "Brüssel", "Zug", 180, 20, 40, "https://www.belgiantrain.be"),
    ("London", "Paris", "Zug", 140, 50, 150, EUROSTAR), ("London", "Brüssel", "Zug", 120, 50, 150, EUROSTAR),
    ("Manchester", "London", "Zug", 130, 30, 90, "https://www.nationalrail.co.uk"),
    ("Zürich", "Basel", "Zug", 55, 20, 35, SBB), ("Zürich", "Genf", "Zug", 165, 30, 60, SBB),
    ("Salzburg", "Wien", "Zug", 150, 20, 50, OEBB), ("Salzburg", "München", "Zug", 105, 20, 40, DB),
    ("Wien", "Budapest", "Zug", 160, 15, 35, OEBB), ("Wien", "Prag", "Zug", 240, 20, 40, OEBB),
    # mit dem Zug nach Hause
    ("Amsterdam", "Hamburg", "Zug", 315, 30, 80, DB), ("Kopenhagen", "Hamburg", "Zug", 290, 30, 90, DB),
    ("Frankfurt", "Hamburg", "Zug", 220, 25, 90, DB), ("Düsseldorf", "Hamburg", "Zug", 210, 25, 80, DB),
    ("München", "Hamburg", "Zug", 340, 30, 110, DB), ("Stuttgart", "Hamburg", "Zug", 330, 30, 100, DB),
    ("Nürnberg", "Hamburg", "Zug", 270, 30, 90, DB), ("Berlin", "Hamburg", "Zug", 105, 20, 45, DB),
    ("Hannover", "Hamburg", "Zug", 80, 20, 40, DB),
    # Fähre ab Gran Canaria
    ("Gran Canaria", "Teneriffa", "Fähre", 150, 40, 75, "https://www.fredolsen.es"),
    ("Gran Canaria", "Fuerteventura", "Fähre", 180, 40, 75, "https://www.navieraarmas.com"),
]
HOME_CITY, DEST_CITY = "Hamburg", "Gran Canaria"
HOME_LINKED = {a for a, b, *_ in LINKS if b == HOME_CITY}      # Städte mit Zug nach Hamburg
