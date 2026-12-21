"""Algoritmaların ortak, türlenmiş giriş ve sonuç sözleşmeleri."""

import math
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Generic, TypedDict, TypeVar, cast

import networkx as nx

from app.core.constants import DEFAULT_TOP_COUNTS
from app.core.enums import AlgorithmStatus

ParametersT = TypeVar("ParametersT", bound=Mapping[str, Any])


class NodeScore(TypedDict):
    """Bir düğümün sırasını, esas skorunu ve yardımcı ölçümlerini taşır."""

    node_id: str
    score: float
    rank: int
    metrics: dict[str, float]


@dataclass(frozen=True)
class AlgorithmSpec:
    """Yöntemin kimliğini, sürümünü, varsayılanlarını ve ağırlık semantiğini tanımlar."""

    algorithm_id: str
    name: str
    version: str
    parameters: dict[str, Any]
    required_weight_semantics: str
    supported_graph_types: tuple[str, ...] = ("DiGraph",)
    execution_method: str = "compute(graph, resolved_parameters)"
    result_schema: str = "fnb.node-scores.v1"


@dataclass
class Computation:
    """Hesaplama çekirdeğinden çıkan skorları ve açıklayıcı bilgileri taşır."""

    scores: dict[str, float]
    metrics: dict[str, dict[str, float]] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AlgorithmResult:
    """Başarıları ve hataları aynı provenans ve sonuç sözleşmesinde temsil eder."""

    algorithm_id: str
    algorithm_name: str
    algorithm_version: str
    dataset_id: str | None
    dataset_version: str | None
    period: str | None
    graph_sha256: str | None
    parameters: dict[str, Any]
    status: AlgorithmStatus
    scores: list[NodeScore] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    error: dict[str, str] | None = None
    schema_version: str = "fnb.node-scores.v1"
    experiment_id: str | None = None

    def top(self, count: int) -> list[NodeScore]:
        """İlk count skoru döndürür; pozitif tam sayı dışındaki girdide ValueError verir.

        bool, Python'da int alt türü olsa da düğüm sayısı olarak kabul edilmez.
        """
        if type(count) is not int or count < 1:
            raise ValueError("Top-N must be a positive integer.")
        return self.scores[:count]

    def to_dict(self) -> dict[str, Any]:
        """JSON uyumlu provenans, durum, skor ve Top-5/10/20 sözlüğünü döndürür.

        Hata sonucundaki NaN veya sonsuz girdiler geçerli sayısal skor gibi yazılmaz.
        """

        def safe(value: Any) -> Any:
            """İç içe hata girdilerini JSON'un desteklediği değerlere dönüştürür."""
            if isinstance(value, dict):
                return {str(key): safe(item) for key, item in value.items()}
            if isinstance(value, (list, tuple)):
                return [safe(item) for item in value]
            if isinstance(value, float) and not math.isfinite(value):
                return repr(value)  # Geçersiz istek değeri hata kaydında incelenebilir kalır.
            if value is None or isinstance(value, (str, int, float, bool)):
                return value
            return repr(value)

        payload = dict(
            asdict(self), top_nodes={str(count): self.top(count) for count in DEFAULT_TOP_COUNTS}
        )
        return cast(dict[str, Any], safe(payload))


class Algorithm(ABC, Generic[ParametersT]):
    """Yeni yöntemleri motora ekleyen ve doğrulanmış parametre türünü koruyan arayüz."""

    spec: AlgorithmSpec

    def resolve(self, parameters: Mapping[str, Any]) -> ParametersT:
        """Varsayılanları uygular; bilinmeyen anahtarda ValueError oluşturur.

        Parametreler: parameters dış JSON'dan gelen ad/değer eşlemeleridir.
        Döndürür: Kaynak sözlüğü değiştirmeden hazırlanmış etkin ayarlar.
        """
        unknown = set(parameters) - set(self.spec.parameters)
        if unknown:
            raise ValueError(f"Unknown parameters: {sorted(unknown)}")
        return cast(ParametersT, dict(self.spec.parameters, **parameters))

    def validate_graph_parameters(self, graph: nx.DiGraph, parameters: ParametersT) -> None:
        """graph ve parameters için yönteme özgü ek koşulları doğrular.

        Varsayılan uygulama ek koşul koymaz; alt yöntemler uyumsuz graf boyutunda
        veya eksik finansal girdide ValueError oluşturur.
        """

    @abstractmethod
    def compute(self, graph: nx.DiGraph, parameters: ParametersT) -> Computation:
        """Salt okunur graph ve doğrulanmış parameters ile Computation döndürür.

        Hesaplama ve yakınsama hataları motor tarafından durum kaydına dönüştürülür.
        """


def positive_number(value: object, name: str) -> None:
    """value sonlu pozitif sayı değilse name alanı için ValueError oluşturur."""
    message = f"{name} must be a finite positive number."
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(message)
    try:
        if not math.isfinite(value) or value <= 0:
            raise ValueError(message)
    except OverflowError as exc:
        raise ValueError(message) from exc


def boolean(value: object, name: str) -> None:
    """value gerçek bool değilse name alanı için ValueError oluşturur."""
    if type(value) is not bool:
        raise ValueError(f"{name} must be boolean.")
