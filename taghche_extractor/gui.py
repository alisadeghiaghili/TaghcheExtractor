# -*- coding: utf-8 -*-
"""PyQt5 front-end: Persian RTL settings form + background capture worker.

The GUI thread never touches Selenium. All capture work happens in a
``CaptureWorker`` QThread that reports progress/status through signals and
polls a cancel flag between pages.

User-facing copy is Persian; scraper status strings (English) are translated
here by :func:`_fa_status` so the engine module stays UI-language agnostic.
"""

from __future__ import annotations

import logging
import os
import re
import time

from PyQt5.QtCore import Qt, QSettings, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QFileDialog,
    QGroupBox,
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

# Latin -> Persian digits, for user-facing numbers.
_FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')


def _fa(value) -> str:
    """Render a number (or number-like value) with Persian digits."""
    return str(value).translate(_FA_DIGITS)


# Exact status strings emitted by the scraper, translated as-is.
_FA_STATUS_EXACT = {
    'Launching Firefox...': 'در حال راه‌اندازی فایرفاکس…',
    'Navigating to the site...': 'در حال ورود به سایت…',
    'No bundled geckodriver; Selenium Manager will locate one':
        'geckodriver همراه برنامه پیدا نشد؛ Selenium Manager تلاش می‌کند خودش پیدایش کند',
    'No Firefox found locally; letting geckodriver try its default search...':
        'فایرفاکس روی این رایانه پیدا نشد؛ جست‌وجوی پیش‌فرض به geckodriver سپرده می‌شود…',
    'Capture cancelled.': 'دریافت متوقف شد.',
}

# Parameterised status patterns: (regex, Persian template with {0} = group 1).
_FA_STATUS_PATTERNS = (
    (re.compile(r'Total pages: (\d+)'), 'تعداد کل صفحات: {0}'),
    (re.compile(r'Page (\d+): already captured, resuming'),
     'صفحهٔ {0}: قبلاً دریافت شده — ادامه از اینجا'),
    (re.compile(r'Using geckodriver: (.+)'), 'در حال استفاده از geckodriver: {0}'),
    (re.compile(r'Using portable Firefox: (.+)'), 'در حال استفاده از فایرفاکس همراه برنامه: {0}'),
    (re.compile(r'Using system Firefox: (.+)'), 'در حال استفاده از فایرفاکس سیستم: {0}'),
)


def _fa_status(message: str) -> str:
    """Translate a scraper status line to Persian; unknown lines pass through."""
    if message in _FA_STATUS_EXACT:
        return _FA_STATUS_EXACT[message]
    for pattern, template in _FA_STATUS_PATTERNS:
        match = pattern.fullmatch(message)
        if match:
            return template.format(_fa(match.group(1)))
    return message


