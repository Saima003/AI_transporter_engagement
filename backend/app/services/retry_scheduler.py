import threading

from app.services.workflow_service import trigger_due_retry_calls


_stop_event = threading.Event()
_worker_thread = None


def _worker_loop():
    # Polling loop to pick due retry calls and place the next attempt.
    while not _stop_event.is_set():
        try:
            trigger_due_retry_calls(limit=25)
        except Exception as exc:
            print(f"Retry scheduler error: {exc}")

        _stop_event.wait(15)


def start_retry_scheduler():
    global _worker_thread
    if _worker_thread and _worker_thread.is_alive():
        return

    _stop_event.clear()
    _worker_thread = threading.Thread(
        target=_worker_loop,
        name="retry-scheduler",
        daemon=True,
    )
    _worker_thread.start()


def stop_retry_scheduler():
    global _worker_thread
    if not _worker_thread:
        return

    _stop_event.set()
    _worker_thread.join(timeout=2)
    _worker_thread = None
