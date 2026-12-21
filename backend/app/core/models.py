"""Kaynak veri, doğrulama bulgusu ve seçilmiş dönem için ortak veri modelleri."""

from dataclasses import asdict, dataclass, field
from typing import Any


class DataError(ValueError):
    """Kullanıcı girdisi hatasını CLI'da yönlendirici mesajla temsil eder."""


@dataclass
class Report:
    """Kaynağı, seçimleri ve silinmeyen doğrulama bulgularını birlikte tutar."""

    provenance: dict[str, Any]
    selection: dict[str, Any] = field(default_factory=dict)
    input_rows: int = 0
    selected_rows: int = 0
    issues: list[dict[str, Any]] = field(default_factory=list)
    transformations: list[dict[str, Any]] = field(default_factory=list)

    def add(self, severity: str, code: str, message: str, row: int | None = None) -> None:
        """severity/code/message bulgusunu kaynak row numarasıyla kaydeder; veri silmez."""
        self.issues.append(dict(severity=severity, code=code, message=message, row=row))

    @property
    def valid(self) -> bool:
        """En az bir error bulgusu yoksa True döndürür; uyarı başarıdan ayrıdır."""
        return not any(issue["severity"] == "error" for issue in self.issues)

    def to_dict(self) -> dict[str, Any]:
        """Raporun JSON uyumlu alanlarını hesaplanan valid bilgisiyle döndürür."""
        return dict(asdict(self), valid=self.valid)


@dataclass
class Dataset:
    """Tek period için kanonik nodes/edges kayıtlarını report provenansıyla taşır."""

    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    report: Report
    period: str
