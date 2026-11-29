"""Background thread that keeps processing due payments while the API is running."""
import logging
import threading

from app.services import payment_service

logger = logging.getLogger("synclocker.worker")
_stop = threading.Event()
_thread: threading.Thread | None = None


def _loop() -> None:
    while not _stop.is_set():
        try:
            did_work = payment_service.process_next_due()
        except Exception:  # one bad payment must not kill the worker
            logger.exception("worker step failed")
            did_work = False
        if not did_work:
            _stop.wait(1.0)  # nothing due: sleep one second (wakes early on shutdown)


def start() -> None:
    global _thread
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="payment-worker", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=5)
