# Flugradar Gran Canaria

**Webseite: https://rolfsuhr.github.io/flugradar/**

Beobachtet dauerhaft die Flugpreise Hamburg ⇄ Gran Canaria (nonstop) und Rückflüge mit ein paar Tagen Zwischenstopp in einer anderen Stadt, und sagt, wann sich Buchen lohnt.

## Was die Seite kann

- **Überblick:** Preiskalender für Hin- und Rückflug (11 Monate), Schulferien Schleswig-Holstein mit Buchungs-Ampel, günstigste Reisen, beste Zwischenstopps.
- **Fester Termin:** Alle Nonstop-Flüge an einem Tag, Preisverlauf, Nachbartage und eine Empfehlung: *Jetzt buchen / Guter Zeitpunkt / Beobachten / Abwarten*.
- **Prognose „Abwarten oder buchen?“** je Abflugtag: was der Flug bisher 14 Tage vor Abflug kostete, und die Wahrscheinlichkeit, dass es binnen 14 Tagen günstiger wird – aus Tausenden echten Preisverläufen, bei jedem Lauf neu gelernt und an späteren Preisen geprüft. Jede Aussage hat eine **Konfidenz** (niedrig/mittel/hoch): wie oft gleich sichere Aussagen im Rückblick-Test stimmten (Kalender: kräftiger Pfeil = hohe Konfidenz). Dazu die **Preisstufen** der Airlines (nächste Stufe, wenn die aktuelle ausverkauft ist) und Googles Einordnung „üblich/günstig/teuer“.
- **Flexibel suchen:** Zeitraum + Nächte angeben → günstigste Kombinationen, auch mit Stopp auf dem Rück- oder Hinweg (inkl. Lübeck), Städteauswahl und Übersicht „Was kostet es wohin?“.
- **Multistopp · Studentenspecial:** „Städte entdecken“ (alle von Gran Canaria erreichbaren Städte mit günstigster Gesamtreise, Hin-/Rückflug wahlweise nur direkt, gezielte Städteauswahl mit mehreren Terminen, inkl. Vergleich mit Partynacht Mallorca) und „Route selbst bauen“ – optimiert die komplette Reise – Hinweg ab Hamburg/Lübeck und Rückweg mit bis zu 3 Stopps (Flug, Zug, Fähre kombiniert; jeder Stopp mit eigener Nächte-Spanne, 0 Nächte mit Umsteigezeit-Prüfung, Flüge zwischen Stopps über Zweitziele wie Mallorca – `HOPS` in `radar/config.py`), Wunsch-Städte wählbar, Ergebnis als Zeitleiste mit Gesamtpreis. Auf Wunsch mit **Unterkunft** an jedem Stopp (günstigste Art oder nur Hostel/Hotel/Ferienwohnung); 1 Nacht mit Frühflug bis 9 Uhr zählt ohne Unterkunft (Partynacht).
- **Last Minute · Restplätze:** einfache Flüge der nächsten 7–21 Tage zwischen Gran Canaria und Hamburg, Hannover, Berlin, Düsseldorf, Kopenhagen und Billund, inklusive Weiterfahrt nach Kiel (Richtwert, optional mit Deutschlandticket), Ferienflieger markiert. Nahe Tage werden bei jedem Lauf geprüft. Dazu Links zu den Nur-Flug-Angeboten der Veranstalter (TUIfly, Condor, Corendon, schauinsland, alltours, 5vorFlug …), für die es keine offene Schnittstelle gibt.
- **Unterkünfte:** Hostels (nur eigenes Bad, höchstens 6 Personen im Zimmer – aus den Zimmernamen geprüft), Hotels (Doppelzimmer) und Ferienwohnungen/Privatzimmer mit eigenem Bad je Stadt und Termin, Städtevergleich, günstigste Anreisetage, Links zu Google Hotels, Booking.com und einer fertig gefilterten Airbnb-Suche.
- **Zwischenstopps:** Alle Städte mit Nonstop-Flügen von Gran Canaria und nach Hamburg/Lübeck im Vergleich, filterbar nach Region – auch **Stopp-Bereiche mit Zug/Fähre** (z. B. Sevilla → Zug → Málaga, Fähre nach Teneriffa, Zug von Kopenhagen/Frankfurt/Berlin nach Hamburg; Richtwerte in `radar/ground.py`).
- **Papa-Zwischenstopp** (`#papa`): Gesamtpreis für alle Personen samt Koffern. Entweder steht das Auto in Hannover (dann Hin- und Rückflug beide dort) oder Abholung in Hamburg/Lübeck (beliebig gemischt). Im Vergleich: direkt, einmal umsteigen am selben Tag, Stopp von 0–7 Nächten in einer Stadt.
- **Vorjahre:** Passagierzahlen Hamburg → Gran Canaria je Monat (Eurostat); ab Dezember 2027 automatischer Vorjahresvergleich der Preise aus dem eigenen Archiv.

## Wie es funktioniert

