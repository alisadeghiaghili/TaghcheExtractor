# -*- coding: utf-8 -*-
"""Smoke tests for the non-Selenium parts: imaging and PDF assembly.

Run with:  python tests/test_smoke.py
(No pytest dependency; exits non-zero on the first failure.)
"""

import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image  # noqa: E402

from taghche_extractor.imaging import Margins, render_canvas  # noqa: E402
from taghche_extractor.pdf_builder import build_pdf  # noqa: E402

ORIGINAL = Margins(left=26, top=21, right=29, bottom=11)
ADDITIONAL = Margins(left=10, top=10, right=10, bottom=10)


def _png_bytes(mode: str, size=(200, 300)) -> bytes:
    image = Image.new(mode, size, (120, 60, 200, 255) if 'A' in mode else (120, 60, 200))
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def test_render_rgba():
    result = render_canvas(_png_bytes('RGBA'), original=ORIGINAL,
                           additional=ADDITIONAL, page_number=7)
    # Crop box: x0=max(0,26-10)=16, y0=max(0,21-10)=11,
    #            x1=200-29+10=181, y1=300-11+10=299  ->  165x288 crop.
    # Canvas:    +10 on every side                    ->  185x308.
    assert result.size == (185, 308), result.size
    assert result.mode == 'L'
    print('ok  render_rgba ->', result.size, result.mode)


def test_render_rgb_no_alpha():
    result = render_canvas(_png_bytes('RGB'), original=ORIGINAL,
                           additional=ADDITIONAL, page_number=0)
    assert result.size == (185, 308), result.size
    assert result.mode == 'L'
    print('ok  render_rgb  ->', result.size, result.mode)


def test_build_pdf():
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for page in range(3):
            path = os.path.join(tmp, f'{page}.png')
            render_canvas(_png_bytes('RGBA'), original=ORIGINAL,
                          additional=ADDITIONAL, page_number=page).save(path, dpi=(300, 300))
            paths.append(path)
        pdf_path = build_pdf(paths, os.path.join(tmp, 'result.pdf'), dpi=300)
        with open(pdf_path, 'rb') as handle:
            assert handle.read(5) == b'%PDF-', 'output is not a PDF'
        assert os.path.getsize(pdf_path) > 1000
        print('ok  build_pdf  ->', os.path.getsize(pdf_path), 'bytes')


def test_build_pdf_rejects_empty():
    try:
        build_pdf([], os.path.join(tempfile.gettempdir(), 'x.pdf'))
    except ValueError:
        print('ok  build_pdf rejects empty page list')
    else:
        raise AssertionError('empty page list should raise ValueError')


def test_timeout_error_is_informative():
    """A canvas timeout must name the page, the selector, and the page
    context — never a bare 'TimeoutException'."""
    from selenium.common.exceptions import NoSuchElementException

    from taghche_extractor.scraper import CaptureConfig, TaaghcheScraper

    class StubDriver:
        current_url = 'https://taaghche.com/ebook/12345'
        title = 'Some book — taaghche'

        def find_element(self, by, value):
            raise NoSuchElementException('no such element')

    cfg = CaptureConfig(output_dir=tempfile.gettempdir(), window_width=800,
                        window_height=600, element_timeout=0.2)
    scraper = TaaghcheScraper(cfg)
    try:
        scraper._capture_page(
            StubDriver(), 3, os.path.join(tempfile.gettempdir(), 'never.png'))
    except RuntimeError as exc:
        message = str(exc)
        assert 'page 3' in message, message
        assert '#canvas0' in message, message
        assert 'taaghche.com' in message, message
        assert 'NONE' in message, message
        print('ok  timeout error is informative ->', message[:100], '...')
    else:
        raise AssertionError('expected RuntimeError with context')


def test_unusable_output_dir_reports_clearly():
    """A missing/unready drive must yield an instruction, not a bare OSError."""
    from taghche_extractor.scraper import CaptureConfig, TaaghcheScraper

    cfg = CaptureConfig(output_dir='Z:\\definitely-not-a-drive\\book',
                        window_width=800, window_height=600)
    scraper = TaaghcheScraper(cfg)
    try:
        scraper.run(lambda page, total: None, lambda message: None,
                    lambda: False)
    except RuntimeError as exc:
        message = str(exc)
        assert 'output folder' in message, message
        assert 'Z:' in message, message
        print('ok  unusable output dir ->', message[:90], '...')
    else:
        raise AssertionError('expected RuntimeError for an unusable folder')


