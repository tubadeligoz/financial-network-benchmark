from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

import psutil

from app.algorithms.base import positive_number
from app.core.constants import (
    MILLISECONDS_PER_SECOND,
    NANOSECONDS_PER_MILLISECOND,
    NANOSECONDS_PER_SECOND,
)
from app.core.enums import MeasurementProfile


class KernelMeasurement:
    """Yalnız compute sınırını ölçer; RSS örnekleyicisi ayrı bellek denemesinde açılır."""

    def __init__(
        self, profile: MeasurementProfile, interval_ms: float, phase: Callable[[str], None]
    ) -> None:
        """profile ölçüm türünü, interval_ms örnek aralığını ve phase callback'ini hazırlar.

        Geçersiz profil veya pozitif olmayan aralık ValueError oluşturur."""
        self.profile = MeasurementProfile(profile)
        positive_number(interval_ms, "sample_interval_ms")
        if not callable(phase):
            raise TypeError("phase must be a callable accepting a stage name.")
        self.interval_seconds, self.phase = interval_ms / MILLISECONDS_PER_SECOND, phase
        self.values: dict[str, Any] = {}
        self.samples: list[tuple[int, int]] = []
        self.stop_event = threading.Event()
        self.process = psutil.Process()
        self.sampling_error: Exception | None = None

    def sample(self) -> None:
        """Monotonik zaman ve mevcut süreç RSS örneğini samples listesine ekler."""
        self.samples.append((time.perf_counter_ns(), self.process.memory_info().rss))

    def monitor(self) -> None:
        """Bellek denemesinde durdurma işaretine kadar kayıtlı aralıkla RSS örnekler."""
        try:
            while not self.stop_event.wait(self.interval_seconds):
                self.sample()
        except Exception as exc:
            # Arka plan thread hatası başarılı ama eksik RSS ölçümü gibi yayımlanamaz.
            self.sampling_error = exc
            self.stop_event.set()

    def __enter__(self) -> KernelMeasurement:
        """Baseline RSS'yi ve sayaçları başlatıp ölçüm nesnesini döndürür.

        Örnekleyici yalnız memory profilinde açılır; bu başlangıç sırası protokoldür."""
        self.values["baseline_rss_bytes"] = self.process.memory_info().rss
        if self.profile == MeasurementProfile.MEMORY:
            self.sample()
            self.sampler_thread = threading.Thread(target=self.monitor, daemon=True)
            self.sampler_thread.start()
        self.phase("computing")
        self.start_cpu_ns = time.process_time_ns()
        self.start_wall_ns = time.perf_counter_ns()
        return self

    def __exit__(self, *exc: object) -> None:
        """Sayaçları durdurup süre/CPU/RSS ölçümlerini values içine yazar.

        Başarısız compute istisnasını bastırmaz. Örneklenen tepe kesin tahsis miktarı
        değildir; süreç baseline'ı ve GIL/OS örnekleme boşlukları ayrıca kaydedilir."""
        elapsed = (time.perf_counter_ns() - self.start_wall_ns) / NANOSECONDS_PER_SECOND
        cpu = (time.process_time_ns() - self.start_cpu_ns) / NANOSECONDS_PER_SECOND
        self.values.update(
            attempt_compute_seconds=elapsed,
            cpu_seconds=cpu,
            effective_cpu_percent=100 * cpu / elapsed if elapsed else None,
        )
        self.phase("postprocessing")
        if self.profile == MeasurementProfile.MEMORY:
            self.sample()
            self.stop_event.set()
            self.sampler_thread.join()
            if self.sampling_error is not None:
                raise RuntimeError(
                    "RSS sampler failed; this memory trial has no valid measurement."
                ) from self.sampling_error
            peak = max(sample[1] for sample in self.samples)
            self.values.update(
                sampled_peak_rss_bytes=peak,
                sampled_peak_delta_bytes=max(0, peak - self.values["baseline_rss_bytes"]),
                sample_count=len(self.samples),
                maximum_sample_gap_ms=max(
                    (next_sample[0] - previous_sample[0]) / NANOSECONDS_PER_MILLISECOND
                    for previous_sample, next_sample in zip(self.samples, self.samples[1:])
                ),
                sample_interval_ms=self.interval_seconds * MILLISECONDS_PER_SECOND,
            )
        else:
            self.values.update(sampled_peak_rss_bytes=None, sampled_peak_delta_bytes=None)


def process_peak() -> dict[str, Any]:
    """İşletim sisteminin süreç ömrü RSS tepesini byte cinsinden döndürür.

    Windows peak_wset; Unix ru_maxrss kullanır. macOS byte, diğer Unix KiB
    bildirir; destek yoksa None döner. Bu değer yalnız compute belleği değildir."""
    info = psutil.Process().memory_info()
    if hasattr(info, "peak_wset"):
        return dict(
            process_peak_rss_bytes=info.peak_wset,
            process_peak_method="Windows peak working set through result assembly",
        )
    try:
        import resource
        import sys

        # resource Windows'ta yoktur; isteğe bağlı Unix API'si çalışma anında çözülür.
        peak = getattr(resource, "getrusage")(getattr(resource, "RUSAGE_SELF")).ru_maxrss
        return dict(
            process_peak_rss_bytes=int(peak if sys.platform == "darwin" else peak * 1024),
            process_peak_method="OS process lifetime high-water mark through result assembly",
        )
    except ImportError:
        return dict(process_peak_rss_bytes=None, process_peak_method="unavailable")
