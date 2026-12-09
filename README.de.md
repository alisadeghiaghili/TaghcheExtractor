# TaghcheExtractor

[![Build](https://github.com/alisadeghiaghili/TaghcheExtractor/actions/workflows/build.yml/badge.svg)](https://github.com/alisadeghiaghili/TaghcheExtractor/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](requirements.txt)
[![Version 2.2.1](https://img.shields.io/badge/version-2.2.1-blue.svg)](CHANGELOG.md)

[English](README.md) | [فارسی](README.fa.md) | **Deutsch**

TaghcheExtractor ist ein kleines Windows-Desktop-Tool für Menschen, die auf
taaghche.com lesen und eine offline- und druckfreundliche Kopie eines Buches
möchten, das sie bereits offen haben. Es durchläuft das Buch Seite für Seite
in einem echten Firefox-Fenster, das von Selenium<sup id="fnref-selenium"><a href="#fn-selenium">1</a></sup>
gesteuert wird, speichert jede Seite als sauberes Graustufen-Bild, stempelt
eine lesbare Seitenzahl darauf und fügt alles zu einer einzelnen
`result.pdf` zusammen.

Das ist deshalb wichtig, weil die Seiten erfasst werden, wie sie gerendert
werden — kein Druckdialog, keine manuelle Arbeit pro Seite — und weil ein
Lauf von Natur aus lang ist (höfliche Pausen zwischen den Seiten): Ein
abgestürzter oder manuell abgebrochener Lauf **setzt fort**<sup id="fnref-resume"><a href="#fn-resume">2</a></sup>,
wenn man Capture erneut drückt — ab der ersten fehlenden Seite.

## Funktionen

- Graustufen-Seitenbilder mit 300 DPI und zentrierter Seitenzahl unten.
- PDF-Erstellung per Klick aus allen Seiten (`img2pdf`, verlustfrei,
  geringer Speicherverbrauch).
- Reaktionsfähige GUI: das Erfassen läuft auf einem Hintergrund-Thread, mit
  Fortschrittsbalken, gemessener ETA und einer Cancel-Schaltfläche, die auch
  mitten in einer Verzögerung wirkt.
- Fortsetzbare Läufe: bereits erfasste Seiten werden übersprungen.
- Konfigurierbarer Ausgabeordner, weißer Rand (vier Seiten) und
  Fenstergröße; Einstellungen bleiben zwischen Läufen erhalten.
- Eingebaute höfliche Pausen zwischen den Seiten (0–5 s zufällig, plus
  15 s alle 25 Seiten), damit die Seite nicht bombardiert wird.

## Schnellstart

Sie brauchen Python 3.10 oder neuer unter Windows (entwickelt und
CI-getestet auf 3.13) sowie ein installiertes Firefox.

```bat
git clone https://github.com/alisadeghiaghili/TaghcheExtractor.git
cd TaghcheExtractor
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Alternativ können Sie die an den
[latest release](https://github.com/alisadeghiaghili/TaghcheExtractor/releases/latest)
angehängte Datei `TaghcheExtractor-windows-x64.zip` (oder das von CI für den
letzten `main`-Commit gebaute Artifact) herunterladen: ein zip mit der
selbstenthaltenden `.exe` plus einem portablen Firefox-Ordner. Entpacken Sie
es beliebig und starten Sie `TaghcheExtractor.exe` (siehe
[Entwicklung und Build](#entwicklung-und-build)). Eine standalone
`TaghcheExtractor.exe` ist zusätzlich als separates Asset angehängt —
geeignet für Maschinen mit installiertem Firefox (oder einem
`firefox`-Ordner daneben); sie bündelt weiterhin geckodriver.

## Verwendung

> Die Oberfläche ist auf Persisch (von rechts nach links). Die wichtigsten
> Schaltflächen sind «شروع دریافت» (Capture) und «لغو» (Cancel); die weißen
> Ränder sowie Breite/Höhe der Seite befinden sich in der einklappbaren
> Gruppe «تنظیمات پیشرفته» (Erweiterte Einstellungen).

1. Legen Sie den **Ausgabeordner** ein und anpassen Sie bei Bedarf die
   zusätzlichen weißen Ränder sowie Breite/Höhe der Seite.
2. Drücken Sie **Capture**. Firefox öffnet sich und navigiert zu
   taaghche.com; öffnen Sie dort das gewünschte Buch in der Lesansicht. Das
   Tool wartet bis zu 60 Sekunden auf den Seitenzähler (`#totalPages`) und
   beginnt dann.
3. Verfolgen Sie Fortschrittsbalken und gemessene ETA. **Cancel** stoppt den
   Lauf; Firefox wird sauber geschlossen und alles Bislang Erfasste bleibt
   auf der Festplatte.
4. Nach dem Abschluss enthält der Ausgabeordner `0.png … N.png`
   (Graustufen, 300 DPI) und `result.pdf`.
5. Wenn ein Lauf unterbrochen wurde, drücken Sie **Capture** erneut mit dem
   selben Ausgabeordner: vorhandene Seiten werden übersprungen und der Lauf
   fährt bei der ersten fehlenden Seite fort.

## Funktionsweise

Der GUI-Thread berührt nie direkt den Browser. `MainWindow` übergibt eine
`CaptureConfig` an einen `CaptureWorker` (`QThread`<sup id="fnref-qthread"><a href="#fn-qthread">3</a></sup>),
der `TaaghcheScraper` ausführt:

- `scraper.py` wartet explizit auf Seitenelemente, erfasst das Lesecanvas
  über `toDataURL` und wiederholt den Klick auf die nächste Seite bei
  veralteten oder überlagerten Elementen.
- `imaging.py` schneidet die konfigurierten Ränder ab, fügt weißen Rand
  hinzu, stempelt die Seitenzahl und wandelt in Graustufen um.
- `pdf_builder.py` schreibt `result.pdf` aus den gespeicherten Seitenbildern.

Fortschritt, Status und Abbruch fließen über Qt-Signale und ein abgefragtes
Abbruch-Flag zurück in die GUI — ohne gemeinsamen veränderbaren Zustand.

<details>
<summary>Technische Details</summary>

- **Synchronisation:** Jeder Site-Interaktion liegt ein `WebDriverWait` mit
  begrenztem Timeout zugrunde (60 s für den anfänglichen Seitenzähler, 30 s
  pro Element). Einzige Sleeps sind die bewussten Anti-Erkennungs-Verzögerungen,
  die alle 0,25 s auf Abbruch geprüft werden.
- **Fortsetzungs-Semantik:** Eine Seite wird übersprungen, wenn ihre `{n}.png`
  existiert und nicht leer ist. Der Lauf navigiert weiterhin Seite für Seite
  (die Seite garantiert kein direktes Springen), also spart die Fortsetzung
  Erfassungszeit, nicht Navigationszeit.
- **Rand-Mathematik:** Der Zuschnitt ist
  `(max(0, o.left − a.left), max(0, o.top − a.top), w − o.right + a.right, h − o.bottom + a.bottom)`,
  danach werden die zusätzlichen Ränder als weißer Rand um den Zuschnitt
  gelegt.
- **Canvas-Bytes:** Das Data-URL-Präfix `data:image/png;base64,` ist 22
  Zeichen lang; frühere Versionen nutzten 21 und funktionierten nur, weil
  Pythons `base64` Nicht-Alphabet-Zeichen ignoriert.
- **PDF:** `img2pdf` bettet die PNGs ein, ohne sie zu dekodieren; der
  Speicherverbrauch bleibt für Bücher mit hunderten Seiten konstant. Pillow
  ist die Alternative.

</details>

## Voraussetzungen und Grenzen

- Windows x64. Die Executable bündelt
  geckodriver<sup id="fnref-geckodriver"><a href="#fn-geckodriver">4</a></sup>
  selbst (auf 0.37.1 gepinnt im `vendor/`-Ordner des Repository), und das
  CI-Artefakt liefert zusätzlich einen portablen Firefox-Ordner mit; so
  läuft das Bundle auch auf Maschinen ohne Firefox. Eine nackte exe auf
  einer Maschine ohne Firefox gibt eine klare Anleitung statt eines rohen
  Selenium-Fehlers: Firefox installieren oder eine portable Kopie in einen
  `firefox`-Ordner neben der Executable legen.
- Die Seitenerfassung hängt vom aktuellen Markup von taaghche.com ab
  (`#canvas0`, `#totalPages`, `#___nextPageMobile`). Ein Site-Redesign kann
  sie brechen; Fehler werden ausdrücklich gemeldet und scheitern nicht
  stillschweigend.
- Die Pausen zwischen den Seiten sind absichtlich. Ein langes Buch dauert
  absichtlich lange; entfernen Sie sie nicht, um es zu beschleunigen.
- Nur das Lesecanvas wird erfasst; Cover, Menüs und Overlays gehören nicht
  zum Ergebnis.

## Projektstruktur

```text
main.py                      entry point: logging, crash handler, Qt bootstrap
taghche_extractor/
  gui.py                     settings form + QThread capture worker
  scraper.py                 Selenium engine: waits, retries, resume, cancel
  imaging.py                 margin crop/pad, page number, grayscale
  pdf_builder.py             img2pdf assembly with Pillow fallback
tests/test_smoke.py          offline smoke tests (imaging + PDF)
TaghcheExtractor.spec        portable PyInstaller build definition
requirements.txt             pinned dependencies
```

## Entwicklung und Build

Offline-Tests ausführen (kein Browser nötig):

```bat
python tests\test_smoke.py
```

Die Windows-Executable mit PyInstaller<sup id="fnref-pyinstaller"><a href="#fn-pyinstaller">5</a></sup> bauen:

```bat
pyinstaller TaghcheExtractor.spec --noconfirm
```

Die Spec findet geckodriver im Selenium-Cache des aktuellen Benutzers; der
Build funktioniert deshalb auf jedem Rechner. GitHub Actions baut dieselbe
exe bei jedem Push und lädt sie als Artifact hoch (siehe das Build-Badge
oben).

## Lizenz

Veröffentlicht unter der [MIT-Lizenz](LICENSE).

## Autor

Ali Sadeghi Aghili — [linktr.ee/aliaghili](https://linktr.ee/aliaghili)

---

<p id="fn-selenium"><strong>1.</strong> <em>Selenium (WebDriver)</em> — ein Tool, um einen echten Browser per Code zu steuern; dieses Programm öffnet damit Firefox, liest die Buchseiten und klickt sie durch. <a href="#fnref-selenium" aria-label="Zurück zum Text">↩</a></p>

<p id="fn-resume"><strong>2.</strong> <em>Fortsetzen (Resume)</em> — einen unterbrochenen Lauf weiterführen: Seiten, deren Bilder bereits auf der Festplatte liegen, werden übersprungen; ein erneuter Klick auf Capture setzt dort fort, wo der vorherige Lauf aufgehört hatte. <a href="#fnref-resume" aria-label="Zurück zum Text">↩</a></p>

<p id="fn-qthread"><strong>3.</strong> <em>QThread</em> — Qts Klasse für Arbeits-Threads; das Erfassen läuft auf einem separaten Thread, damit das Fenster reaktionsfähig und abbrechbar bleibt statt einzufrieren. <a href="#fnref-qthread" aria-label="Zurück zum Text">↩</a></p>

<p id="fn-geckodriver"><strong>4.</strong> <em>geckodriver</em> — das kleine Übersetzerprogramm zwischen Selenium und Firefox; es kann mit der Executable gebündelt oder zur Laufzeit automatisch gefunden/heruntergeladen werden. <a href="#fnref-geckodriver" aria-label="Zurück zum Text">↩</a></p>

<p id="fn-pyinstaller"><strong>5.</strong> <em>PyInstaller</em> — das Werkzeug, das das Python-Programm, seine Abhängigkeiten und den gebündelten Treiber in eine einzelne Windows-<code>.exe</code> packt. <a href="#fnref-pyinstaller" aria-label="Zurück zum Text">↩</a></p>
