# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.2.2] - 2026-12-09

### Fixed

- The next-page click no longer dies with a raw
  `ElementNotInteractableException` when the site's pager arrow
  (`#___nextPageMobile`) cannot be natively clicked — off-screen in the
  mobile layout or covered by an overlay. Each round now tries a native
  click (after scrolling the button into view) and then a scripted click,
  and a click only counts as success once the reading canvas actually
  changes. A click the site silently swallows is retried with the next
  strategy instead of saving the wrong page; after all attempts fail, the
  error lists the candidate navigation controls.
- A lost WebDriver session (e.g. `InvalidSessionIdException` after a browser
  crash or a second app instance) no longer aborts the run with a traceback:
  the browser is restarted (up to twice) and the capture resumes from the
  current page — pages already on disk are kept.

### Added

- Single-instance guard: launching a second copy of TaghcheExtractor now
  shows a message instead of running two captures that fight over the same
  output folder and Firefox installation (the root cause of the
  session-death runs in the 2.2.1 logs).
- Smoke tests for the not-interactable pager arrow, the stuck-reader error,
  and session-loss detection.

## [2.2.1] - 2026-12-09

### Fixed

- Site navigation no longer aborts with a raw urllib3 read timeout on slow
  connections: the initial page loads with the `eager` strategy (DOM ready,
  not every asset), and a failed navigation is retried once, then reported
  as a clear network/site error instead of a traceback.
- Advancing to the next page waits for the button's *presence* instead of
  WebDriver's stricter "clickable" state (covered or zero-sized buttons now
  work), retries stale/intercepted clicks, and falls back to a scripted
  click. On timeout the error lists the page's candidate navigation
  controls, so a site markup change is immediately identifiable.
- An unusable output folder (e.g. a missing drive: `WinError 21 The device
  is not ready`) now raises a clear instruction to pick another folder
  instead of a bare `PermissionError`/`OSError`.

### Added

- Smoke test proving the unusable-output-folder error is clear.

## [2.2.0] - 2026-12-09

### Changed

- The GUI is now fully Persian with a right-to-left layout (Tahoma, RTL app
  direction): grouped sections with a header, tooltips on every field,
  Persian digits in progress/ETA, and scraper status lines translated to
  Persian in the GUI layer.
- Settings are grouped: the output folder stands alone, while the technical
  settings (additional margins, browser window size) moved into a collapsible
  «تنظیمات پیشرفته» group that is collapsed by default.
- The Capture button is now a prominent primary action («شروع دریافت») and
  the window title is Persian.

### Added

- Output-folder validation before a run starts: an empty folder warns, a zero
  window size warns, and a missing folder offers to be created (instead of
  failing later inside the scraper).
- The completion dialog offers «باز کردن پوشهٔ خروجی» and the failure dialog
  offers «باز کردن فایل گزارش», so recovery paths are one click away.
- Closing the window during a run now asks for confirmation before cancelling.

## [2.1.2] - 2026-12-09

### Added

