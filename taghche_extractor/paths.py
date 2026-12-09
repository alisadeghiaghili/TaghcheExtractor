# -*- coding: utf-8 -*-
"""Filesystem locations shared by the entry point and the GUI."""

import os
import sys


def debug_log_path() -> str:
    """Path of taghche_debug.log: next to the executable when frozen,
    otherwise the project root."""
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, 'taghche_debug.log')
