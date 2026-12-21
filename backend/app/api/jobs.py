"""Yerel hesaplama işlerinin kuyruğunu ve süreç yaşam döngüsünü yönetir."""

from __future__ import annotations

import logging
import os
import queue
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from app.api.repository import read_json
from app.benchmark.manager import THREAD_LIMITS, stop_process_tree
from app.core.enums import JobStatus
from app.datasets.io import write_json

logger = logging.getLogger(__name__)


class Jobs:
    """Yerel işleri sınırlı kuyrukta seri yürütür ve durumlarını atomik dosyalarda tutar."""

    def __init__(self, root: str | Path) -> None:
        """root altında iş yollarını ve kilitleri hazırlar; henüz süreç başlatmaz."""
        self.root = Path(root)
        self.folder = self.root / "data/processed/web/jobs"
        self.queue: queue.Queue[str] = queue.Queue()
        self.jobs: dict[str, dict[str, Any]] = {}
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        """Yarım kalan işleri başarısız işaretler ve kuyruk thread'ini başlatır.

        Önceki iş başarıyla sürdürülmüş gibi gösterilmez; kalıcı IO hataları yayılır."""
        for path in self.folder.glob("*/status.json"):
            job = read_json(path)
            if not job:
                continue
            if job["status"] in (JobStatus.QUEUED.value, JobStatus.RUNNING.value):
                job.update(
                    status=JobStatus.FAILED.value,
                    error="API restarted before completion; job was not resumed.",
                )
                write_json(path, job)
            self.jobs[job["id"]] = job
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def close(self) -> None:
        """Etkin işleri iptal işaretleyip izleyicinin kapanmasını sınırlı süre bekler."""
        self.stop.set()
        with self.lock:
            for job in self.jobs.values():
                if job["status"] in (JobStatus.QUEUED.value, JobStatus.RUNNING.value):
                    job["cancel_requested"] = True
                    if job["status"] == JobStatus.QUEUED.value:
                        job["status"] = JobStatus.CANCELLED.value
                    self.save(job)
        # Kapanış, iş izleyicisini süresiz bekletmez.
        if self.thread:
            self.thread.join(timeout=8)

    def save(self, job: dict[str, Any]) -> None:
        """job durumunu kendi kimliği altına atomik kaydeder; yazma hataları yayılır."""
        write_json(self.folder / job["id"] / "status.json", job)

    def submit(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        """kind ve payload ile yeni yerel iş oluşturup durum kopyasını döndürür.

        Hatalar: Kuyruk kapasitesi doluysa ValueError; dosya yazılamazsa OSError.
        Dönüşteki sözlük, kilit altındaki canlı durumu doğrudan değiştiremez."""
        with self.lock:
            # Sınır yalnız bekleyenleri değil, çalışan işi de kapsar.
            if (
                sum(
                    queued_job["status"] in (JobStatus.QUEUED.value, JobStatus.RUNNING.value)
                    for queued_job in self.jobs.values()
                )
                >= 8
            ):
                raise ValueError("The local queue is full. Wait for an active job to finish.")
            job_id = uuid.uuid4().hex
            job = dict(
                id=job_id,
                kind=kind,
                status=JobStatus.QUEUED.value,
                created_at=time.time(),
                cancel_requested=False,
                error=None,
                result=None,
            )
            self.jobs[job_id] = job
            write_json(
                self.folder / job_id / "request.json",
                dict(kind=kind, root=str(self.root), payload=payload),
            )
            self.save(job)
            self.queue.put(job_id)
            logger.info("Job queued id=%s kind=%s", job_id, kind)
            return dict(job)

    def get(self, job_id: str) -> dict[str, Any]:
        """job_id işini ilerleme bilgisiyle döndürür; bilinmeyen kimlikte KeyError verir."""
        with self.lock:
            if job_id not in self.jobs:
                raise KeyError("Job not found.")
            job = dict(self.jobs[job_id])
        job["progress"] = read_json(self.folder / job_id / "progress.json")
        return job

    def cancel(self, job_id: str) -> dict[str, Any]:
        """job_id işini iptal için işaretleyip güncel durumu döndürür.

        Bilinmeyen kimlik KeyError oluşturur; tamamlanmış işin sonucu değiştirilmez."""
        with self.lock:
            job = self.jobs[job_id]
            if job["status"] in (JobStatus.QUEUED.value, JobStatus.RUNNING.value):
                job["cancel_requested"] = True
                if job["status"] == JobStatus.QUEUED.value:
                    job["status"] = JobStatus.CANCELLED.value
                self.save(job)
        return self.get(job_id)

    def loop(self) -> None:
        """Kuyruk işlerini yeni süreçlerde sırayla yürütür; iptal ve süre sınırını izler.

        İş hataları log ve kalıcı status/error alanına yazılır; kaybolan başarı üretilmez."""
        while not self.stop.is_set():
            try:
                job_id = self.queue.get(timeout=0.1)
            except queue.Empty:
                continue
            with self.lock:
                job = self.jobs[job_id]
                if job["cancel_requested"]:
                    continue
                job["status"] = JobStatus.RUNNING.value
                job["started_at"] = time.time()
                self.save(job)
                logger.info("Job started id=%s kind=%s", job_id, job["kind"])
            folder = self.folder / job_id
            process = None
            try:
                env = dict(os.environ, **THREAD_LIMITS, PYTHONIOENCODING="utf-8")
                with (folder / "worker.log").open("w", encoding="utf-8") as log:
                    process = subprocess.Popen(
                        [sys.executable, "-m", "app.api.worker", str(folder / "request.json")],
                        stdout=log,
                        stderr=log,
                        env=env,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    )
                    # İş başına 30 dakikalık yerel süreç bütçesi uygulanır.
                    while process.poll() is None:
                        if (
                            self.stop.is_set()
                            or job["cancel_requested"]
                            or time.time() - job["started_at"] > 1800
                        ):
                            stop_process_tree(process)
                            break
                        time.sleep(0.1)
                result = read_json(folder / "result.json")
                with self.lock:
                    job["result"] = result
                    if job["cancel_requested"] or self.stop.is_set():
                        job["status"] = JobStatus.CANCELLED.value
                    elif (
                        process.returncode == 0
                        and result
                        and result.get("status") == JobStatus.COMPLETED.value
                    ):
                        job["status"] = JobStatus.COMPLETED.value
                    else:
                        job["status"] = JobStatus.FAILED.value
                        job["error"] = (
                            (result or {}).get("error")
                            or "Worker failed or exceeded the 30-minute local job budget. See local worker log."
                        )
                    job["finished_at"] = time.time()
                    self.save(job)
                    logger.info("Job finished id=%s status=%s", job_id, job["status"])
            except Exception as exc:
                logger.exception("Job failed id=%s", job_id)
                if process is not None and process.poll() is None:
                    stop_process_tree(process)
                with self.lock:
                    job.update(
                        status=JobStatus.FAILED.value, error=str(exc), finished_at=time.time()
                    )
                    self.save(job)
