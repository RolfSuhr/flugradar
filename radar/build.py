"""Vorläufig: Lauf-Zusammenfassung als Seite (wird durch den echten Bau ersetzt)."""
import argparse, json, shutil
from pathlib import Path
from .store import read_runs

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--store"); ap.add_argument("--out")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    runs = read_runs(Path(a.store), 5)
    (out / "index.html").write_text("<!DOCTYPE html><html lang=de><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        "<meta name=robots content=noindex><title>Flugradar Gran Canaria</title><body style='font:17px system-ui;background:#0e4a6e;color:#fff;padding:30px'>"
        "<h1>Flugradar Gran Canaria</h1><p>Der Radar wird gerade eingerichtet und sammelt die ersten Preise.</p></body></html>")
    (out / "runs.json").write_text(json.dumps(runs, ensure_ascii=False, indent=1))
