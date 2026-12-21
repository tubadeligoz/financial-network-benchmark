"""JSON değerlerini koruyan sonlu seçeneklere ait tür güvenli sözleşmeler.

Üyelerin değerleri API ve deney dosyalarında aynı İngilizce string olarak
korunur; eski JSON konfigürasyonları ayrıca dönüştürülmeden okunabilir.
"""

from enum import Enum, StrEnum


class BetweennessMode(StrEnum):
    """En kısa yol uzaklığının birim adım veya ters maruziyet olmasını belirtir."""

    UNWEIGHTED = "unweighted"
    INVERSE_EXPOSURE = "inverse_exposure"


class StrengthMetric(StrEnum):
    """Düğüm sıralamasında kullanılabilen derece ve maruziyet ölçümleri."""

    IN_DEGREE = "in_degree"
    OUT_DEGREE = "out_degree"
    IN_STRENGTH = "in_strength"
    OUT_STRENGTH = "out_strength"
    TOTAL_STRENGTH = "total_strength"


class DebtRankMode(StrEnum):
    """Ortak şok senaryosunu ayrı tek düğüm etki deneylerinden ayırır."""

    SCENARIO = "scenario"
    IMPACT_RANKING = "impact_ranking"


class DistressState(StrEnum):
    """Tek geçişli DebtRank durumları: etkilenmemiş U, etkin D, pasif I."""

    UNDISTRESSED = "U"
    DISTRESSED = "D"
    INACTIVE = "I"


class AlgorithmStatus(StrEnum):
    """Algoritma sonucunun başarısını ve başarısızlık aşamasını ayırır."""

    PENDING = "pending"
    COMPLETED = "completed"
    NONCONVERGED = "nonconverged"
    INVALID_PARAMETERS = "invalid_parameters"
    INVALID_GRAPH = "invalid_graph"
    FAILED = "failed"


class JobStatus(str, Enum):
    """Yerel iş kuyruğunun, algoritma sonucundan ayrı yaşam döngüsü.

    Dış kayıtlarda üyelerin kendisi değil, düz string olan value kullanılır.
    """

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobKind(str, Enum):
    """Yerel worker'a yönlendirilen iş türleri."""

    ALGORITHM = "algorithm"
    BENCHMARK = "benchmark"
    STRESS = "stress"


class SourceKind(StrEnum):
    """Kaynak yükleyicisini seçer; gözlemlenmiş ve sentetik veriyi birleştirmez."""

    BIS = "bis"
    SNAPSHOT = "snapshot"
    SYNTHETIC = "synthetic"
    SYNTHETIC_FINANCIAL = "synthetic_financial"
    RECONSTRUCTED_INTERBANK = "reconstructed_interbank"


class SyntheticModel(StrEnum):
    """Mevcut sentetik topoloji üreticilerinin kimlikleri."""

    ERDOS_RENYI = "erdos_renyi"
    PREFERENTIAL_ATTACHMENT = "preferential_attachment"


class MeasurementProfile(StrEnum):
    """Süre denemesinde bellek örnekleyicisinin açılmasını önleyen ölçüm ayrımı."""

    TIMING = "timing"
    MEMORY = "memory"


class MissingValuePolicy(StrEnum):
    """Eksik veya sıfır gözlemi reddetme ya da raporlayarak dışlama politikası."""

    ERROR = "error"
    EXCLUDE = "exclude"


class SelfLoopPolicy(StrEnum):
    """Aynı ülkeye dönen kenarı açıkça tutma veya reddetme politikası."""

    ERROR = "error"
    KEEP = "keep"


class ExportFormat(StrEnum):
    """HTTP dışa aktarımının desteklenen dosya biçimleri."""

    JSON = "json"
    CSV = "csv"
