# -*- coding: utf-8 -*-
"""Entry point: logging, crash diagnostics, QApplication bootstrap.

Run from source with:  python main.py
Build with:            pyinstaller TaghcheExtractor.spec
"""

from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import sys
import traceback

from taghche_extractor.paths import debug_log_path as _log_path

_LOG_HANDLE = None  # kept open for the process lifetime (faulthandler needs it)
_SINGLE_INSTANCE_LOCK = None  # kept alive so the mutex outlives this process


def _unhandled_exception(exc_type, exc_value, exc_tb) -> None:
    logging.getLogger('taghche').error(
        'UNHANDLED EXCEPTION:\n%s', ''.join(traceback.format_exception(exc_type, exc_value, exc_tb)))


def _acquire_single_instance_lock():
    """Make sure only one copy of the app runs at a time.

    Two instances fighting over the same output folder and the same Firefox
    installation kill each other's WebDriver sessions (observed in the wild
    as ``InvalidSessionIdException``). Returns the mutex handle for the first
    instance, ``None`` when another instance already holds it. On non-Windows
    platforms the check is skipped (returns a truthy sentinel).
    """
    global _SINGLE_INSTANCE_LOCK
    if sys.platform != 'win32':
        return True  # sentinel: allowed to start
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    handle = kernel32.CreateMutexW(None, False, 'TaghcheExtractor_SingleInstance')
    if not handle:
        return True  # could not check; allow the start rather than block it
    ERROR_ALREADY_EXISTS = 183
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None
    _SINGLE_INSTANCE_LOCK = handle
    return handle


def setup_logging() -> None:
    logger = logging.getLogger('taghche')
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        '[%(asctime)s] %(levelname)s %(message)s', datefmt='%H:%M:%S')

    # Rotating so long runs and repeated crashes cannot fill the disk.
    file_handler = logging.handlers.RotatingFileHandler(
        _log_path(), maxBytes=1_000_000, backupCount=3, encoding='utf-8')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if not getattr(sys, 'frozen', False):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)


if __name__ == '__main__':
    setup_logging()

    # Record hard crashes (segfaults etc.) in the log file too.
    _LOG_HANDLE = open(_log_path(), 'a', encoding='utf-8')
    faulthandler.enable(_LOG_HANDLE)
    sys.excepthook = _unhandled_exception

    from taghche_extractor import __version__
    from taghche_extractor.gui import MainWindow

    logging.getLogger('taghche').info(
        'starting TaghcheExtractor %s (frozen=%s; python=%s)',
        __version__, getattr(sys, 'frozen', False), sys.version.split()[0])

    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QFont
    from PyQt5.QtWidgets import QApplication, QMessageBox

    app = QApplication(sys.argv)

    if _acquire_single_instance_lock() is None:
        logging.getLogger('taghche').warning(
            'second instance blocked by the single-instance guard')
        QMessageBox.warning(
            None, 'TaghcheExtractor',
            'TaghcheExtractor هم‌اکنون در حال اجراست.\n'
            'اجرای هم‌زمان چند نسخه باعث تداخل مرورگر و پوشهٔ خروجی می‌شود؛ '
            'لطفاً از همان نسخهٔ باز استفاده کنید.')
        sys.exit(1)

    # Persian UI: right-to-left layout with a font that renders Persian well.
    app.setLayoutDirection(Qt.RightToLeft)
    app.setFont(QFont('Tahoma', 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