- Timeout failures now explain themselves: the message names the failing
  element, the page number, and a diagnostic snapshot (current URL, page
  title, and which of the site's key elements are present), so markup
  changes are immediately visible instead of a bare "TimeoutException".
- The failure dialog now shows the path of `taghche_debug.log`.
- Rotating debug log (1 MB × 3 files) so long runs and repeated crashes
  cannot fill the disk.

### Changed

- Key user actions (capture start with its full settings, cancel,
  completion, and the Firefox/driver choices at launch) are logged with
  context.

## [2.1.1] - 2026-12-09

### Fixed

- Firefox detection no longer relies on geckodriver's own default-location
  probe, which misses per-user and custom-location installs and produced the
  "unable to find binary" error even though Firefox was installed. The
  scraper now locates Firefox itself — PATH, then the Windows registry
  (`SOFTWARE\Mozilla\Mozilla Firefox`), then the standard install
  directories — and passes the result explicitly as the browser binary.
  A portable `firefox/` folder next to the executable still takes precedence.

## [2.1.0] - 2026-12-09

### Added

- Pinned `vendor/geckodriver.exe` (0.37.1) committed to the repository; the
  PyInstaller spec bundles it, so the executable no longer depends on the
  builder's Selenium cache or on a runtime Selenium Manager download.
- Portable Firefox support: a `firefox/` folder next to the executable (with
  `firefox.exe` inside) is picked up automatically. The CI artifact is now a
  zip that bundles the exe together with a portable Firefox copy, so the
  release runs on machines without Firefox installed.
- A clear error message when no Firefox can be found, replacing the raw
  Selenium "unable to find binary" session-creation error.
- Tag releases now also attach the standalone `TaghcheExtractor.exe` next to
  the bundle zip, for machines that already have Firefox installed.

## [2.0.0] - 2026-12-09

A full rewrite: the monolithic script became a modular package with a
non-blocking GUI, cancellation, and resumable runs.

### Added

- Modular `taghche_extractor` package with separated responsibilities:
  `scraper.py` (Selenium engine), `imaging.py` (page processing),
  `pdf_builder.py` (PDF assembly), `gui.py` (Qt front-end).
- Capture runs on a background `QThread`; the window stays responsive and a
  **Cancel** button stops the run cooperatively, even mid-delay.
- **Resumable runs**: pages whose PNG already exists in the output folder are
  skipped, so an interrupted capture continues where it stopped.
- Measured ETA computed from the average of the last 10 page timings.
- PDF assembly via `img2pdf` (lossless, flat memory) with an automatic Pillow
  fallback when `img2pdf` is not installed.
- Settings persistence (output folder, margins, window size) via `QSettings`.
- Offline smoke tests (`tests/test_smoke.py`) covering imaging and PDF output.
- `requirements.txt` with pinned dependency versions.
- Portable PyInstaller spec that resolves geckodriver from the current user's
  Selenium cache instead of a hard-coded personal path.
- GitHub Actions CI (`.github/workflows/build.yml`) that runs the smoke tests
  and builds `dist/TaghcheExtractor.exe` on every push, uploading it as an
  artifact.

### Changed

- All site synchronization now uses explicit `WebDriverWait` timeouts instead
  of fixed sleeps; the only sleeps left are the deliberate inter-page delays,
  which are cancellation-aware.
- Next-page clicking retries on stale/intercepted elements and falls back to
  a synthetic JavaScript click.
- Margin semantics cleaned up: the original margins are trimmed from all four
  sides and the additional margins are added back as white padding (the old
  code trimmed only left/top and double-counted the paste offset).
- Page numbers are stamped with a real TTF font (Arial/Tahoma/Segoe UI with
  fallback) instead of the tiny default bitmap font.
- Logging moved to the standard `logging` module with a file handler next to
  the executable and a console handler in source runs.

### Fixed

- Data-URL prefix length corrected from 21 to 22 characters (the old value
  only worked because `base64` silently ignored the leftover comma).
- Crash on canvases without an alpha channel when building the paste mask.
- Fake ETA formula (`5 s × remaining pages`) replaced with measured timings.

### Removed

- The monolithic `extractor.py` (recoverable from git history).
- The keep-everything-in-memory image list used for the old PDF path.

## [1.0.0] - 2026-09-20

Retroactive summary of the untagged 2023–2026 history (first commit
2023-09-11, last 1.x commit `74c0851` on 2026-09-20).

### Added

- Initial page-capture script for taaghche.com (2023-09-11).
- PyQt5 GUI with progress bar (2023-09-11).
- Page numbers drawn onto captured images (2023-09-12).
- Grayscale output (2023-09-13).
- Single-PDF assembly of all captured pages.
- Bundled geckodriver and configurable output folder (2026-09-19).
- Debug logging to `taghche_debug.log` plus `faulthandler` crash capture.

### Fixed

- Runtime crashes and PDF/grayscale output bugs (2026-09-19).
- geckodriver lookup inside the frozen PyInstaller bundle (2026-09-20).
- PyInstaller missing Selenium's lazily loaded Firefox/remote modules
  (2026-09-20).
