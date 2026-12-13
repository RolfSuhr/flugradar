# Flugradar Gran Canaria

**Webseite: https://rolfsuhr.github.io/flugradar/**

Beobachtet dauerhaft die Flugpreise Hamburg ⇄ Gran Canaria (nonstop) und Rückflüge mit ein paar Tagen Zwischenstopp in einer anderen Stadt, und sagt, wann sich Buchen lohnt.

## Was die Seite kann

- **Überblick:** Preiskalender für Hin- und Rückflug (11 Monate), Schulferien Schleswig-Holstein mit Buchungs-Ampel, günstigste Reisen, beste Zwischenstopps.
- **Fester Termin:** Alle Nonstop-Flüge an einem Tag, Preisverlauf, Nachbartage und eine Empfehlung: *Jetzt buchen / Guter Zeitpunkt / Beobachten / Abwarten*.
- **Prognose „steigt oder fällt?“** je Abflugtag (nächste 14 Tage, Chance auf günstiger binnen 30 Tagen) – aus Tausenden echten Preisverläufen, mit Test an zurückgehaltenen Daten. Dazu die **Preisstufen** der Airlines (nächste Stufe, wenn die aktuelle ausverkauft ist) und Googles Einordnung „üblich/günstig/teuer“.
- **Flexibel suchen:** Zeitraum + Nächte angeben → günstigste Kombinationen, auch mit Stopp auf dem Rück- oder Hinweg (inkl. Lübeck), Städteauswahl und Übersicht „Was kostet es wohin?“.
- **Multistopp · Studentenspecial:** „Städte entdecken“ (alle von Gran Canaria erreichbaren Städte mit günstigster Gesamtreise, inkl. Vergleich mit Partynacht Mallorca) und „Route selbst bauen“ – optimiert die komplette Reise – Hinweg ab Hamburg/Lübeck und Rückweg mit bis zu 3 Stopps (Flug, Zug, Fähre kombiniert; jeder Stopp mit eigener Nächte-Spanne, 0 Nächte mit Umsteigezeit-Prüfung, Flüge zwischen Stopps über Zweitziele wie Mallorca – `HOPS` in `radar/config.py`), Wunsch-Städte wählbar, Ergebnis als Zeitleiste mit Gesamtpreis.
- **Zwischenstopps:** Alle Städte mit Nonstop-Flügen von Gran Canaria und nach Hamburg/Lübeck im Vergleich, filterbar nach Region – auch **Stopp-Bereiche mit Zug/Fähre** (z. B. Sevilla → Zug → Málaga, Fähre nach Teneriffa, Zug von Kopenhagen/Frankfurt/Berlin nach Hamburg; Richtwerte in `radar/ground.py`).
- **Vorjahre:** Passagierzahlen Hamburg → Gran Canaria je Monat (Eurostat); ab Dezember 2027 automatischer Vorjahresvergleich der Preise aus dem eigenen Archiv.

## Wie es funktioniert

- Läuft alle 4 Stunden per GitHub Actions (`.github/workflows/radar.yml`), kostenlos.
- **Google Flights** (über die Bibliothek [fli](https://github.com/punitarani/fli)): eine Suchseite je Strecke und Tag, nur Nonstop. Liefert alle Airlines und Googles Preisverlauf der letzten ~60 Tage.
- **Ryanair:** Tagespreise eines ganzen Monats je Strecke.
- **Streckennetz:** [airline-route-data](https://github.com/Jonty/airline-route-data), wöchentlich.
- **Schulferien:** [OpenHolidays API](https://openholidaysapi.org) (SH, HH, NI).
- **Nachfrage:** [Eurostat avia_par_de](https://ec.europa.eu/eurostat/databrowser/view/avia_par_de/default/table) (Fluggäste je Monat und Strecke).
- **Prognose** (`radar/predict.py`): lernt aus allen Tag-zu-Tag-Preisänderungen, wie Preise bis zum Abflug steigen oder fallen – getrennt für Ferien und normale Wochen. Bis genug Daten da sind, gilt eine vorsichtige Startannahme.
- Nahe Termine werden täglich geprüft, ferne seltener (`FRESH` in `radar/config.py`).

## Bedienung

- **Sofort aktualisieren:** Reiter *Actions* → *Flugradar* → *Run workflow*.
- **Einstellungen:** `radar/config.py` (Flughäfen, Zeiträume, Abfragen je Lauf, Nächte am Stopp).
- **Daten:** liegen im Branch `data` (`obs/` = jede Beobachtung, `state/` = aktueller Stand).

## Grenzen

Preise pro Person, einfache Strecke, ohne Aufgabegepäck. Zwischenstopps sind getrennte Tickets. Google Flights und Ryanair haben keine offiziellen Schnittstellen dafür – ändern sie ihr Format, zeigt die Seite einen Hinweis, und der Sammler muss angepasst werden.
