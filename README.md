# TaghcheExtractor

[![Build](https://github.com/alisadeghiaghili/TaghcheExtractor/actions/workflows/build.yml/badge.svg)](https://github.com/alisadeghiaghili/TaghcheExtractor/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](requirements.txt)
[![Version 2.2.0](https://img.shields.io/badge/version-2.2.0-blue.svg)](CHANGELOG.md)

**English** | [فارسی](README.fa.md) | [Deutsch](README.de.md)

TaghcheExtractor is a small Windows desktop tool for people who read on
taaghche.com and want an offline, print-friendly copy of a book they already
have open. It walks the book page by page in a real Firefox window driven by
Selenium<sup id="fnref-selenium"><a href="#fn-selenium">1</a></sup>, saves every
page as a clean grayscale image, stamps a readable page number on it, and
assembles everything into a single `result.pdf`.

It matters because the pages are captured as they are rendered — no printing
dialog, no per-page manual work — and because the run is long-lived by design
(polite delays between pages), so it survives interruptions: a crashed or
cancelled run **resumes**<sup id="fnref-resume"><a href="#fn-resume">2</a></sup>
from the first missing page when you press Capture again.

## Features

- Grayscale, 300-DPI page images with a centered page number stamped at the bottom.
- One-click PDF assembly of all pages (`img2pdf`, lossless, low memory).
- Responsive GUI: capture runs on a background thread, with progress bar,
  measured ETA, and a Cancel button that works even mid-delay.
- Resumable runs: already-captured pages are skipped automatically.
- Configurable output folder, white margins (four sides), and window size;
  settings are remembered between runs.
- Polite inter-page delays (0–5 s random, plus a 15 s pause every 25 pages)
  built in, so the tool does not hammer the site.

## Quick start

You need Python 3.10 or newer on Windows (developed and CI-tested on 3.13)
and Firefox installed.

```bat
git clone https://github.com/alisadeghiaghili/TaghcheExtractor.git
cd TaghcheExtractor
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

The window opens. Alternatively, download the `TaghcheExtractor-windows-x64.zip`
attached to the [latest release](https://github.com/alisadeghiaghili/TaghcheExtractor/releases/latest)
(or the CI artifact built for the latest `main` commit): a zip containing the
self-contained `.exe` plus a portable Firefox folder. Extract it anywhere and
run `TaghcheExtractor.exe` (see [Development](#development-and-build)).
A standalone `TaghcheExtractor.exe` is attached as a separate asset too —
suitable for machines that already have Firefox installed (or a `firefox`
folder beside it); it still bundles geckodriver.

## Using it

> The GUI is in Persian (right-to-left). The main buttons are
> «شروع دریافت» (Capture) and «لغو» (Cancel); the white margins and the page
> width/height live in the collapsible «تنظیمات پیشرفته» (Advanced settings)
> group.

1. Set the **output folder**, and optionally the additional white margins and
   the page width/height.
2. Press **Capture**. Firefox opens and navigates to taaghche.com; open the
   book you want in its reading view. The tool waits up to 60 seconds for the
   page counter (`#totalPages`) to appear, then starts.
3. Watch the progress bar and the measured ETA. Press **Cancel** to stop;
   Firefox is closed cleanly and everything captured so far stays on disk.
4. When it finishes, your output folder holds `0.png … N.png` (grayscale,
   300 DPI) and `result.pdf`.
5. If a run was interrupted, press **Capture** again with the same output
   folder: existing pages are skipped and the run continues from the first
   missing one.

## How it works

The GUI thread never touches the browser. `MainWindow` hands a
`CaptureConfig` to a `CaptureWorker` (`QThread`<sup id="fnref-qthread"><a href="#fn-qthread">3</a></sup>)
which runs `TaaghcheScraper`:

- `scraper.py` waits explicitly for page elements, captures the reading
  canvas via `toDataURL`, and retries the next-page click on stale or
  intercepted elements.
- `imaging.py` trims the configured margins, adds white padding, stamps the
  page number, and converts to grayscale.
- `pdf_builder.py` writes `result.pdf` from the saved page images.

Progress, status, and cancellation flow back to the GUI through Qt signals
and a polled cancel flag — no shared mutable state.

<details>
<summary>Technical details</summary>

- **Synchronization:** every site interaction uses `WebDriverWait` with a
  bounded timeout (60 s for the initial page counter, 30 s per element). The
  only sleeps are the deliberate anti-detection delays, which are checked for
  cancellation every 0.25 s.
- **Resume semantics:** a page is skipped when its `{n}.png` exists and is
  non-empty. The run still navigates page by page (the site has no direct
  page-jump guarantee), so resuming saves capture time, not navigation time.
- **Margin math:** the crop box is
  `(max(0, o.left − a.left), max(0, o.top − a.top), w − o.right + a.right, h − o.bottom + a.bottom)`,
  then the additional margins are added as white padding around the crop.
- **Canvas bytes:** the data-URL prefix `data:image/png;base64,` is 22
  characters; earlier versions used 21 and only worked because Python's
  `base64` ignores non-alphabet characters.
- **PDF:** `img2pdf` embeds the PNGs without decoding them, so memory stays
  flat for books with hundreds of pages; Pillow is the fallback.

</details>

## Requirements and limitations

- Windows x64. The executable bundles
  geckodriver<sup id="fnref-geckodriver"><a href="#fn-geckodriver">4</a></sup>
  itself (pinned to 0.37.1 in the repository's `vendor/` folder), and the CI
  artifact additionally ships a portable Firefox folder next to it, so the
  bundle runs even on machines without Firefox. A bare exe on a machine
  without Firefox prints a clear instruction instead of a raw Selenium error:
  install Firefox, or place a portable copy in a `firefox` folder next to the
  executable.
- The capture depends on taaghche.com's current markup (`#canvas0`,
  `#totalPages`, `#___nextPageMobile`). A site redesign can break it; errors
  say so explicitly instead of failing silently.
- The inter-page delays are intentional. A long book takes a long time by
  design; do not remove them to speed things up.
- Only the reading canvas is captured; covers, menus, and overlays are not
  part of the output.

## Project layout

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

## Development and build

Run the offline tests (no browser needed):

```bat
python tests\test_smoke.py
```

Build the Windows executable with PyInstaller<sup id="fnref-pyinstaller"><a href="#fn-pyinstaller">5</a></sup>:

```bat
pyinstaller TaghcheExtractor.spec --noconfirm
```

The spec resolves geckodriver from the current user's Selenium cache, so the
build works on any machine. GitHub Actions builds the same exe on every push
and uploads it as an artifact (see the build badge above).

## License

Released under the [MIT License](LICENSE).

## Author

Ali Sadeghi Aghili — [linktr.ee/aliaghili](https://linktr.ee/aliaghili)

---

<p id="fn-selenium"><strong>1.</strong> <em>Selenium (WebDriver)</em> — a tool for driving a real browser from code; this program uses it to open Firefox, read the book pages, and click through them. <a href="#fnref-selenium" aria-label="Back to text">↩</a></p>

<p id="fn-resume"><strong>2.</strong> <em>Resume</em> — continuing an interrupted run: pages whose images already exist on disk are skipped, so pressing Capture again picks up where the previous run stopped. <a href="#fnref-resume" aria-label="Back to text">↩</a></p>

<p id="fn-qthread"><strong>3.</strong> <em>QThread</em> — Qt's worker-thread class; the capture runs on a separate thread so the window stays responsive and cancellable instead of freezing. <a href="#fnref-qthread" aria-label="Back to text">↩</a></p>

<p id="fn-geckodriver"><strong>4.</strong> <em>geckodriver</em> — the small translator program between Selenium and Firefox; it can be bundled with the executable or located/downloaded automatically at runtime. <a href="#fnref-geckodriver" aria-label="Back to text">↩</a></p>

<p id="fn-pyinstaller"><strong>5.</strong> <em>PyInstaller</em> — the tool that packs the Python program, its dependencies, and the bundled driver into a single Windows <code>.exe</code>. <a href="#fnref-pyinstaller" aria-label="Back to text">↩</a></p>
