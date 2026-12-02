"""Run one bounded serial read while the Qt event loop continues painting."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout

from app.i18n import pick


def run_reader(parent, transport, operation, timeout=75):
    if getattr(parent, "_reader_busy", False):
        raise OSError(pick("فيه فحص شغّال بالفعل.", "A scan is already running."))
    parent._reader_busy = True
    cancel = Event()
    deadline = monotonic() + timeout
    def checkpoint():
        if cancel.is_set() or monotonic() >= deadline:
            raise InterruptedError(pick("اتلغى الفحص أو انتهت مهلته.", "Scan cancelled or timed out."))

    class Progress(QDialog):
        def reject(self):
            cancel.set()
            stop.setEnabled(False)

    dialog = Progress(parent)
    dialog.setWindowTitle(pick("قراءة من السيارة", "Reading vehicle"))
    layout = QVBoxLayout(dialog)
    status = QLabel(pick("انتظار رد الوصلة…", "Waiting for the adapter…"))
    layout.addWidget(status)
    bar = QProgressBar()
    bar.setRange(0, 0)
    layout.addWidget(bar)
    stop = QPushButton(pick("إلغاء", "Cancel"))
    stop.clicked.connect(dialog.reject)
    layout.addWidget(stop)
    timer = QTimer(dialog)
    transport.checkpoint = checkpoint
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(operation)
            def poll():
                if future.done():
                    dialog.accept()
                    return
                completed, total, unit = getattr(transport, "scan_progress", (0, 0, ""))
                if total:
                    bar.setRange(0, total)
                    bar.setValue(completed)
                    status.setText(pick("فحص الوحدة ", "Checking module ") + unit)
            timer.timeout.connect(poll)
            timer.start(50)
            dialog.exec()
            if not future.done():
                cancel.set()
            result = future.result()
            checkpoint()
            return result
    finally:
        timer.stop()
        dialog.deleteLater()
        parent._reader_busy = False
