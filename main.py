# -*- coding: utf-8 -*-
"""Entry point: logging, crash diagnostics, QApplication bootstrap.

Run from source with:  python main.py
Build with:            pyinstaller TaghcheExtractor.spec
"""

from __future__ import annotations

import faulthandler
import logging
import os
import sys
import traceback

_LOG_HANDLE = None  # kept open for the process lifetime (faulthandler needs it)


def _log_path() -> str:
    base = (os.path.dirname(sys.executable) if getattr(sys, 'frozen', False)
            else os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, 'taghche_debug.log')


def _unhandled_exception(exc_type, exc_value, exc_tb) -> None:
    logging.getLogger('taghche').error(
        'UNHANDLED EXCEPTION:\n%s', ''.join(traceback.format_exception(exc_type, exc_value, exc_tb)))


def setup_logging() -> None:
    logger = logging.getLogger('taghche')
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        '[%(asctime)s] %(levelname)s %(message)s', datefmt='%H:%M:%S')

    file_handler = logging.FileHandler(_log_path(), encoding='utf-8')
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

    from PyQt5.QtWidgets import QApplication

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
