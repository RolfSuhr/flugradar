# Flugradar Gran Canaria

**Webseite: https://rolfsuhr.github.io/flugradar/**

Beobachtet dauerhaft die Flugpreise Hamburg ⇄ Gran Canaria (nonstop) und Rückflüge mit ein paar Tagen Zwischenstopp in einer anderen Stadt, und sagt, wann sich Buchen lohnt.

## Was die Seite kann

- **Überblick:** Preiskalender für Hin- und Rückflug (11 Monate), Schulferien Schleswig-Holstein mit Buchungs-Ampel, günstigste Reisen, beste Zwischenstopps.
- **Fester Termin:** Alle Nonstop-Flüge an einem Tag, Preisverlauf, Nachbartage und eine Empfehlung: *Jetzt buchen / Guter Zeitpunkt / Beobachten / Abwarten*.
- **Flexibel suchen:** Zeitraum + Nächte angeben → günstigste Kombinationen, auch mit Stopp auf dem Rück- oder Hinweg (inkl. Lübeck).
- **Zwischenstopps:** Alle Städte mit Nonstop-Flügen von Gran Canaria und nach Hamburg/Lübeck im Vergleich, filterbar nach Region.

## Wie es funktioniert

- Läuft alle 4 Stunden per GitHub Actions (`.github/workflows/radar.yml`), kostenlos.
- **Google Flights** (über die Bibliothek [fli](https://github.com/punitarani/fli)): eine Suchseite je Strecke und Tag, nur Nonstop. Liefert alle Airlines und Googles Preisverlauf der letzten ~60 Tage.
- **Ryanair:** Tagespreise eines ganzen Monats je Strecke.
- **Streckennetz:** [airline-route-data](https://github.com/Jonty/airline-route-data), wöchentlich.
- **Schulferien:** [OpenHolidays API](https://openholidaysapi.org) (SH, HH, NI).
- **Prognose** (`radar/predict.py`): lernt aus allen Tag-zu-Tag-Preisänderungen, wie Preise bis zum Abflug steigen oder fallen – getrennt für Ferien und normale Wochen. Bis genug Daten da sind, gilt eine vorsichtige Startannahme.
- Nahe Termine werden täglich geprüft, ferne seltener (`FRESH` in `radar/config.py`).

## Bedienung

- **Sofort aktualisieren:** Reiter *Actions* → *Flugradar* → *Run workflow*.
- **Einstellungen:** `radar/config.py` (Flughäfen, Zeiträume, Abfragen je Lauf, Nächte am Stopp).
- **Daten:** liegen im Branch `data` (`obs/` = jede Beobachtung, `state/` = aktueller Stand).

## Grenzen

Preise pro Person, einfache Strecke, ohne Aufgabegepäck. Zwischenstopps sind getrennte Tickets. Google Flights und Ryanair haben keine offiziellen Schnittstellen dafür – ändern sie ihr Format, zeigt die Seite einen Hinweis, und der Sammler muss angepasst werden.
