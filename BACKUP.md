# Flugradar – Backup und Umzug

Dieses Backup enthält alles, um den Flugradar ohne GitHub weiterzubetreiben oder auf einem neuen GitHub-Konto neu aufzusetzen.

| Ordner/Datei | Inhalt |
|---|---|
| `code/` | Programm (Sammler `radar/`, Webseite `site/`, Workflow `.github/`) |
| `daten/` | Gesammelte Preise (`state/` = aktueller Stand, `obs/` = jede Beobachtung, `meta/` = Läufe, Ferien, Streckennetz) |
| `webseite/` | Fertig gebaute Webseite (Stand des Backups) – kann direkt auf jeden Webspace |
| `flugradar.bundle` | Komplettes Git-Archiv mit Verlauf (nur im manuellen Backup) |

## 1. Nur anschauen (ohne Internet-Abruf)

Die Seite lädt ihre Daten nach, deshalb nicht per Doppelklick öffnen, sondern kurz einen lokalen Server starten:

```
cd webseite
python3 -m http.server 8000
```

Dann im Browser `http://localhost:8000` öffnen.

## 2. Wieder auf GitHub (z. B. neues Konto)

1. Neues **öffentliches** Repository anlegen (öffentlich = Actions und Pages kostenlos).
2. Inhalt von `code/` hochladen (oder `git clone flugradar.bundle flugradar` und `git push`).
3. Daten zurückspielen: Inhalt von `daten/` als eigenen Branch `data` pushen:
   ```
   cd daten && git init -b data && git add -A && git commit -m Daten
   git push -f https://github.com/NAME/REPO.git data
   ```
4. *Settings → Pages → Source: GitHub Actions*.
5. *Actions → Flugradar → Run workflow*. Danach läuft alles alle 4 Stunden von selbst.

## 3. Ohne GitHub (eigener Rechner, Raspberry Pi, Server)

Voraussetzung: Python 3.12.

```
cd code
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp -r ../daten store            # bisherige Daten übernehmen
python -m radar.collect --store store --budget 500
python -m radar.stays   --store store --cities 10
python -m radar.build   --store store --out _site
```

`_site/` ist die fertige Webseite. Sie besteht nur aus Dateien und läuft auf jedem Webspace (z. B. per FTP/rsync hochladen) oder kostenlos bei Netlify/Cloudflare Pages.

Automatisch alle 4 Stunden (Linux/Mac, `crontab -e`):

```
23 */4 * * * cd /PFAD/code && . .venv/bin/activate && python -m radar.collect --store store --budget 500 && python -m radar.stays --store store && python -m radar.build --store store --out _site && rsync -a _site/ ZIEL/
```

## Hinweise

- Ein Backup ist eine Momentaufnahme. Ein frisches gibt es jederzeit auf der Webseite unter *So funktioniert's → Backup herunterladen*.
- GitHub pausiert geplante Läufe in öffentlichen Repositories nach 60 Tagen ohne Aktivität. Der Workflow meldet sich deshalb bei jedem Lauf selbst wieder an. Falls doch einmal pausiert: *Actions → Flugradar → Enable workflow*.
- Google und Ryanair haben keine offiziellen Schnittstellen. Ändern sie ihr Format, muss der Sammler angepasst werden – egal wo er läuft.