- Läuft alle 4 Stunden per GitHub Actions (`.github/workflows/radar.yml`), kostenlos.
- **Google Flights** (über die Bibliothek [fli](https://github.com/punitarani/fli)): eine Suchseite je Strecke und Tag, nur Nonstop. Liefert alle Airlines und Googles Preisverlauf der letzten ~60 Tage.
- **Ryanair:** Tagespreise eines ganzen Monats je Strecke.
- **Streckennetz:** [airline-route-data](https://github.com/Jonty/airline-route-data), wöchentlich.
- **Schulferien:** [OpenHolidays API](https://openholidaysapi.org) (SH, HH, NI).
- **Unterkünfte:** Google Hotels (über die Bibliothek [google-hotels](https://pypi.org/project/google-hotels/)), je Stadt alle 3 Tage: Suche, Zimmerprüfung, Preiskalender (~8 Monate) der besten Häuser (`radar/stays.py`, Zimmerregeln in `radar/rooms.py`). Airbnb erlaubt kein automatisches Auslesen – dafür gibt es Links.
- **Aviasales (Ersatz seit Google-Ausfall):** [Travelpayouts Data API](https://support.travelpayouts.com/hc/en-us/articles/203956163) – offizielle, kostenlose Schnittstelle mit den günstigsten Direktflügen, die Reisende in den letzten 48 h gefunden haben (`radar/tp.py`). Braucht einen Schlüssel als GitHub-Secret `TRAVELPAYOUTS_TOKEN`; ohne Schlüssel wird nichts abgefragt.
- **Google-Preiskalender über SerpApi:** `radar/serp.py` holt je Abruf die Tagesbestpreise (nonstop, einfach) für 60 Tage einer Strecke. Schlüssel als GitHub-Secret `SERPAPI_KEY`. Das Kontingent (Gratis: 250/Monat) liest der Radar live aus und verteilt es gleichmäßig bis zur Erneuerung; wichtige Zeitfenster (Hamburg ⇄ Gran Canaria, nah, Schulferien, viel Preisbewegung) kommen öfter dran, Strecken ohne Flüge seltener. Liefert Google selbst wieder Daten, wird SerpApi nicht genutzt.
- **Browser-Sammler (Chrome-Erweiterung, Ordner `sammler/`):** Übernimmt Preise, die man selbst in Google Flights ansieht (Kalender + Suchergebnisse), und schickt sie per `workflow_dispatch` an `.github/workflows/inbox.yml` → Branch `inbox` → `radar/inbox.py`. Braucht ein Fine-grained-Token nur mit „Actions: Read and write“ für dieses Repo.
- **Google-Ausfall seit 16.12.2026:** Google liefert die Preise nur noch über signierte Anfragen seines eigenen JavaScripts. Jeder Lauf prüft zuerst 8 Termine; liefern sie nichts, überschreibt der Radar keine bekannten Preise und die Seite zeigt einen Hinweis.
- **Nachfrage:** [Eurostat avia_par_de](https://ec.europa.eu/eurostat/databrowser/view/avia_par_de/default/table) (Fluggäste je Monat und Strecke).
- **Prognose** (`radar/predict.py`): lernt bei jedem Lauf neu aus allen gespeicherten Preisverläufen, siehe „Prognose“ und „Weiterlernen auf Dauer“.
- Nahe Termine werden täglich geprüft, ferne seltener (`FRESH` in `radar/config.py`).

## Bedienung

- **Sofort aktualisieren:** Reiter *Actions* → *Flugradar* → *Run workflow*.
- **Einstellungen:** `radar/config.py` (Flughäfen, Zeiträume, Abfragen je Lauf, Nächte am Stopp).
- **Daten:** liegen im Branch `data` (`obs/` = jede Beobachtung, `state/` = aktueller Stand).
- **Backup:** Jeder Lauf packt Code, Daten und fertige Webseite in `backup/flugradar-backup.zip` (Link auf der Seite unter *So funktioniert's*). Umzug und Betrieb ohne GitHub: siehe `BACKUP.md`.
- **Aktiv bleiben:** GitHub pausiert geplante Läufe öffentlicher Repositories nach 60 Tagen ohne Aktivität; der Workflow meldet sich deshalb bei jedem Lauf selbst wieder an.

## Grenzen

Preise pro Person, einfache Strecke, ohne Aufgabegepäck. Zwischenstopps sind getrennte Tickets. Unterkunftspreise für andere Termine als den Prüftag sind hochgerechnet (Tageskalender des Hauses × gemessener Zimmeraufschlag); Ferienwohnungen gelten für 2 Gäste. Google Flights und Ryanair haben keine offiziellen Schnittstellen dafür – ändern sie ihr Format, zeigt die Seite einen Hinweis, und der Sammler muss angepasst werden.

## Browser-Sammler einrichten (Chrome am Computer)

1. **Token anlegen:** GitHub → Settings → Developer settings → Personal access tokens → *Fine-grained tokens* → *Generate new token*. Resource owner: RolfSuhr, Repository access: *Only select repositories* → `flugradar`, Permissions → Repository permissions → **Actions: Read and write**. Sonst nichts.
2. **Erweiterung laden:** `flugradar-sammler.zip` (auf der Seite unter „So funktioniert's“) entpacken → `chrome://extensions` → *Entwicklermodus* an → *Entpackte Erweiterung laden* → Ordner `flugradar-sammler` wählen.
3. **Token eintragen:** Erweiterung → *Einstellungen* → Token einfügen → *Verbindung testen*.
4. **Nutzen:** Im Radar erscheint „Mit Google aktualisieren“ (Überblick und Flexibel). Oder einfach Google Flights mit *Nur Hinflug*, *Nonstop*, *1 Erwachsener* öffnen – Kalender- und Suchpreise gehen automatisch an den Radar.

## Prognose „Wann buchen?“ (neu am 30.12.2026 abends, nach einer Zweitprüfung durch eine andere KI)

- **Warte-Bilanz statt Modell** (`predict.wait_record`): Preis 14 Tage vor Abflug gegenüber dem Preis früher, je Richtung und Vorlauf, nur Abflüge, deren Frist erreicht ist und für die es höchstens 3 Tage nach dem Fristtag einen Preis gibt. „Abwarten“ nur, wenn es belegt ist (`_belegt`): 95-%-Bereich ganz unter −3 % (ab 57 Tagen Vorlauf −8 %, über 100 Tagen nie), dasselbe streng aus den Wochenmitteln, in mindestens 80 % der Abflugwochen (mindestens 4) günstiger und auch in zwei der letzten drei Wochen.
- **Stand 30.12. (eine Saison):** 22 Abflugtage hin (20.12.–13.01.), 26 zurück (14.12.–13.01.), je 5 Abflugwochen. Hamburg → Gran Canaria 29–100 Tage vorher: −24 bis −38 %, in jeder Abflugwoche günstiger → „Abwarten“, üblicher Preis am Fristtag 109 €. Zurück: kein verlässlicher Vorteil → kein „Abwarten“ mehr. An jeweils ausgelassenen Abflugwochen geprüft: hin −22 % je Fall (−29 bis −14), zurück rät er nie zum Warten. Gegen die frühere Regel (30-Tage-Modell) auf den gemeinsamen Fällen ab 16.11.: hin −18,9 statt −13,5 % – in jeder Abflugwoche besser, die Differenz ist aber noch nicht gesichert (−19,6 bis +8,6); zurück bringen beide nichts.
- **Kein allgemeiner Preisverfall:** Im selben Zeitraum wurden Abflüge, die noch 98–220 Tage entfernt waren, binnen 28 Tagen 11–15 % teurer.
- **Schon günstig:** Preis im unteren Viertel der üblichen Fristpreise → „Jetzt buchen“; zwischen Viertel und Mitte entscheidet eine eigene Bilanz. Unter 80 € gibt es bei Hamburg → Gran Canaria noch keine Erfahrung.
- **„Binnen 14 Tagen günstiger“** (logistische Regression, vorher 30 Tage): Mit 30 Tagen war nur *ein* Stichtag prüfbar, die damals genannten −16 % stammten allein vom 20.–29.11. Mit 14 Tagen: 6 Wochen-Stichtage, Skill 0,232 (95 %: 0,13–0,32), in jeder Woche besser als die Pauschalquote, gut geeicht. Fast alles kommt aus Vorlauf und Ferien.
- **Bereiche zweifach gruppiert** (Abflugwoche × Beobachtungswoche): Alle Abflugtage erleben dieselben Marktwellen (am 27.11. fielen 20 % aller Tage um mehr als 3 %), einfach gruppierte Bereiche sind viel zu eng.
- **Geprüft und verworfen:** Googles typischer Preis (nur heutiger Stand = Wissen aus der Zukunft, bringt nichts), Marktbewegung, eigener Verlauf, Preisstufen, Wochentag, Auslastung; Stoppregeln (Zielpreis, Hazard, Quantil, erste Senkung) schlagen das Warten bis zur Frist nicht.
- **Kandidat, noch nicht umgestellt:** spätere Frist. 3 Tage vorher war es bisher in beiden Richtungen 8–12 % günstiger als 14 Tage vorher, aber nur 9 bzw. 11 Abflugtage, alle um Weihnachten, und ausgebuchte Flüge fallen aus dem Vergleich. Umstellen erst ab 10 Abflugwochen und wenn der Bereich der Differenz die Null ausschließt.
- **Prüfwerkzeug:** `tools/prognose_test/` (Export aus der Datenablage, `test2.py` der Zweitprüfung, `warteregel.py`, `dauertest.py`). Eine Änderung am Rat wird nur übernommen, wenn sie dort besteht.
- **Daten für später (seit 30.12.):** `obs/` hält jetzt auch fest, wenn geprüft wurde und es keinen Direktflug gab (`min` leer), dazu zweitgünstigster Preis und Abflugzeit. Kiwi liefert Hamburg ⇄ Gran Canaria zweimal täglich lückenlos über 330 Tage und fünf weitere Flughäfen täglich für die nächsten 31 Tage (für ein späteres Last-Minute-Modell). Vorher fehlten seit dem 13.12. rund 41 % der Tagespreise.

## Meine Reisen und Tipps

- **Meine Reisen:** In „Fester Termin“ und „Flexibel suchen“ lässt sich jede Suche mit ☆ merken. Der Überblick zeigt dann täglich den aktuellen Bestpreis, die Änderung seit dem Merken und einen kleinen Preisverlauf. Gespeichert wird nur im Browser (localStorage), nichts landet im öffentlichen Repo.
- **Drei Tipps in „Flexibel suchen“:** am günstigsten, nur Direktflüge (falls der günstigste Weg einen Stopp hat) und „mehr Urlaub fürs Geld“ (mehr Nächte für höchstens ~15 % Aufpreis).

## Flugsuche (entfernt am 30.12.2026)

Der Reiter „Flugsuche“ (beliebige Strecken, „Überall“, alle Flüge mit Umstieg) und die Sammlung dafür (Aviasales/Ryanair „Entdecken“) sind entfernt – für andere Strecken ist Google Flights besser. Gemerkte Flugsuchen werden in „Meine Reisen“ ausgeblendet.

### Last Minute und Ferienstrom (30.12.2026)

- **Kurz vor Abflug (≤ 14 Tage)** gibt es keine Prognose: Es sind erst wenige Abflugtage vorbei (alle im Dezember), ein Rückblick-Test ist so noch nicht möglich. Stattdessen zeigt der Rat, was bisher passierte: wie oft es in den letzten 14 Tagen noch mindestens 3 % günstiger wurde und wie sich der Preis von 14 auf 3 Tage vorher im Mittel geändert hat. Steigt er im Mittel, heißt es „jetzt buchen“.
- **Ferienstrom:** Hinflug zum Ferienbeginn und Rückflug zum Ferienende (Schulferien SH) sind „mit dem Strom“ und meist teuer; die Gegenrichtung ist meist deutlich günstiger, oft bis kurz vor Abflug (Beispiel: Hamburg → Gran Canaria an Neujahr für 43 €). Der Tag zeigt das als Hinweis; der Last-Minute-Reiter vergleicht je Ferien die aktuellen Mittelpreise mit und gegen den Strom.
- Der „Abwarten“-Rat wurde getrennt nach Ferienstrom geprüft und hilft in allen drei Gruppen (gegen den Strom −7,7 %, ohne Ferien −3,6 %, mit dem Strom −7,9 % gegenüber sofortiger Buchung).
- Mit installiertem Sammler holt ein Knopf im Last-Minute-Reiter die Google-Preise aller 12 Last-Minute-Strecken für die nächsten 3 Wochen.

### Browser-Sammler 1.1: ohne Tabs, 1× täglich, feste Reihenfolge (30.12.2026)

- Die Erweiterung lädt Google-Flights-Suchseiten direkt (wie die fli-Bibliothek: die Flüge stehen in der Seite, `ds:1`), **ohne Tabs oder Fenster**. Eine Seite dauert knapp eine Sekunde (rund 240 KB).
- **Automatik 1× täglich** (einstellbar: 1×/2× täglich, alle 6 Std., aus), solange Chrome läuft; war Chrome zur geplanten Zeit zu, läuft sie beim nächsten Start – aber nie öfter als eingestellt. Je Lauf bis 300 Seiten (≈ 70 MB, 4–5 Minuten, 2 Seiten gleichzeitig).
- **Reihenfolge** (Auftragsliste `data/sammler_jobs.json`, schreibt der Radar bei jedem Bau): **1 Hamburg ⇄ Gran Canaria direkt** (bis 11 Monate, Wunsch-Aktualität 1/3/7 Tage) · **2 Zwischenstopps + Multistopp** (3/5/10 Tage) · **3 Rest** (Last Minute). Streng: 2 erst, wenn in 1 nichts mehr fällig ist. Von SerpApi geprüfte Tage zählen als erledigt.
- Eine Suche deckt bis zu 7 Flughäfen ab; Strecken ohne Flug in der Liste gelten als „kein Nonstop-Flug an diesem Tag“. Die Lieferung (`pg`) übernimmt die Inbox als Quelle `g`, für Hamburg ⇄ Gran Canaria auch in Preisverlauf und Preisstufen.
- Die Knöpfe auf der Seite (Last Minute, Zwischenstopps „Top 6“, „Zeitraum mit Google aktualisieren“) nutzen denselben Weg; Last Minute braucht 42 Suchen (≈ 20 s).
- Leitet Google um (Cookie-Zustimmung, Roboter-Prüfung) oder bremst, hört der Lauf auf und pausiert 1–3 Stunden. Nichts davon wird umgangen.
- **Datenstand** (Startseite oben + „So funktioniert's“): je Bereich, wie viel Prozent der Suchen×Tage höchstens 1 Tag / 1 Woche / 2 Wochen alt sind, und je Quelle, wann sie zuletzt geliefert hat (Ortszeit).

### Zwischenstopps gebündelt, gebremste Seiten (30.12.2026)

- Der Sammler fragt Zwischenstopps und Multistopp gebündelt ab: {Hamburg, Lübeck, Gran Canaria, Mallorca} → 7 Stopp-Flughäfen und zurück (Art `zw`). Das sind **24 statt 56 Suchen je Abflugtag**, alle 363 benötigten Strecken bleiben abgedeckt. Kein Flughafen steht auf beiden Seiten einer Suche – sonst lässt Google die Flüge dorthin weg (getestet: 7 Städte → {…, Mallorca} lieferte 49 statt 114 Flüge).
- Google antwortet beim Bremsen manchmal mit einer kurzen Seite ohne Flüge (`[[…],[[8,…]]]`). Die zählt nie als „kein Flug“: 6–10 s warten, bis zu 3× neu versuchen; bleiben 3 Seiten gebremst, pausiert der Lauf 2 Stunden.
- „Kein Flug“ speichert die Inbox nur für Strecken, die der Radar braucht.
- **Ab 1.3.0: gleichmäßiger Takt statt Häppchen.** Messung 29./30.12.: Bei ~1 Seite/s bremste Google nach ~300 Seiten, bei ~2 Seiten/s (1.2.1, 3 gleichzeitig) nach 96–180 Seiten, danach war 1–2 Std. Sperre. Das passt zu einem „Topf“ mit ~100 Seiten, der sich mit ~0,6–0,7 Seiten/s nachfüllt. Schübe leeren den Topf und kosten jedes Mal eine Sperre (1.2.1 schaffte so nur ~150 Seiten/Std.). 1.3.0 fragt deshalb eine Seite nach der anderen ab:
  - Start mit 1 Seite alle 2 s (30/Min.). Nach je 10 Min. ohne Bremse +10 %, nie über die gemerkte Obergrenze.
  - Neue Bremse (nach guten Seiten): Obergrenze = 85 % des Tempos, bei dem es passierte; Tempo −40 %; 2 Min. Ruhe. Bleibt die nächste Seite gebremst: Pause 30 → 60 → 120 Min.
  - Noch gesperrt (erste Seite nach der Pause gebremst): nur diese eine Abfrage, das Tempo bleibt.
  - 24 Std. ohne Bremse: Obergrenze +5 %, damit der Sammler das Maximum wiederfindet.
  - Abschnitte von bis zu 12 Min., dann Lieferung an den Radar und nach 30 s weiter.
  - „Live bei Google prüfen“ auf der Seite hat Vorrang: die Automatik hält nach der laufenden Seite an und macht danach weiter.
  - Jede Lieferung bringt Messwerte mit (Tempo, Obergrenze, Bremsereignisse). Der Radar legt sie in `meta/sammler_diag.jsonl` ab; die Info-Seite zeigt Tempo, Seiten und Bremsungen der letzten 24 Std.
  - Test gegen ein nachgebautes Google mit Topf-Bremse (420 s, verkürzt): zwei Bremsungen, im Schnitt 72 % der Grenze. Ob er sich danach einpendelt, zeigte der Test nicht.
  - **1.3.1: fester Takt, 1 Seite alle 3 s, kein Hochtasten.** Nachgerechnet hätte 1.3.0 nach rund 1 Std. gebremst: ein voller Topf verdeckt lange, dass das Tempo zu hoch ist. Die Topf-Werte (57–129 Seiten, 0,57–0,81/s) sind nur eine Annahme aus zwei Messungen. Pausen 15 → 30 → 60 → 120 Min. mit je einer Kontrollabfrage messen die Erholzeit.
  - **1.3.2: läuft ohne Klick.** 1.3.0/1.3.1 starteten nach dem Neuladen nicht, wenn noch eine Pause der alten Version lief (erst 3 Std. später). Jetzt prüft ein Wächter alle 5 Min. und startet selbst; Abfragen brechen nach 45 s ab; Seiten gelten erst nach dem Senden als erledigt; der Rechner bleibt wach, solange etwas fällig ist; das Fenster zählt live.
  - **Kiwi für Zwischenstopps (30.12.):** 363 Teilstrecken × 180 Tage, 31 Tage je Abruf, höchstens 500 Abrufe je Lauf und 2.400 am Tag; bleibt ein Rest, stößt `radar.yml` selbst den nächsten Lauf an (`mode=kiwi`). Zählt nur, wo andere Quellen fehlen oder älter als 3 Tage sind; Anzeige „ca.“. Dazu Last Minute ab den anderen Flughäfen: täglich das nächste 31-Tage-Fenster (10 Abrufe), zählt schon ab 1 Tag Alter. Test: 85 % in ±10 % um frische Google-Preise, Median +4 €.
  - **Korrektur der Messung:** Am 30.12. lief laut Protokoll noch 1.1.x (2 gleichzeitig), nicht 1.2.1. Gebremst wurde nach 96–180 Seiten bei nur ~0,3–0,6 Seiten/s im Schnitt. Auch eine feste Seitenzahl je Stunden-Fenster ist damit möglich.
  - **Googles Grenze, neu bestimmt (30.12. abends):** 7 Bremsungen zwischen 12:57 und 18:51 Uhr passen zu einem Vorrat von ~200 Seiten, der sich mit ~1,4 Seiten je **Minute** auffüllt (≈ 80 je Stunde im Mittel über 6 Stunden). Die frühere Schätzung 0,6 je Sekunde war falsch: Auch bei 1 Seite je 3 s bremste Google nach 213 Seiten. Ganz erklärt das Modell es nicht: Um 19:07 Uhr war Google nach 15 Min. Pause noch zu, obwohl ~20 Seiten hätten gehen müssen – nach einer Bremse gibt es also wohl zusätzlich eine Sperrzeit. Gesichert ist nur der Durchschnitt. Deshalb Reihenfolge der Zwischenstopps: erst Abflug in 30, dann 60, dann 120 Tagen; den Rest deckt solange Kiwi ab.
  - **Inbox ohne „concurrency“ (30.12.):** GitHub behielt je Gruppe nur einen wartenden Lauf und verwarf so Teillieferungen (106 Seiten, nachgeholt). Jetzt legen alle Teile gleichzeitig ab und wiederholen bei Konflikt.
  - Umgangen wird die Bremse nicht: keine wechselnden IPs, kein VPN, keine gelöschten Cookies. Der Sammler bleibt unter Googles Grenze. Knopf „Jetzt alles holen“ im Fenster der Erweiterung.

### SerpApi: Kontingent bis zum letzten Abruf nutzen (30.12.2026)

- Der Rest wird gleichmäßig nach Zeit bis zur Erneuerung verteilt: jeder Lauf bekommt den Anteil der Stunden seit dem letzten Lauf (fällt ein GitHub-Lauf aus, holt der nächste ihn nach; Läufe kurz hintereinander kosten nichts extra). Am letzten Tag vor der Erneuerung geht alles raus, was übrig ist. Keine Reserve mehr, Stundenlimit des Kontos wird beachtet.
- Reihenfolge streng wie beim Sammler: 1 Hamburg ⇄ Gran Canaria, 2 Zwischenstopps + Multistopp (immer dabei, nicht nur im großen Tarif), 3 Last Minute. Tage, die der Sammler gerade frisch geholt hat, zählen als geprüft.
- SerpApi läuft auch weiter, wenn Google direkt wieder liefern sollte.

### Weiterlernen auf Dauer (30.12.2026)

Alles unten passiert von selbst, es gibt nichts zu pflegen. Stand auf der Info-Seite unter „So lernt der Radar weiter“, je Tag in `meta/learn.json`.

- **Bei jedem Lauf wird neu gelernt** – 14-Tage-Modell, Warte-Bilanz, Kurve und Tagebuch aus allen gespeicherten Preisen.
- **Reichweite:** Ohne Vorjahr gilt die Erfahrung höchstens 45 Tage über den letzten geprüften Abflug hinaus (`REICHT`), danach heißt es „Beobachten“. Vorher galt das Winter-Muster auch für März und April.
- **Jahreszeit:** Sobald es dieselbe Jahreszeit schon einmal gab (mindestens 4 Abflugwochen), zählt genau diese (±28 Tage um die Abflugwoche, `SAISON`), sonst die letzten 16 Abflugwochen. Sonst würde das Winter-Muster im zweiten Winter vom Sommer überdeckt.
- **Ferien** bleiben gespeichert, wenn sie vorbei sind (`holidays.py`). Vorher verschwanden sie nach 30 Tagen, das Modell hätte Weihnachten dann als normale Woche gelernt.
- **Rechenzeit:** Ein Jahr Daten in 17 statt 349 Sekunden (gleiche Ergebnisse, Zahl für Zahl verglichen).
- **Schutz der Lerndaten:** Preisverläufe werden erst vollständig geschrieben, dann ersetzt; je Woche ein Sicherungsstand (`archive/`, 8 Wochen); fehlt oder schrumpft die Datei, ergänzt der Radar sie daraus; hochgeladen wird nur, wenn nicht weniger Preise drin sind als vorher.
- **Feste Paketversionen** (`requirements.txt`): Ein fremdes Update legt den Radar nicht lahm. Gehen sie einmal nicht mehr, nimmt der Lauf `requirements-offen.txt`.
- **Tägliche Preise auch ohne Sammler:** SerpApi fragt Hamburg ⇄ Gran Canaria für die nächsten 60 Tage jeden Tag ab. Nachgestellt mit 40 % ausgefallenen Läufen: 44–45 von 45 Tagen erfasst.
- **Test in künstlichen Preiswelten** (`tools/prognose_test/dauertest.py`): ohne Muster rät er in 0–5 % der Fälle fälschlich zum Warten, ein echtes −25-%-Muster erkennt er je nach Marktunruhe zu 50–67 %. Dreht sich das Muster (Winter → Sommer), liegt er im Übergang ein bis zwei Monate lang noch in etwa einem Viertel bis zur Hälfte der Fälle falsch, danach nicht mehr. Im zweiten Winter erkennt er das Muster im September zu 49 %, im Oktober und November zu 75–88 % wieder, im Dezember zu 33 % (dann ragt schon das Frühjahr ins Fenster; er rät dort eher „Beobachten“ als falsch „Abwarten“).
- **Meldet, stellt aber nicht um:** Ob eine spätere Frist (10, 7 oder 3 Tage) besser wäre, prüft der Radar mit und zeigt es an. Umgestellt wird von Hand, frühestens nach 10 Abflugwochen.

### Prognose-Tagebuch (30.12.2026)

- `radar/diary.py` notiert je Strecke und Abflugtag, was die Seite geraten hat, und prüft es später an echten Preisen: am Fristtag (14 Tage vor Abflug), bei späterem Rat beim Abflug. Abwarten stimmt bei mehr als 3 % günstiger, Buchen, wenn nicht; Beobachten, wenn der Preis bis dahin irgendwann so tief war.
- Dazu nach 14 Tagen die Eichung: Wurde es so oft günstiger, wie die Seite sagte?
- Am 30.12. abends neu gestartet, weil sich die Regel geändert hat (vorher nur wenige Stunden notiert). Mit Handrechnung geprüft.

### Auslastung und weitere Preisquellen (30.12.2026)

- `radar/eurostat.py` → `load_routes`: Fluggäste an Bord, angebotene Sitze und Flüge je Monat für alle Direktstrecken nach Gran Canaria (HAM, HAJ, BER, DUS, CPH, BLL, je beide Richtungen; LBC hat keine Eurostat-Streckendaten), monatlich neu, ohne Schlüssel. Daten bis Dezember 2024 (Eurostat veröffentlicht Streckendaten mit großem Abstand).
- Seite: Info → „Auslastung: wie voll die Flüge waren“ (Monatskurve Hamburg ⇄ Gran Canaria, Tabelle aller Abflughäfen); Tagesansicht: Auslastung des Abflugmonats in den Vorjahren.
- Als Prognose-Merkmal getestet und verworfen: Auslastung des Abflugmonats (Rückblick-Test 0,329 → 0,307), zusätzlich Sitzangebot (0,262); Abwarten-Ersparnis jeweils schlechter.
- Preisquellen getestet: Ignav (Playground ohne Anmeldung) liefert für HAM → LPA exakt Googles Flüge und Preise (gleiche Flugnummern, Preise, Flugzeugbezeichnungen, CO₂-Werte) – also Google-Daten, keine neue Quelle. Markt Spanien gleiche Preise, Markt UK nur in Pfund umgerechnet. Sabre, Travelport: nur mit Reisebüro-Vertrag. FlightLabs: kein Gratistarif (Test 7 Tage/50 Anfragen, danach ab 24,99 $/Monat), Herkunft der Preise nicht angegeben. OAG: 14 Tage Test, danach Preise erst nach Anmeldung.

### Quellen-Vergleich (Stand 30.12.2026, eigene Tests)

| Quelle | Daten | Zugang / Kosten | dauerhaft? | Bedingungen, Speicherung | Test | Ergebnis |
|---|---|---|---|---|---|---|
| Ryanair MCP (offiziell, services-api.ryanair.com/mcp-server) | laut Doku 11 Werkzeuge inkl. Preisen | ohne Schlüssel, gratis | Preis-Werkzeuge fehlen live | keine eigenen Bedingungen; Ryanair-Nutzungsbedingungen: nur privat, nicht kommerziell | live: nur 2 Werkzeuge (Flughäfen, Strecken), Preis-Werkzeuge „tool not found“ | Strecken ja: HAM → 7 Ziele, LPA → 30, reine Ryanair-Umstiege HAM→LPA nur über DUB, OPO, STN. Keine Preise |
| Ryanair Preis-Schnittstelle (im Radar) | Tagesbestpreis je Strecke | ohne Schlüssel, gratis | inoffiziell, läuft stabil | wie oben | gegen ryanair.com, LPA→DUB 8.–12.1.: 3× gleich, 2× bis 1,7 % höher | bleibt |
| KAYAK | Metasuche (Airlines + Portale), unabhängig von Google | nur Partner mit Firma/Website, Antrag | – | Preise und Limits erst nach Freigabe | kein Antrag (bräuchte Firma) | nein |
| Cirium Sky | Flugpläne, Status, Verspätungen | befristeter Test, dann Vertrag | nein | FlightStats-Bedingungen: Zwischenspeichern höchstens 3 Tage | nicht getestet (nur Test, nicht dauerhaft) | nein |
| AirLabs | Live-Flüge, Flugpläne, Verspätungen | Konto nötig; Gratis-Paket, sonst ab ~19 $ je 10.000 | Gratis-Paket | auf der Seite nicht angegeben | ohne Konto nicht testbar | offen |
| Condor-Seite | Preiskalender | – | – | – | Kalender Jan. 2027 gegen Radar | live gleich wie Google (3.1.: 103,99 € = 104 €); Radar-Werte bis 18 h alt, Condor senkte am 30.12. Preise |
| Eurowings-Seite | – | – | – | – | Suchmaske lud im Test nicht | kein Abgleich |

GitHub-Suche: Die verbreiteten Projekte holen Google-Daten (fast-flights, Google-Flights-MCPs), nutzen dieselben Ryanair-Schnittstellen wie der Radar (2BAD/ryanair, Flyan, ryanair-mcp), lesen Wizz-Air- oder Kiwi-Seiten inoffiziell aus oder nutzen zwischengespeicherte Affiliate-Daten (whentofly). Keine neue dauerhafte Preisquelle.

### Papa-Zwischenstopp: Hannover, Koffer, Umsteigen (31.12.2026)

- **Frei wählbar:** 1–9 Personen, 0–9 Koffer (unabhängig davon), 0–7 Nächte am Stopp. 0 Nächte = am selben Tag weiter, nur mit bekannten Uhrzeiten und mindestens 2½ Std. zum Umsteigen (5 bei Flughafenwechsel).
- **Flughafen mit Auto:** `CAR = "HAJ"` in `radar/config.py`. `routes.papa()` sucht die Städte mit Flügen ab und nach Hannover (29 Städte, 136 Teilstrecken, 67 davon neu). Diese neuen Strecken stehen nur in `data/papa.json`; die anderen Reiter rechnen mit genau denselben Preisen wie vorher.
- **Daten:** alles über Kiwi in derselben Warteschlange wie bisher (`kiwi.legs`), nachgestellt im Mittel rund 650 statt 520 Abrufe am Tag. Alle Strecken von/nach Hannover, Hamburg, Lübeck und Gran Canaria kommen als Suche mit Fluggesellschaft, Zeiten und Kofferpreis (31 Tage je Abruf); ab 50 Angeboten ergänzt der Preiskalender die fehlenden Tage (geprüft: 284 von 284 Tagen vollständig). Nur die Strecken zu Zweitzielen (Mallorca) bleiben reine Kalender.
- **Koffer:** Preis je Strecke und Fluggesellschaft. Gegenprobe an 1.335 Flugtagen auf 30 Strecken gegen Kiwis eigenen Preis mit Koffer: 79 % auf ±3 € genau, 95 % auf ±10 €, mittlerer Fehler 2,20 €. Mehr Koffer als Personen: Preis des zweiten Koffers, wo Kiwi ihn verkauft, sonst geschätzt (doppelt, mindestens 60 €) und so beschriftet. Vueling, easyJet und einige andere verkaufen dort nur bis 15 kg, die Seite schreibt das fett dazu. Die Airline selbst kann davon abweichen.
- **Einmal umsteigen:** genau ein Umstieg, Ankunft am selben Tag (bis 1:30 Uhr nachts), 10-Tage-Fenster, nah alle 2, sonst alle 4 Tage neu.
- **Rechnung geprüft:** 407 Preise in 6 Einstellungen (1–9 Personen, 0–9 Koffer, 0–7 Nächte) mit eigener Logik aus den Rohdaten nachgerechnet, keine Abweichung.

### Kiwi.com als unabhängige Vergleichsquelle (30.12.2026)

- `radar/kiwi.py`: Preiskalender von Kiwi.com (Online-Reisebüro, unabhängig von Google) über die öffentliche Schnittstelle der Website, ohne Schlüssel. Vorher getestet: antwortet vom GitHub-Server (31 Tage je Abruf, unter 1 s).
- Hamburg ⇄ Gran Canaria bis zum Ende des Horizonts: günstigster Nonstop-Preis (`k`) und günstigste Verbindung mit Umsteigen (`kz`), ohne „Versteckte-Stadt“- und Wegwerf-Tickets; alle 12 Std. (44 Abrufe, höchstens 1 je Sekunde). Bei 403/429 sechs Stunden Pause, keine Umgehung.
- Kiwi-Preise sind Reisebüro-Preise (im Test meist 3–10 € über Condor bzw. Google), deshalb nur Vergleich: Tagesansicht „Zum Vergleich bei Kiwi.com“, Info-Seite unter „Woher die Preise kommen“. Hauptpreis, Prognose und Datenstand bleiben bei den Airline-Preisen.
- Nicht eingebaut: Proxys gegen Googles Bot-Erkennung und Wizz Air (Bot-Schutz Kasada, Screen Scraping laut Bedingungen untersagt; Wizz-Flüge liefert Google schon mit).

