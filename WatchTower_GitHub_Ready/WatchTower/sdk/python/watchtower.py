"""Minimal dependency-light WatchTower client and FastAPI/ASGI middleware."""
from __future__ import annotations

import json
import os
import queue
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Callable


class WatchTowerClient:
    def __init__(self, endpoint: str, api_key: str | None = None, service: str = "my-service",
                 environment: str = "production", batch_size: int = 10, flush_interval: float = 2.0):
        self.endpoint = endpoint.rstrip("/") + "/api/v1/events/bulk"
        self.api_key = api_key or os.getenv("WATCHTOWER_API_KEY", "")
        self.service = service
        self.environment = environment
        self.batch_size = max(1, batch_size)
        self.flush_interval = max(0.2, flush_interval)
        self._queue: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=5000)
        self._closed = threading.Event()
        self._thread = threading.Thread(target=self._worker, name="watchtower-flusher", daemon=True)
        self._thread.start()

    def capture(self, level: str, message: str, **fields: Any) -> None:
        if self._closed.is_set():
            return
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(), "service": self.service,
            "environment": self.environment, "level": level.lower(), "message": message[:4000],
            "trace_id": fields.pop("trace_id", uuid.uuid4().hex[:16]), **fields,
        }
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            # Never block the application request path when telemetry is congested.
            pass

    def info(self, message: str, **fields: Any) -> None:
        self.capture("info", message, **fields)

    def warning(self, message: str, **fields: Any) -> None:
        self.capture("warning", message, **fields)

    def error(self, message: str, **fields: Any) -> None:
        self.capture("error", message, **fields)

    def _send(self, events: list[dict[str, Any]]) -> None:
        if not self.api_key or not events:
            return
        request = urllib.request.Request(
            self.endpoint, data=json.dumps(events, default=str).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-API-Key": self.api_key}, method="POST")
        try:
            urllib.request.urlopen(request, timeout=3).read()
        except Exception:
            # Telemetry failures are intentionally isolated from the application.
            return

    def _worker(self) -> None:
        batch: list[dict[str, Any]] = []
        last_flush = time.monotonic()

        def flush_batch() -> None:
            nonlocal last_flush
            if batch:
                self._send(batch)
                for _ in batch:
                    self._queue.task_done()
                batch.clear()
            last_flush = time.monotonic()

        while not self._closed.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                if batch and time.monotonic() - last_flush >= self.flush_interval:
                    flush_batch()
                continue

            if item is None:  # FIFO barrier: flush all events queued before this marker.
                flush_batch()
                self._queue.task_done()
                continue

            batch.append(item)
            due = time.monotonic() - last_flush >= self.flush_interval
            if len(batch) >= self.batch_size or due:
                flush_batch()

        flush_batch()

    def flush(self) -> None:
        """Wait until all events queued before this call have been sent or dropped."""
        if self._closed.is_set():
            return
        self._queue.put(None)
        self._queue.join()

    def close(self) -> None:
        if self._closed.is_set():
            return
        self.flush()
        self._closed.set()
        self._thread.join(timeout=5)


class WatchTowerMiddleware:
    """ASGI middleware that records HTTP status and latency without request bodies."""
    def __init__(self, app: Callable, client: WatchTowerClient, ignore_paths: tuple[str, ...] = ("/healthz",)):
        self.app = app
        self.client = client
        self.ignore_paths = ignore_paths

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if any(path.startswith(item) for item in self.ignore_paths):
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        status = 500
        async def wrapped_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
        try:
            await self.app(scope, receive, wrapped_send)
        except Exception as exc:
            self.client.error(f"Unhandled request exception: {type(exc).__name__}",
                              method=scope.get("method"), path=path, status_code=500,
                              duration_ms=round((time.perf_counter() - start) * 1000, 2))
            raise
        duration = round((time.perf_counter() - start) * 1000, 2)
        level = "error" if status >= 500 else ("warning" if status >= 400 else "info")
        self.client.capture(level, f"HTTP {scope.get('method')} {path}", method=scope.get("method"),
                            path=path, status_code=status, duration_ms=duration)