def test_click_next_survives_not_interactable_arrow():
    """The mobile pager arrow is often not natively clickable
    (ElementNotInteractableException — the 2.2.1 crash). The engine must fall
    back to a scripted click and only accept it once the canvas changed."""
    from selenium.common.exceptions import ElementNotInteractableException

    from taghche_extractor.scraper import CaptureConfig, TaaghcheScraper

    class FakeButton:
        def click(self):
            raise ElementNotInteractableException(
                'Element <div id="___nextPageMobile"> could not be scrolled '
                'into view')

    class FakeDriver:
        current_url = 'https://taaghche.com/ebook/123'
        title = 'book — taaghche'

        def __init__(self):
            self.page = 0
            self.script_clicks = 0

        def find_element(self, by, value):
            if value == '#canvas0':
                return self
            return FakeButton()

        def find_elements(self, by, value):
            return []

        def execute_script(self, script, *args):
            if 'toDataURL' in script:
                return 'data:image/png;base64,AAAApage%dAAAA' % self.page
            if 'arguments[0].click();' in script:
                self.script_clicks += 1
                self.page += 1  # the scripted click advances the reader
            return None

    cfg = CaptureConfig(output_dir=tempfile.gettempdir(), window_width=800,
                        window_height=600, element_timeout=1.0)
    scraper = TaaghcheScraper(cfg)
    driver = FakeDriver()
    scraper._click_next(driver, 0, lambda: False)
    assert driver.script_clicks == 1, 'expected exactly one scripted click'
    print('ok  not-interactable arrow -> recovered via scripted click')


def test_click_next_reports_stuck_reader():
    """A click the site silently swallows (page never changes) must end in a
    clear 'never advanced' error instead of saving the wrong page."""
    from taghche_extractor.scraper import CaptureConfig, TaaghcheScraper

    class FakeButton:
        def click(self):
            pass  # native click "succeeds" but nothing happens

    class FakeDriver:
        current_url = 'https://taaghche.com/ebook/123'
        title = 'book — taaghche'

        def find_element(self, by, value):
            if value == '#canvas0':
                return self
            return FakeButton()

        def find_elements(self, by, value):
            return []

        def execute_script(self, script, *args):
            if 'toDataURL' in script:
                return 'data:image/png;base64,ALWAYS-SAME-IMAGE'
            return None

    cfg = CaptureConfig(output_dir=tempfile.gettempdir(), window_width=800,
                        window_height=600, element_timeout=0.3)
    scraper = TaaghcheScraper(cfg)
    try:
        scraper._click_next(FakeDriver(), 5, lambda: False)
    except RuntimeError as exc:
        assert 'never advanced' in str(exc), str(exc)
        print('ok  stuck reader ->', str(exc)[:80], '...')
    else:
        raise AssertionError('expected RuntimeError for a stuck reader')


def test_session_loss_detection():
    """Session deaths are recognised for the restart-and-resume recovery."""
    from selenium.common.exceptions import (
        InvalidSessionIdException,
        TimeoutException,
        WebDriverException,
    )

    from taghche_extractor.scraper import TaaghcheScraper

    assert TaaghcheScraper._is_session_loss(InvalidSessionIdException('x'))
    assert TaaghcheScraper._is_session_loss(
        WebDriverException('WebDriver session does not exist, or is not active'))
    assert TaaghcheScraper._is_session_loss(
        WebDriverException('session deleted because of crash'))
    assert not TaaghcheScraper._is_session_loss(WebDriverException('boom'))
    assert not TaaghcheScraper._is_session_loss(TimeoutException('t'))
    assert not TaaghcheScraper._is_session_loss(RuntimeError('x'))
    print('ok  session-loss detection')


if __name__ == '__main__':
    test_render_rgba()
    test_render_rgb_no_alpha()
    test_build_pdf()
    test_build_pdf_rejects_empty()
    test_timeout_error_is_informative()
    test_unusable_output_dir_reports_clearly()
    test_click_next_survives_not_interactable_arrow()
    test_click_next_reports_stuck_reader()
    test_session_loss_detection()
    print('\nAll smoke tests passed.')
