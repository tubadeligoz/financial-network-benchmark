"""Doğrulanmış benchmark konfigürasyonunun statik alan sözleşmeleri."""

from typing import Any, NotRequired, TypedDict

from app.core.enums import SourceKind


class SourceConfig(TypedDict):
    """Kaynak seçimini ve seçilen adaptörün isteğe bağlı alanlarını taşır."""

    kind: SourceKind
    input: NotRequired[str]
    manifest: NotRequired[str]
    path: NotRequired[str]
    period: NotRequired[str]
    generator: NotRequired[dict[str, Any]]
    missing_policy: NotRequired[str]
    zero_policy: NotRequired[str]
    self_loop_policy: NotRequired[str]


class AlgorithmCase(TypedDict):
    """Aynı yöntemin farklı parametreli deney koşullarını case_id ile ayırır."""

    case_id: str
    algorithm_id: str
    parameters: dict[str, Any]


class TimeoutConfig(TypedDict):
    """Tüm süreç ve hesaplama bütçelerini saniye cinsinden ayrı tutar."""

    trial_seconds: float
    algorithm_seconds: float


class MeasurementConfig(TypedDict):
    """Bellek tekrar sayısını, RSS örnekleme aralığını ve MiB sınırını tanımlar."""

    memory_repeats: int
    sample_interval_ms: float
    rss_limit_mb: float


class BenchmarkConfig(TypedDict):
    """Doğrulama sonrasında bütün varsayılanları tamamlanmış deney ayarları."""

    experiment_id: str
    source: SourceConfig
    algorithms: list[AlgorithmCase]
    repeat_count: int
    random_seed: int
    warmup_count: int
    timeout: TimeoutConfig
    measurement: MeasurementConfig
    top_k: list[int]
    expected_graph: NotRequired[dict[str, Any]]
