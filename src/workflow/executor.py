"""
Süreç içi sınırlı iş yürütücüsü (BE-02).

Aynı anda en fazla MAX_CONCURRENT_JOBS iş çalışır; fazlası bellekte sırayla bekler.
Kuyruktaki işler async_jobs tablosunda current_stage='queued' olarak görünür.

İşçiler daemon thread'dir: sunucu kapanırken uzun işler kapanışı bekletmez;
yarım kalan veya kuyrukta bekleyen işler sonraki başlatmada
`mark_interrupted_jobs` ile 'interrupted' yapılır.

Sınır süreç başınadır: birden fazla uvicorn işçisi ayrı ayrı sınır uygular.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from typing import Callable

logger = logging.getLogger(__name__)

DEFAULT_MAX_CONCURRENT_JOBS = 2


def max_concurrent_jobs() -> int:
    """MAX_CONCURRENT_JOBS ortam değişkeni (geçersizse varsayılan, en az 1)."""
    try:
        return max(1, int(os.getenv("MAX_CONCURRENT_JOBS", str(DEFAULT_MAX_CONCURRENT_JOBS))))
    except ValueError:
        return DEFAULT_MAX_CONCURRENT_JOBS


class BoundedJobExecutor:
    """FIFO kuyruklu, eşzamanlılığı sınırlı yürütücü."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._queue: deque[tuple[Callable, tuple]] = deque()
        self._active = 0

    def submit(self, fn: Callable, *args) -> None:
        """İşi kuyruğa ekler ve hemen döner."""
        with self._cond:
            self._queue.append((fn, args))
            if self._active < max_concurrent_jobs():
                self._active += 1
                threading.Thread(target=self._work, name="workflow-job", daemon=True).start()

    def _work(self) -> None:
        while True:
            with self._cond:
                if not self._queue:
                    self._active -= 1
                    self._cond.notify_all()
                    return
                fn, args = self._queue.popleft()
            try:
                fn(*args)
            except Exception:
                logger.exception("Arka plan işi beklenmeyen hatayla sonlandı.")

    def wait_idle(self, timeout: float) -> bool:
        """Tüm işler bitene kadar bekler; süre dolarsa False döner."""
        deadline = time.monotonic() + timeout
        with self._cond:
            while self._active or self._queue:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)
            return True


job_executor = BoundedJobExecutor()