def _fa_eta(seconds: int) -> str:
    """Human 'remaining time' phrase in Persian."""
    if seconds < 60:
        return f'{_fa(seconds)} ثانیه'
    minutes, rest = divmod(seconds, 60)
    return f'{_fa(minutes)} دقیقه و {_fa(rest)} ثانیه'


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
    """Single-window app: output folder, capture/cancel, advanced settings."""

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
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle('استخراج‌کنندهٔ طاقچه (TaghcheExtractor)')

        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(12)

        # Header.
        title = QLabel('استخراج‌کنندهٔ طاقچه')
        title.setStyleSheet('font-size: 15pt; font-weight: bold;')
        root.addWidget(title)
        subtitle = QLabel(
            'صفحات کتاب را از طاقچه دریافت می‌کند و در پایان یک فایل PDF می‌سازد.')
        subtitle.setStyleSheet('color: #555555;')
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        # Output folder group.
        output_group = QGroupBox('محل ذخیرهٔ فایل‌ها')
        output_layout = QVBoxLayout(output_group)
        output_layout.setSpacing(8)
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel('پوشهٔ خروجی:'))
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setMinimumWidth(240)
        self.output_dir_edit.setPlaceholderText(r'مثال: D:\Taghche\book')
        self.output_dir_edit.setToolTip(
            'پوشه‌ای که صفحه‌های دریافت‌شده و فایل PDF نهایی (result.pdf) '
            'در آن ذخیره می‌شوند.')
        output_row.addWidget(self.output_dir_edit, 1)
        browse_button = QPushButton('انتخاب…')
        browse_button.setToolTip('انتخاب پوشه‌ای که فایل‌ها در آن ذخیره شوند')
        browse_button.clicked.connect(self._choose_output_dir)
        output_row.addWidget(browse_button)
        output_layout.addLayout(output_row)
        resume_hint = QLabel(
            'اگر دریافت قبلی نیمه‌کاره مانده باشد، نگران نباشید: با زدن دوبارهٔ '
            '«شروع دریافت» از همان‌جایی که متوقف شده ادامه پیدا می‌کند.')
        resume_hint.setStyleSheet('color: #555555; font-size: 8.5pt;')
        resume_hint.setWordWrap(True)
        output_layout.addWidget(resume_hint)
        root.addWidget(output_group)

        # Action row.
        actions_row = QHBoxLayout()
        self.capture_button = QPushButton('▶  شروع دریافت')
        self.capture_button.setObjectName('captureButton')
        self.capture_button.setMinimumHeight(36)
        self.capture_button.setDefault(True)
        self.capture_button.setToolTip(
            'دریافت صفحات و ساخت PDF را آغاز می‌کند. '
            'هنگام اجرا می‌توانید «لغو» را بزنید.')
        self.capture_button.setStyleSheet("""
            QPushButton#captureButton {
                background-color: #1565c0; color: white; border: none;
                border-radius: 4px; padding: 6px 24px; font-weight: bold;
            }
            QPushButton#captureButton:hover { background-color: #1976d2; }
            QPushButton#captureButton:pressed { background-color: #0d47a1; }
            QPushButton#captureButton:disabled {
                background-color: #eceff1; color: #90a4ae;
            }
        """)
        self.capture_button.clicked.connect(self._start_capture)
        actions_row.addWidget(self.capture_button)
        self.cancel_button = QPushButton('لغو')
        self.cancel_button.setMinimumHeight(36)
        self.cancel_button.setEnabled(False)
        self.cancel_button.setToolTip('دریافت در جریان را متوقف می‌کند')
        self.cancel_button.clicked.connect(self._cancel_capture)
        actions_row.addWidget(self.cancel_button)
        actions_row.addStretch(1)
        root.addLayout(actions_row)

        # Progress.
        self.progress_label = QLabel('')
        self.progress_label.setWordWrap(True)
        root.addWidget(self.progress_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setAlignment(Qt.AlignCenter)
        self.progress_bar.setTextVisible(True)
        root.addWidget(self.progress_bar)

        # Advanced settings (collapsed by default).
        self.advanced_group = QGroupBox('تنظیمات پیشرفته — حاشیه‌ها و اندازهٔ پنجره')
        self.advanced_group.setCheckable(True)
        self.advanced_group.setChecked(False)
        self.advanced_group.setToolTip(
            'مقادیر پیش‌فرض برای تقریباً همهٔ کتاب‌ها مناسب هستند؛ '
            'فقط در صورت نیاز اینجا را تغییر دهید.')
        advanced_layout = QVBoxLayout(self.advanced_group)
        advanced_layout.setSpacing(8)

        margins_row = QHBoxLayout()
        margins_label = QLabel('حاشیهٔ اضافی:')
        margins_label.setToolTip(
            'حاشیهٔ سفیدی که به اطراف هر صفحه اضافه می‌شود. '
            'اگر متن کتاب به لبه‌های صفحه می‌چسبد، مقدار آن را زیاد کنید.')
        margins_row.addWidget(margins_label)
        self.margin_spins: dict[str, QSpinBox] = {}
        side_labels = {'Left': 'چپ', 'Top': 'بالا', 'Right': 'راست', 'Bottom': 'پایین'}
        for side, label in side_labels.items():
            margins_row.addWidget(QLabel(f'{label}:'))
            spin = QSpinBox()
            spin.setRange(0, 100)
            spin.setValue(10)
            spin.setToolTip('حاشیهٔ سفید (پدینگ) این ضلع از صفحه، بر حسب پیکسل')
            self.margin_spins[side.lower()] = spin
            margins_row.addWidget(spin)
        margins_row.addStretch(1)
        advanced_layout.addLayout(margins_row)

        size_row = QHBoxLayout()
        size_label = QLabel('اندازهٔ پنجرهٔ مرورگر:')
        size_label.setToolTip(
            'پهنای و بلندی پنجره‌ای که فایرفاکس برای دریافت صفحات باز می‌کند. '
            'مقادیر پیش‌فرض (۷۶۲ در ۱۲۱۹ پیکسل) برای تقریباً همهٔ کتاب‌ها مناسب‌اند.')
        size_row.addWidget(size_label)
        size_row.addWidget(QLabel('پهنا:'))
        self.width_spinbox = QSpinBox()
        self.width_spinbox.setRange(0, 4000)
        self.width_spinbox.setValue(762)
        self.width_spinbox.setToolTip('پهنا بر حسب پیکسل')
        size_row.addWidget(self.width_spinbox)
        size_row.addWidget(QLabel('بلندی:'))
        self.height_spinbox = QSpinBox()
        self.height_spinbox.setRange(0, 4000)
        self.height_spinbox.setValue(1219)
        self.height_spinbox.setToolTip('بلندی بر حسب پیکسل')
        size_row.addWidget(self.height_spinbox)
        size_row.addStretch(1)
        advanced_layout.addLayout(size_row)

        root.addWidget(self.advanced_group)
        root.addStretch(1)

        # Status bar: where the debug log lives.
        self.statusBar().showMessage(f'فایل گزارش: {debug_log_path()}')

        self.resize(640, 380)
        self.setMinimumWidth(560)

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
            self, 'انتخاب پوشهٔ خروجی', self.output_dir_edit.text())
        if directory:
            self.output_dir_edit.setText(directory)

    def _start_capture(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return  # defensive; the button is disabled while running anyway

        output_dir = self.output_dir_edit.text().strip()
        if not output_dir:
            QMessageBox.warning(
                self, 'پوشهٔ خروجی خالی است',
                'لطفاً ابتدا پوشه‌ای را که فایل‌ها در آن ذخیره شوند انتخاب کنید.')
            self.output_dir_edit.setFocus()
            return

        if self.width_spinbox.value() == 0 or self.height_spinbox.value() == 0:
            QMessageBox.warning(
                self, 'اندازهٔ نامعتبر',
                'پهنا و بلندی پنجرهٔ مرورگر باید بزرگ‌تر از صفر باشند '
                '(در «تنظیمات پیشرفته» قابل تغییرند).')
            return

        if not os.path.isdir(output_dir):
            answer = QMessageBox.question(
                self, 'پوشهٔ خروجی وجود ندارد',
                f'پوشهٔ «{output_dir}» روی این رایانه وجود ندارد.\n'
                'ایجاد شود؟',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            try:
                os.makedirs(output_dir, exist_ok=True)
            except OSError as exc:
                QMessageBox.critical(
                    self, 'ساخت پوشه ممکن نشد',
                    f'ساخت پوشهٔ «{output_dir}» ممکن نشد:\n{exc}\n\n'
                    'لطفاً پوشهٔ دیگری انتخاب کنید.')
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
        self.progress_label.setText('در حال شروع…')
        self._set_running(True)

        self.worker = CaptureWorker(config, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.status.connect(
            lambda message: self.progress_label.setText(_fa_status(message)))
        self.worker.succeeded.connect(self._on_succeeded)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _cancel_capture(self) -> None:
        if self.worker is not None:
            LOG.info('cancel requested by user')
            self.worker.request_cancel()
            self.cancel_button.setEnabled(False)
            self.progress_label.setText('در حال لغو…')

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
            eta = _fa_eta(seconds_left)
        else:
            eta = 'در حال محاسبه…'
        self.progress_label.setText(
            f'صفحهٔ {_fa(page + 1)} از {_fa(total_pages + 1)} '
            f'— زمان باقی‌ماندهٔ تقریبی: {eta}')

    def _on_succeeded(self, summary: dict) -> None:
        self._set_running(False)
        LOG.info('capture completed: %s', summary)
        self.progress_bar.setValue(100)
        captured = _fa(summary['captured'])
        resumed = _fa(summary['resumed'])
        elapsed = _fa(int(summary['elapsed_seconds']))
        self.progress_label.setText(
            f'تمام شد: {captured} صفحه دریافت، {resumed} صفحه از اجرای قبلی، '
            f'در {elapsed} ثانیه')
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle('دریافت تمام شد')
        box.setText(
            f'فایل PDF ساخته شد:\n{summary["pdf_path"]}\n\n'
            f'صفحات دریافت‌شده: {captured} '
            f'(از اجرای قبلی: {resumed})\n'
            f'زمان کل: {elapsed} ثانیه')
        open_button = box.addButton('باز کردن پوشهٔ خروجی', QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec_()
        if box.clickedButton() is open_button:
            self._open_path(os.path.dirname(summary['pdf_path']))

    def _on_failed(self, message: str) -> None:
        self._set_running(False)
        self.progress_label.setText('دریافت با خطا متوقف شد')
        log_path = debug_log_path()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle('دریافت با خطا متوقف شد')
        box.setText(
            f'{message}\n\n'
            'جزئیات کامل (همراه traceback) در فایل گزارش ثبت شده است:\n'
            f'{log_path}')
        open_button = box.addButton('باز کردن فایل گزارش', QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec_()
        if box.clickedButton() is open_button:
            self._open_path(log_path)

    @staticmethod
    def _open_path(path: str) -> None:
        """Open a folder or file with the system default handler."""
        try:
            os.startfile(path)  # Windows-only tool
        except OSError as exc:
            QMessageBox.warning(
                None, 'باز کردن ممکن نشد',
                f'نتوانست «{path}» را باز کند:\n{exc}')

    # -- shutdown ---------------------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self.worker is not None and self.worker.isRunning():
            answer = QMessageBox.question(
                self, 'خروج از برنامه',
                'دریافت در حال اجراست.\nلغو شود و برنامه بسته شود؟',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.request_cancel()
            if not self.worker.wait(10_000):
                # Last resort: the QThread will be cleaned up with the process.
                self.worker.quit()
        event.accept()