"""Yönetici sınırları içinde her işletim sistemi sürecinde tek deneme yürütür."""

from __future__ import annotations

import gc
import json
import sys
import time
from pathlib import Path
from typing import Any

from app.algorithms import AlgorithmEngine
from app.benchmark.measurement import KernelMeasurement, process_peak
from app.benchmark.source import identity, load_source
from app.core.constants import (
    FILE_ACCESS_RETRY_COUNT,
    NANOSECONDS_PER_SECOND,
    PHASE_RETRY_DELAY_SECONDS,
)
from app.core.enums import MeasurementProfile
from app.datasets.io import write_json


def execute(job: dict[str, Any]) -> dict[str, Any]:
    """job kaynağını yükler, hash doğrular ve ölçümsüz warm-up sonrası bir deneme yürütür.

    Döndürür: Ayrı kernel/engine süreleri, bellek ve algoritma durumu. Başarısız
    hesaplamada başarılı runtime None kalır; kimlik uyuşmazlığında ValueError verir."""
    phase_path = Path(job["phase_path"])

    def phase(name: str) -> None:
        """name aşamasını monotonik zamanla atomik kaydeder; kalıcı IO hatası yayılır."""
        tmp = phase_path.with_suffix(".tmp")
        write_json(tmp, dict(stage=name, monotonic=time.monotonic()))
        for attempt in range(FILE_ACCESS_RETRY_COUNT):
            try:
                tmp.replace(phase_path)
                break
            except PermissionError:
                if attempt == FILE_ACCESS_RETRY_COUNT - 1:
                    raise
                time.sleep(PHASE_RETRY_DELAY_SECONDS)

    phase("loading")
    graph, pipeline, warnings = load_source(job["config"]["source"])
    actual = identity(graph)
    if actual != job["identity"]:
        raise ValueError("Worker graph differs from preflight identity.")
    engine = AlgorithmEngine()
    case = job["case"]
    for _ in range(job["config"]["warmup_count"]):
        phase("warmup")
        warm = engine.run(case["algorithm_id"], graph, case["parameters"])
        if warm.status != "completed":
            return dict(
                status=warm.status,
                runtime_seconds=None,
                pipeline=pipeline,
                result=warm.to_dict(),
                identity=actual,
                error=warm.error,
            )
        del warm
    gc.collect()
    phase("preparing")
    measurement = KernelMeasurement(
        MeasurementProfile(job["profile"]),
        job["config"]["measurement"]["sample_interval_ms"],
        phase,
    )
    start = time.perf_counter_ns()
    result = engine.run(
        case["algorithm_id"], graph, case["parameters"], compute_context=lambda: measurement
    )
    engine_elapsed = (time.perf_counter_ns() - start) / NANOSECONDS_PER_SECOND
    result.experiment_id = job["config"]["experiment_id"]
    measured = dict(measurement.values)
    measured.update(process_peak())
    phase("finished")
    return dict(
        status=result.status,
        runtime_seconds=(
            measured.get("attempt_compute_seconds") if result.status == "completed" else None
        ),
        engine_elapsed_seconds=engine_elapsed,
        pipeline=pipeline,
        memory=measured,
        result=result.to_dict(),
        identity=actual,
        error=result.error,
    )


def main() -> None:
    """Tek iş dosyasını çalıştırıp sonucu JSON'a kaydeder.

    Worker hataları worker_error olarak yazılır; başarısız süre sıfıra çevrilmez."""
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        result = execute(job)
    except Exception as exc:
        result = dict(
            status="worker_error",
            runtime_seconds=None,
            error=dict(code="worker_error", message=str(exc)),
        )
    write_json(job["output_path"], result)


if __name__ == "__main__":
    main()
