"""Deliver alerts in the background without blocking request handling."""

import json
from queue import Full, Queue
from threading import Event, Lock, Thread
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a 3xx becomes an HTTPError: counted as failed, never followed


_OPENER = build_opener(_NoRedirect)


class WebhookSink:
    def __init__(self, url, *, max_queue=1000, timeout=3.0, post=None):
        if urlsplit(url).scheme not in {"http", "https"}:
            raise ValueError("webhook URL must use HTTP or HTTPS")
        if max_queue <= 0:
            raise ValueError("max_queue must be positive")
        self.sent = 0
        self.failed = 0
        self.dropped = 0
        self._url = url
        self._timeout = timeout
        self._post = self._post_json if post is None else post
        self._queue: Queue[dict | None] = Queue(maxsize=max_queue)
        self._lock = Lock()
        self._closed = False
        self._stop = Event()
        self._worker = Thread(target=self._run, daemon=True)
        self._worker.start()

    def send(self, event) -> bool:
        """Queue an alert without waiting for capacity or delivery."""
        with self._lock:
            if not self._closed:
                try:
                    self._queue.put_nowait({"schema": "mirage.alert.v1", "event": event})
                except Full:
                    pass
                else:
                    return True
            self.dropped += 1
            return False

    def close(self, timeout=5.0) -> None:
        """Drain for up to timeout seconds. An in-flight post may finish later."""
        with self._lock:
            if not self._closed:
                self._closed = True
                try:
                    self._queue.put_nowait(None)
                except Full:
                    # With a full queue the worker will wake up and drain it.
                    pass
        self._worker.join(timeout=timeout)
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                if self._closed and self._queue.empty():
                    return
            payload = self._queue.get()
            if payload is None or self._stop.is_set():
                return
            try:
                self._post(self._url, payload)
            except Exception:
                self.failed += 1
            else:
                self.sent += 1

    def _post_json(self, url, payload) -> None:
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _OPENER.open(request, timeout=self._timeout):
            pass
