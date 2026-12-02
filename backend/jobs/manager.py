"""Asynchronous background job manager using configurable ThreadPoolExecutor, progress callbacks, cancellation, and caching."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from backend.projects.database import ProjectRepository, new_id

logger = logging.getLogger("oncolab.jobs")


class JobCancelledError(RuntimeError):
    """Raised cooperatively when a running job receives a cancellation signal."""


class JobContext:
    """Passed to background tasks to report progress and check for cooperative cancellation."""

    def __init__(self, job_id: str, manager: JobManager, cancel_event: threading.Event) -> None:
        self.job_id = job_id
        self._manager = manager
        self._cancel_event = cancel_event

    def check_cancelled(self) -> None:
        if self._cancel_event.is_set():
            raise JobCancelledError("Analysis cancelled by user.")

    def update(self, progress: float, stage: str) -> None:
        self.check_cancelled()
        self._manager._update_progress(self.job_id, max(0.0, min(100.0, float(progress))), stage)


class JobManager:
    """Manages non-blocking background computational jobs with result caching."""

    def __init__(self, repo: ProjectRepository, max_workers: int = 4) -> None:
        self._repo = repo
        self._max_workers = max(1, int(max_workers))
        self._executor = ThreadPoolExecutor(max_workers=self._max_workers, thread_name_prefix="oncolab-worker")
        self._lock = threading.RLock()
        self._cancel_events: dict[str, threading.Event] = {}
        self._futures: dict[str, Future[Any]] = {}
        self._cache: dict[str, dict[str, Any]] = {}

    @property
    def max_workers(self) -> int:
        return self._max_workers

    def reconfigure_workers(self, max_workers: int) -> None:
        new_count = max(1, min(32, int(max_workers)))
        if new_count == self._max_workers:
            return
        with self._lock:
            old = self._executor
            self._max_workers = new_count
            self._executor = ThreadPoolExecutor(max_workers=new_count, thread_name_prefix="oncolab-worker")
            old.shutdown(wait=False)

    def make_cache_key(self, namespace: str, payload: dict[str, Any]) -> str:
        encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        return f"{namespace}:{hashlib.sha256(encoded).hexdigest()}"

    def get_cached(self, cache_key: str) -> dict[str, Any] | None:
        with self._lock:
            return self._cache.get(cache_key)

    def set_cached(self, cache_key: str, value: dict[str, Any]) -> None:
        with self._lock:
            if len(self._cache) >= 64:
                self._cache.pop(next(iter(self._cache)))
            self._cache[cache_key] = value

    def _update_progress(self, job_id: str, progress: float, stage: str) -> None:
        existing = self._repo.get_job(job_id)
        if not existing:
            return
        self._repo.upsert_job(
            job_id=job_id,
            job_type=existing["job_type"],
            status="running",
            progress=progress,
            stage=stage,
        )

    def submit(
        self,
        job_type: str,
        payload: dict[str, Any],
        fn: Callable[[JobContext], dict[str, Any]],
        *,
        cache_key: str | None = None,
    ) -> dict[str, Any]:
        job_id = new_id("job")
        if cache_key:
            cached = self.get_cached(cache_key)
            if cached is not None:
                return self._repo.upsert_job(
                    job_id=job_id,
                    job_type=job_type,
                    status="completed",
                    progress=100.0,
                    stage="Served from verified local cache",
                    payload=payload,
                    result=cached,
                )

        cancel_event = threading.Event()
        record = self._repo.upsert_job(
            job_id=job_id,
            job_type=job_type,
            status="queued",
            progress=0.0,
            stage="Queued for local worker",
            payload=payload,
        )

        def _runner() -> None:
            ctx = JobContext(job_id, self, cancel_event)
            try:
                ctx.update(5.0, "Initializing analysis")
                result = fn(ctx)
                if cache_key:
                    self.set_cached(cache_key, result)
                self._repo.upsert_job(
                    job_id=job_id,
                    job_type=job_type,
                    status="completed",
                    progress=100.0,
                    stage="Completed",
                    result=result,
                )
            except JobCancelledError as exc:
                self._repo.upsert_job(
                    job_id=job_id,
                    job_type=job_type,
                    status="cancelled",
                    progress=0.0,
                    stage="Cancelled",
                    error=str(exc),
                )
            except Exception as exc:
                logger.exception("Background job %s failed", job_id)
                self._repo.upsert_job(
                    job_id=job_id,
                    job_type=job_type,
                    status="failed",
                    progress=0.0,
                    stage="Failed",
                    error=str(exc),
                )
            finally:
                with self._lock:
                    self._cancel_events.pop(job_id, None)
                    self._futures.pop(job_id, None)

        with self._lock:
            self._cancel_events[job_id] = cancel_event
            self._futures[job_id] = self._executor.submit(_runner)
        return record

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev is not None:
                ev.set()
            fut = self._futures.get(job_id)
            if fut is not None:
                fut.cancel()
        existing = self._repo.get_job(job_id)
        if existing and existing["status"] in {"queued", "running"}:
            return self._repo.upsert_job(
                job_id=job_id,
                job_type=existing["job_type"],
                status="cancelled",
                progress=existing["progress"],
                stage="Cancellation requested by user",
                error="Cancelled by user",
            )
        return existing

    def shutdown(self) -> None:
        with self._lock:
            for ev in self._cancel_events.values():
                ev.set()
            self._executor.shutdown(wait=False)
