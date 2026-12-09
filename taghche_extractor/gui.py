# -*- coding: utf-8 -*-
"""PyQt5 front-end: settings form + background capture worker.

The GUI thread never touches Selenium. All capture work happens in a
``CaptureWorker`` QThread that reports progress/status through signals and
polls a cancel flag between pages.
"""

from __future__ import annotations

import logging
import time

from PyQt5.QtCore import Qt, QSettings, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .paths import debug_log_path
from .scraper import CaptureCancelled, CaptureConfig, Margins, TaaghcheScraper

LOG = logging.getLogger('taghche')

# How many recent page timings are averaged for the ETA.
_ETA_WINDOW = 10


class CaptureWorker(QThread):
    """Runs TaaghcheScraper off the GUI thread."""

    progress = pyqtSignal(int, int)   # (page, total_pages)
    status = pyqtSignal(str)          # human-readable status line
    succeeded = pyqtSignal(dict)      # RunSummary.as_dict()
    failed = pyqtSignal(str)          # error message

    def __init__(self, config: CaptureConfig, parent=None):
        super().__init__(parent)
        self._config = config
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def run(self) -> None:  # noqa: D102 - QThread entry point
        scraper = TaaghcheScraper(self._config)
        try:
            summary = scraper.run(
                on_progress=lambda page, total: self.progress.emit(page, total),
                on_status=self.status.emit,
                is_cancelled=lambda: self._cancel_requested,
            )
            self.succeeded.emit(summary.as_dict())
        except CaptureCancelled:
            LOG.info('capture cancelled by user')
            self.status.emit('Capture cancelled.')
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            LOG.exception('capture failed')
            self.failed.emit(f'{type(exc).__name__}: {exc}')


