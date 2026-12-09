# -*- coding: utf-8 -*-
"""Selenium capture engine for taaghche.com book pages.

Design notes:

* All site interaction goes through explicit waits (``WebDriverWait``) with
  bounded timeouts — never fixed sleeps for synchronization. The only sleeps
  are the deliberate anti-detection delays between pages, and those are
  cancellation-aware.
* The loop is resumable: a page whose PNG already exists on disk is skipped
  instead of being re-captured, so an interrupted run can be continued by
  simply pressing Capture again.
* Cancellation is cooperative: ``is_cancelled`` is polled between pages and
  during every delay, raising ``CaptureCancelled`` promptly.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import random
import shutil
import sys
import time

try:  # Windows-only; other platforms fall back to directory probing.
    import winreg
except ImportError:  # pragma: no cover
    winreg = None
from dataclasses import dataclass, field
from typing import Callable, Optional

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    ElementNotInteractableException,
    InvalidSessionIdException,
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# Force-bundle the lazily-loaded Firefox/remote driver modules so PyInstaller
# does not miss them (selenium imports them at runtime via __getattr__).
import selenium.webdriver.firefox.options as _fo  # noqa: F401
import selenium.webdriver.firefox.webdriver as _fw  # noqa: F401
import selenium.webdriver.remote.command as _rc  # noqa: F401
import selenium.webdriver.remote.errorhandler as _re  # noqa: F401
import selenium.webdriver.remote.remote_connection as _rconn  # noqa: F401
import selenium.webdriver.remote.webdriver as _rw  # noqa: F401

from .imaging import Margins, render_canvas
from .pdf_builder import build_pdf

LOG = logging.getLogger('taghche')

URL = 'https://taaghche.com/'
CANVAS_SELECTOR = '#canvas0'
TOTAL_PAGES_SELECTOR = '#totalPages'
NEXT_BUTTON_ID = '___nextPageMobile'

# A portable Firefox copy shipped next to the executable is picked up from
# this subdirectory (see the CI artifact, which bundles it).
PORTABLE_FIREFOX_SUBDIR = 'firefox'

# The data-URL prefix "data:image/png;base64," is 22 characters long.
_DATA_URL_PREFIX_LENGTH = 22

# How many times the browser may be restarted and the run resumed after a
# lost WebDriver session (crashes, second app instances killing the browser).
MAX_SESSION_RESTARTS = 2


class CaptureCancelled(Exception):
    """Raised when the user cancels a running capture."""


@dataclass
class CaptureConfig:
    """Everything the capture engine needs, in one immutable-per-run object."""

    output_dir: str
    window_width: int
    window_height: int
    additional_margins: Margins = field(default_factory=lambda: Margins(10, 10, 10, 10))
    original_margins: Margins = field(default_factory=lambda: Margins(26, 21, 29, 11))
    url: str = URL
    # Timeout (seconds) for the initial page to reveal its page counter.
    page_load_timeout: float = 60.0
    # Timeout (seconds) for per-page elements (canvas, next button).
    element_timeout: float = 30.0
    # Deliberate politeness delays between pages (anti-detection).
    min_delay: float = 0.0
    max_delay: float = 5.0
    pause_every: int = 25
    pause_seconds: float = 15.0
    dpi: int = 300
    # Explicit geckodriver; None means "let Selenium Manager find one".
    geckodriver_path: Optional[str] = None


@dataclass
class RunSummary:
    total_pages: int
    captured: int
    resumed: int
    elapsed_seconds: float
    pdf_path: str

    def as_dict(self) -> dict:
        return {
            'total_pages': self.total_pages,
            'captured': self.captured,
            'resumed': self.resumed,
            'elapsed_seconds': round(self.elapsed_seconds, 1),
            'pdf_path': self.pdf_path,
        }


# --------------------------------------------------------------------------
# geckodriver discovery
# --------------------------------------------------------------------------

def _find_geckodriver(root: str, max_depth: int = 3) -> Optional[str]:
    """Return the path of a real geckodriver.exe under ``root``, else None.

    Walks a few levels because the PyInstaller bundle may nest it.
    """
    if not root or not os.path.isdir(root):
        return None
    direct = os.path.join(root, 'geckodriver.exe')
    if os.path.isfile(direct):
        return direct
    base_len = len(os.path.abspath(root).split(os.sep))
    for dirpath, _dirs, files in os.walk(root):
        depth = len(os.path.abspath(dirpath).split(os.sep)) - base_len
        if depth >= max_depth:
            _dirs[:] = []
            continue
        if 'geckodriver.exe' in files:
            candidate = os.path.join(dirpath, 'geckodriver.exe')
            if os.path.isfile(candidate):
                return candidate
    return None


def resolve_geckodriver() -> Optional[str]:
    """Find a bundled or local geckodriver, or None for Selenium Manager."""
    roots: list[str] = []
    if getattr(sys, 'frozen', False):
        meipass = getattr(sys, '_MEIPASS', '')
        if meipass:
            roots.append(meipass)
        roots.append(os.path.dirname(sys.executable))
    roots.append(os.path.dirname(os.path.abspath(__file__)))
    roots.append(os.getcwd())
    for root in roots:
        found = _find_geckodriver(root)
        if found:
            return found
    return None


def _firefox_from_registry() -> Optional[str]:
    """Ask the Windows registry where Firefox is installed (per-machine and
    per-user installs, both the 64-bit and the 32-bit view).

    Layout (verified on Firefox 153): key ``SOFTWARE\\Mozilla\\Mozilla Firefox``
    holds ``CurrentVersion`` (e.g. "153.0.1 (x64 en-US)"); the subkey with that
    exact name contains ``Main`` with ``PathToExe`` / ``Install Directory``.
    """
    if winreg is None:
        return None
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            base = r'SOFTWARE\Mozilla\Mozilla Firefox'
            try:
                with winreg.OpenKey(
                        hive, base, 0, winreg.KEY_READ | view) as key:
                    version, _ = winreg.QueryValueEx(key, 'CurrentVersion')
                main_path = rf'{base}\{version}\Main'
                with winreg.OpenKey(
                        hive, main_path, 0, winreg.KEY_READ | view) as main:
                    for value_name in ('PathToExe', 'Install Directory'):
                        try:
                            value, _ = winreg.QueryValueEx(main, value_name)
                        except OSError:
                            continue
                        exe = (value if value.lower().endswith('.exe')
                               else os.path.join(value, 'firefox.exe'))
                        if os.path.isfile(exe):
                            return exe
            except OSError:
                continue
    return None


def _find_firefox_install() -> Optional[str]:
    """Locate the system Firefox independently of geckodriver's own probe.

    geckodriver only looks in a few "default" places; per-user installs,
    custom directories, or a missing registry entry make it report
    "unable to find binary" even though Firefox is installed. Checking PATH,
    the registry, and the standard directories ourselves and passing the
    result as an explicit ``binary_location`` avoids that whole class of
    failures.
    """
    for name in ('firefox.exe', 'firefox'):
        found = shutil.which(name)
        if found and os.path.isfile(found):
            return found
    found = _firefox_from_registry()
    if found:
        return found
    standard = (
        os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'),
                     'Mozilla Firefox', 'firefox.exe'),
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                     'Mozilla Firefox', 'firefox.exe'),
        os.path.join(os.environ.get('LOCALAPPDATA', ''),
                     'Mozilla Firefox', 'firefox.exe'),
    )
    for candidate in standard:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


# --------------------------------------------------------------------------
# the engine
# --------------------------------------------------------------------------

class TaaghcheScraper:
    """Drives Firefox through the whole book, one page image at a time."""

    def __init__(self, config: CaptureConfig):
        self.cfg = config

    # -- public API ---------------------------------------------------------

    def run(
        self,
        on_progress: Callable[[int, int], None],
        on_status: Callable[[str], None],
        is_cancelled: Callable[[], bool],
    ) -> RunSummary:
        """Capture every page and build the PDF.

        ``on_progress(page, total_pages)``, ``on_status(message)`` and
        ``is_cancelled()`` are plain callables so the GUI thread stays out of
        this module entirely.
        """
        started = time.monotonic()
        try:
            os.makedirs(self.cfg.output_dir, exist_ok=True)
        except OSError as exc:
            raise RuntimeError(
                f'the output folder cannot be used: {self.cfg.output_dir!r} '
                f'({exc}). Choose a different folder — e.g. one on the C: '
                f'drive.'
            ) from exc
        LOG.info(
            'capture started: output_dir=%s size=%dx%d geckodriver=%s',
            self.cfg.output_dir, self.cfg.window_width, self.cfg.window_height,
            self.cfg.geckodriver_path or resolve_geckodriver() or '<selenium manager>',
        )

        driver = self._launch_driver(on_status)
        captured = resumed = 0
        page_paths: list[str] = []
        restarts = 0
        try:
            total_pages = self._read_total_pages(driver)
            on_status(f'Total pages: {total_pages}')
            LOG.info('total_pages=%d', total_pages)

            page = 0
            while page <= total_pages:
                try:
                    self._raise_if_cancelled(is_cancelled)
                    path = os.path.join(self.cfg.output_dir, f'{page}.png')
                    if path not in page_paths:
                        page_paths.append(path)

                    if os.path.isfile(path) and os.path.getsize(path) > 0:
                        resumed += 1
                        on_status(f'Page {page}: already captured, resuming')
                        LOG.info('page %d exists, skipping capture', page)
                    else:
                        self._capture_page(driver, page, path)
                        captured += 1
                    on_progress(page, total_pages)

                    if page != total_pages:
                        self._polite_delay(page, is_cancelled)
                        self._click_next(driver, page, is_cancelled)
                    page += 1
                except Exception as exc:
                    if not self._is_session_loss(exc):
                        raise
                    if restarts >= MAX_SESSION_RESTARTS:
                        raise RuntimeError(
                            f'the browser session was lost on page {page} and '
                            f'restarting it did not help '
                            f'({MAX_SESSION_RESTARTS} retries). Captured pages '
                            f'are kept on disk — close any other '
                            f'TaghcheExtractor instances and press Capture '
                            f'again to resume where the run stopped.'
                        ) from exc
                    restarts += 1
                    LOG.warning(
                        'browser session lost on page %d — restarting '
                        '(%d/%d) and resuming', page, restarts,
                        MAX_SESSION_RESTARTS)
                    on_status('Browser session lost — restarting and resuming...')
                    try:
                        driver.quit()
                    except WebDriverException:
                        pass
                    driver = self._launch_driver(on_status)
                    total_pages = self._read_total_pages(driver)
                    LOG.info('total_pages=%d after restart', total_pages)

            pdf_path = build_pdf(
                page_paths,
                os.path.join(self.cfg.output_dir, 'result.pdf'),
                dpi=self.cfg.dpi,
            )
            elapsed = time.monotonic() - started
            LOG.info(
                'capture finished: captured=%d resumed=%d elapsed=%.1fs pdf=%s',
                captured, resumed, elapsed, pdf_path,
            )
            return RunSummary(
                total_pages=total_pages,
                captured=captured,
                resumed=resumed,
                elapsed_seconds=elapsed,
                pdf_path=pdf_path,
            )
        finally:
            try:
                driver.quit()
            except WebDriverException:
                pass

    # -- session-loss detection -------------------------------------------------

    _SESSION_LOSS_MARKERS = (
        'session does not exist',
        'session is not active',
        'session deleted',
        'invalid session id',
    )

    @classmethod
    def _is_session_loss(cls, exc: BaseException) -> bool:
        """True when ``exc`` means the WebDriver session died (not a page error).

        A lost session is recoverable: the run restarts the browser and
        resumes from the current page (already-captured pages are skipped).
        """
        if isinstance(exc, InvalidSessionIdException):
            return True
        if isinstance(exc, WebDriverException):
            message = str(exc).lower()
            return any(marker in message for marker in cls._SESSION_LOSS_MARKERS)
        return False

    # -- internals ----------------------------------------------------------

    def _describe_failure(self, driver) -> str:
        """Best-effort context for error messages: current URL, page title,
        and which of the site's key elements are present right now. This is
        what turns a bare TimeoutException into something diagnosable."""
        try:
            url = driver.current_url
            title = driver.title
        except WebDriverException:
            return 'the browser session was lost'
        present = []
        for name, selector in (('canvas', CANVAS_SELECTOR),
                               ('pageCounter', TOTAL_PAGES_SELECTOR),
                               ('nextButton', f'#{NEXT_BUTTON_ID}')):
            try:
                driver.find_element(By.CSS_SELECTOR, selector)
                present.append(name)
            except WebDriverException:
                pass
        return (f'url={url!r}, title={title!r}, elements present: '
                f'{", ".join(present) if present else "NONE"}')

    def _launch_driver(self, on_status: Callable[[str], None]) -> webdriver.Firefox:
        cfg = self.cfg
        geckodriver = cfg.geckodriver_path or resolve_geckodriver()
        if geckodriver and os.path.isfile(geckodriver):
            service = Service(geckodriver)
            on_status(f'Using geckodriver: {geckodriver}')
        else:
            service = Service()
            on_status('No bundled geckodriver; Selenium Manager will locate one')

        options = webdriver.FirefoxOptions()
        # 'eager': get() returns once the DOM is ready instead of waiting for
        # every image/asset — crucial on slow connections, where the default
        # strategy can exceed the WebDriver command timeout.
        options.page_load_strategy = 'eager'
        firefox_path = self._find_portable_firefox()
        if firefox_path:
            options.binary_location = firefox_path
            LOG.info('using portable Firefox: %s', firefox_path)
            on_status(f'Using portable Firefox: {firefox_path}')
        else:
            firefox_path = _find_firefox_install()
            if firefox_path:
                # Explicit binary_location: do not rely on geckodriver's own
                # default-location probe, which misses non-standard installs.
                options.binary_location = firefox_path
                LOG.info('using system Firefox: %s', firefox_path)
                on_status(f'Using system Firefox: {firefox_path}')
            else:
                LOG.warning('no Firefox found locally; letting geckodriver '
                            'try its default search')
                on_status('No Firefox found locally; letting geckodriver try '
                          'its default search...')

        on_status('Launching Firefox...')
        try:
            driver = webdriver.Firefox(service=service, options=options)
        except WebDriverException as exc:
            if 'unable to find binary' in str(exc).lower():
                raise RuntimeError(
                    'Firefox was not found on this computer. Install Firefox '
                    'from https://www.mozilla.org/firefox/ , or place a '
                    'portable Firefox copy in a "firefox" folder next to '
                    'TaghcheExtractor.exe (firefox.exe inside it).'
                ) from exc
            raise
        try:
            LOG.info('Firefox started, version=%s',
                     driver.capabilities.get('browserVersion'))
            margins = cfg.original_margins
            extra = cfg.additional_margins
            driver.set_window_size(
                cfg.window_width + margins.left + margins.right + extra.left + extra.right,
                cfg.window_height + margins.top + margins.bottom + extra.top + extra.bottom,
            )
            on_status('Navigating to the site...')
            self._navigate(driver)
            return driver
        except Exception:
            driver.quit()
            raise

    def _navigate(self, driver: webdriver.Firefox) -> None:
        """Open the site with one retry; surface network failures clearly.

        A slow connection can make the navigation exceed the WebDriver
        command timeout and abort with a raw urllib3 ReadTimeoutError; one
        retry absorbs transient hiccups and the final failure explains
        itself.
        """
        try:
            driver.get(self.cfg.url)
        except Exception as exc:  # the network layer varies; be broad on purpose
            LOG.warning('navigation to %s failed: %r — retrying once',
                        self.cfg.url, exc)
            try:
                driver.get(self.cfg.url)
            except Exception as exc2:
                raise RuntimeError(
                    f'taaghche.com did not respond within the timeout '
                    f'(attempt 1: {type(exc).__name__}; attempt 2: '
                    f'{type(exc2).__name__}: {exc2}). This is a network or '
                    f'site problem, not a capture bug — check that the site '
                    f'opens in a normal Firefox tab, then retry.'
                ) from exc2

    @staticmethod
    def _find_portable_firefox() -> Optional[str]:
        """Return firefox.exe from a portable copy next to the app, else None."""
        bases: list[str] = []
        if getattr(sys, 'frozen', False):
            bases.append(os.path.dirname(sys.executable))
        bases.append(os.getcwd())
        for base in bases:
            candidate = os.path.join(base, PORTABLE_FIREFOX_SUBDIR, 'firefox.exe')
            if os.path.isfile(candidate):
                return candidate
        return None

    def _read_total_pages(self, driver: webdriver.Firefox) -> int:
        """Wait until #totalPages holds a number, then return it."""

        def _ready(d: webdriver.Firefox):
            try:
                text = d.find_element(By.CSS_SELECTOR, TOTAL_PAGES_SELECTOR).text.strip()
            except (NoSuchElementException, StaleElementReferenceException):
                return False
            return int(text) if text.isdigit() else False

        try:
            total = WebDriverWait(
                driver, self.cfg.page_load_timeout, poll_frequency=1.0,
            ).until(_ready)
        except Exception as exc:
            context = self._describe_failure(driver)
            LOG.warning('page counter never appeared: %s', context)
            raise RuntimeError(
                f'the page counter (#totalPages) never appeared within '
                f'{self.cfg.page_load_timeout:.0f}s — the site may be down, '
                f'slow, or its markup may have changed ({context})'
            ) from exc
        return int(total)

    def _capture_page(self, driver: webdriver.Firefox, page: int, path: str) -> None:
        LOG.info('page %d: capturing', page)
        try:
            canvas = WebDriverWait(driver, self.cfg.element_timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, CANVAS_SELECTOR)))
        except TimeoutException as exc:
            context = self._describe_failure(driver)
            LOG.warning('page %d: the canvas never appeared: %s', page, context)
            raise RuntimeError(
                f'page {page}: the reading canvas ({CANVAS_SELECTOR}) did '
                f'not appear within {self.cfg.element_timeout:.0f}s — the '
                f'site may be slow or its markup may have changed ({context})'
            ) from exc
        data_url = driver.execute_script(
            "return arguments[0].toDataURL('image/png').substring(22);", canvas)
        png_bytes = base64.b64decode(data_url)

        image = render_canvas(
            png_bytes,
            original=self.cfg.original_margins,
            additional=self.cfg.additional_margins,
            page_number=page,
        )
        image.save(path, dpi=(self.cfg.dpi, self.cfg.dpi))
        LOG.info('page %d: saved %s', page, path)

    def _dump_button_candidates(self, driver, limit: int = 15) -> list[str]:
        """On failure, list plausible navigation controls for diagnosis:
        if the site renamed or restructured its pager, this shows what is
        actually on the page."""
        found: list[str] = []
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, '[id], button')
            for element in elements:
                element_id = (element.get_attribute('id') or '').lower()
                if ('page' in element_id or 'next' in element_id
                        or element.tag_name == 'button'):
                    element_class = (element.get_attribute('class') or '')[:30]
                    found.append(
                        f'{element.tag_name}#{element.get_attribute("id") or "-"}.{element_class}')
                if len(found) >= limit:
                    break
        except WebDriverException:
            pass
        return found or ['<none matched>']

    # -- page-advance helpers ----------------------------------------------------

    def _canvas_fingerprint(self, driver) -> Optional[str]:
        """SHA-256 of the reading canvas's current pixels, or None.

        Used to verify that a click actually advanced the page: a successful
        advance redraws the canvas, changing the fingerprint.
        """
        try:
            canvas = driver.find_element(By.CSS_SELECTOR, CANVAS_SELECTOR)
            data_url = driver.execute_script(
                "return arguments[0].toDataURL('image/png');", canvas)
        except WebDriverException:
            return None
        if not data_url:
            return None
        return hashlib.sha256(data_url.encode('utf-8')).hexdigest()

    def _wait_for_canvas_change(self, driver, before: str) -> bool:
        """Poll until the canvas fingerprint differs from ``before``."""
        timeout = min(self.cfg.element_timeout, 12.0)
        deadline = time.monotonic() + timeout
        while True:
            if self._canvas_fingerprint(driver) != before:
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.4)

    def _native_click(self, driver, button) -> None:
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
            button)
        button.click()

    @staticmethod
    def _scripted_click(driver, button) -> None:
        driver.execute_script('arguments[0].click();', button)

    def _click_next(self, driver: webdriver.Firefox, page: int,
                    is_cancelled: Callable[[], bool]) -> None:
        """Advance to the next page, verifying that the page actually changed.

        Waits for the button's *presence* rather than WebDriver's stricter
        "clickable" notion — a covered or zero-sized element still works with
        a native or scripted click — retries on stale/intercepted elements,
        and falls back to a synthetic click. On timeout it dumps the page's
        candidate navigation controls, so a site markup change is
        immediately identifiable from the error itself.
        """
        wait = WebDriverWait(driver, self.cfg.element_timeout)
        last_error: Optional[Exception] = None
        attempts = 0
        for _round in range(3):
            self._raise_if_cancelled(is_cancelled)
            try:
                button = wait.until(
                    EC.presence_of_element_located((By.ID, NEXT_BUTTON_ID)))
            except TimeoutException as exc:
                context = self._describe_failure(driver)
                candidates = self._dump_button_candidates(driver)
                LOG.warning('page %d: the next-page button never appeared: %s; '
                            'candidates: %s', page, context, candidates)
                raise RuntimeError(
                    f'page {page}: the next-page button (#{NEXT_BUTTON_ID}) '
                    f'did not appear within {self.cfg.element_timeout:.0f}s — '
                    f'the site markup may have changed. Currently on the '
                    f'page: {context}. Candidate controls found: '
                    f'{", ".join(candidates)}'
                ) from exc
            before = self._canvas_fingerprint(driver)
            for strategy_name, click in (
                    ('native', self._native_click),
                    ('scripted', self._scripted_click)):
                self._raise_if_cancelled(is_cancelled)
                attempts += 1
                try:
                    click(driver, button)
                except (StaleElementReferenceException,
                        ElementClickInterceptedException,
                        ElementNotInteractableException) as exc:
                    last_error = exc
                    LOG.warning('page %d: %s click attempt %d failed: %s',
                                page, strategy_name, attempts, exc)
                    continue
                if before is None or self._wait_for_canvas_change(driver, before):
                    LOG.info('page %d: advanced via %s click (attempt %d)',
                             page, strategy_name, attempts)
                    return
                LOG.warning('page %d: %s click was accepted but the page did '
                            'not change', page, strategy_name)
            self._sleep(1.0, is_cancelled)

        context = self._describe_failure(driver)
        candidates = self._dump_button_candidates(driver)
        raise RuntimeError(
            f'page {page}: the next-page button (#{NEXT_BUTTON_ID}) was '
            f'found, but {attempts} click attempts (native and scripted) '
            f'never advanced the page. The reader may be stuck (login wall, '
            f'captcha, or changed markup). Context: {context}. Candidate '
            f'controls found: {", ".join(candidates)}'
        ) from last_error

    def _polite_delay(self, page: int, is_cancelled: Callable[[], bool]) -> None:
        delay = random.uniform(self.cfg.min_delay, self.cfg.max_delay)
        if self.cfg.pause_every and page % self.cfg.pause_every == 0:
            delay += self.cfg.pause_seconds
            LOG.info('page %d: extra %ss pause', page, self.cfg.pause_seconds)
        self._sleep(delay, is_cancelled)

    def _sleep(self, seconds: float, is_cancelled: Callable[[], bool]) -> None:
        """Sleep in small slices so cancellation stays responsive."""
        deadline = time.monotonic() + seconds
        while True:
            self._raise_if_cancelled(is_cancelled)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.25))

    @staticmethod
    def _raise_if_cancelled(is_cancelled: Callable[[], bool]) -> None:
        if is_cancelled():
            raise CaptureCancelled()