class MainWindow(QMainWindow):
    """Single-window app: margins, output folder, size, capture/cancel."""

    _ORG = 'Taghche'
    _APP = 'TaghcheExtractor'

    def __init__(self):
        super().__init__()
        self.worker: CaptureWorker | None = None
        self._page_times: list[float] = []
        self._build_ui()
        self._load_settings()

    # -- UI -----------------------------------------------------------------

    def _build_ui(self) -> None:
        self.setWindowTitle('TaghcheExtractor')

        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # Margins row.
        margins_row = QHBoxLayout()
        margins_row.addWidget(QLabel('Additional margins:'))
        self.margin_spins: dict[str, QSpinBox] = {}
        for side in ('Left', 'Top', 'Right', 'Bottom'):
            margins_row.addWidget(QLabel(f'{side}:'))
            spin = QSpinBox()
            spin.setRange(0, 100)
            spin.setValue(10)
            self.margin_spins[side.lower()] = spin
            margins_row.addWidget(spin)
        root.addLayout(margins_row)

        # Output folder row.
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel('Output folder:'))
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setMinimumWidth(220)
        output_row.addWidget(self.output_dir_edit)
        browse_button = QPushButton('Browse...')
        browse_button.clicked.connect(self._choose_output_dir)
        output_row.addWidget(browse_button)
        root.addLayout(output_row)

        # Window size row.
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel('Height:'))
        self.height_spinbox = QSpinBox()
        self.height_spinbox.setRange(0, 4000)
        self.height_spinbox.setValue(1219)
        size_row.addWidget(self.height_spinbox)
        size_row.addWidget(QLabel('Width:'))
        self.width_spinbox = QSpinBox()
        self.width_spinbox.setRange(0, 4000)
        self.width_spinbox.setValue(762)
        size_row.addWidget(self.width_spinbox)
        size_row.addStretch(1)
        root.addLayout(size_row)

        # Action row.
        actions_row = QHBoxLayout()
        self.capture_button = QPushButton('Capture')
        self.capture_button.clicked.connect(self._start_capture)
        actions_row.addWidget(self.capture_button)
        self.cancel_button = QPushButton('Cancel')
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel_capture)
        actions_row.addWidget(self.cancel_button)
        actions_row.addStretch(1)
        root.addLayout(actions_row)

        # Progress.
        self.progress_label = QLabel('')
        root.addWidget(self.progress_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setAlignment(Qt.AlignCenter)
        root.addWidget(self.progress_bar)

        self.resize(760, 200)

    # -- settings persistence -----------------------------------------------

    def _load_settings(self) -> None:
        settings = QSettings(self._ORG, self._APP)
        self.output_dir_edit.setText(
            settings.value('output_dir', r'D:\Taghche\book'))
        self.height_spinbox.setValue(
            int(settings.value('height', self.height_spinbox.value())))
        self.width_spinbox.setValue(
            int(settings.value('width', self.width_spinbox.value())))
        for side, spin in self.margin_spins.items():
            spin.setValue(int(settings.value(f'margin_{side}', spin.value())))

    def _save_settings(self) -> None:
        settings = QSettings(self._ORG, self._APP)
        settings.setValue('output_dir', self.output_dir_edit.text())
        settings.setValue('height', self.height_spinbox.value())
        settings.setValue('width', self.width_spinbox.value())
        for side, spin in self.margin_spins.items():
            settings.setValue(f'margin_{side}', spin.value())

    # -- actions --------------------------------------------------------------

    def _choose_output_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, 'Choose output folder', self.output_dir_edit.text())
        if directory:
            self.output_dir_edit.setText(directory)

    def _start_capture(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return  # defensive; the button is disabled while running anyway

        output_dir = self.output_dir_edit.text().strip()
        if not output_dir:
            QMessageBox.warning(self, 'TaghcheExtractor', 'Please choose an output folder.')
            return

        margins = Margins(**{side: spin.value() for side, spin in self.margin_spins.items()})
        config = CaptureConfig(
            output_dir=output_dir,
            window_width=self.width_spinbox.value(),
            window_height=self.height_spinbox.value(),
            additional_margins=margins,
        )
        self._save_settings()
        LOG.info('capture requested: output_dir=%s size=%dx%d additional_margins=%s',
                 output_dir, config.window_width, config.window_height, margins)

        self._page_times.clear()
        self.progress_bar.setValue(0)
        self.progress_label.setText('Starting...')
        self._set_running(True)

        self.worker = CaptureWorker(config, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.status.connect(self.progress_label.setText)
        self.worker.succeeded.connect(self._on_succeeded)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _cancel_capture(self) -> None:
        if self.worker is not None:
            LOG.info('cancel requested by user')
            self.worker.request_cancel()
            self.cancel_button.setEnabled(False)
            self.progress_label.setText('Cancelling...')

    def _set_running(self, running: bool) -> None:
        self.capture_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        self.output_dir_edit.setReadOnly(running)
        for spin in list(self.margin_spins.values()) + [
                self.height_spinbox, self.width_spinbox]:
            spin.setReadOnly(running)

    # -- worker callbacks (always on the GUI thread) --------------------------

    def _on_progress(self, page: int, total_pages: int) -> None:
        self.progress_bar.setValue(int((page + 1) / (total_pages + 1) * 100))
        self._page_times.append(time.monotonic())
        if len(self._page_times) > _ETA_WINDOW:
            self._page_times.pop(0)

        if len(self._page_times) >= 2:
            intervals = [
                b - a for a, b in zip(self._page_times, self._page_times[1:])
            ]
            avg = sum(intervals) / len(intervals)
            remaining = total_pages - page
            seconds_left = int(avg * remaining)
            eta = f'{seconds_left // 60} min {seconds_left % 60} sec'
        else:
            eta = 'calculating...'
        self.progress_label.setText(f'Page {page + 1} of {total_pages + 1} — ETA: {eta}')

    def _on_succeeded(self, summary: dict) -> None:
        self._set_running(False)
        LOG.info('capture completed: %s', summary)
        self.progress_bar.setValue(100)
        self.progress_label.setText(
            f'Done: {summary["captured"]} captured, {summary["resumed"]} resumed '
            f'in {summary["elapsed_seconds"]:.0f}s')
        QMessageBox.information(
            self, 'TaghcheExtractor',
            f'Finished.\n\nPDF: {summary["pdf_path"]}\n'
            f'Pages captured: {summary["captured"]} '
            f'(resumed: {summary["resumed"]})\n'
            f'Elapsed: {summary["elapsed_seconds"]:.0f} seconds')

    def _on_failed(self, message: str) -> None:
        self._set_running(False)
        self.progress_label.setText('Error')
        QMessageBox.critical(
            self, 'Capture failed',
            f'{message}\n\nFull details (with the complete traceback) in:\n'
            f'{debug_log_path()}')

    # -- shutdown ---------------------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self.worker is not None and self.worker.isRunning():
            self.worker.request_cancel()
            if not self.worker.wait(10_000):
                # Last resort: the QThread will be cleaned up with the process.
                self.worker.quit()
        event.accept()
