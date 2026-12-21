from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import (
    DEFAULT_ALGORITHM_TIMEOUT_SECONDS,
    DEFAULT_RANDOM_SEED,
    MINIMUM_MEASUREMENT_REPEATS,
    PYTHON_HASH_SEED_UPPER_BOUND,
)


class Selection(BaseModel):
    """Kayıtlı veri seti ve dönem seçiminin HTTP giriş sözleşmesi."""

    model_config = ConfigDict(extra="forbid")
    dataset: str = Field(min_length=1, max_length=100)
    period: str = Field(min_length=1, max_length=20)


class AlgorithmRequest(Selection):
    """Yöntem kimliğini ve dış parametreleri doğrulanacak seçimle taşır."""

    algorithm_id: Literal["strength", "betweenness", "pagerank", "debtrank"]
    parameters: dict[str, Any] = Field(default_factory=dict)


class Case(BaseModel):
    """Benzersiz case_id ile bir algoritma/parametre deney koşulunu tanımlar."""

    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,60}$")
    algorithm_id: Literal["strength", "betweenness", "pagerank", "debtrank"]
    parameters: dict[str, Any] = Field(default_factory=dict)


class BenchmarkRequest(Selection):
    """Yerel deney isteğinin tekrar, seed ve süre sınırlarını doğrular."""

    algorithms: list[Case] = Field(min_length=1, max_length=8)
    repeat_count: int = Field(
        default=MINIMUM_MEASUREMENT_REPEATS, ge=MINIMUM_MEASUREMENT_REPEATS, le=20, strict=True
    )
    random_seed: int = Field(
        default=DEFAULT_RANDOM_SEED, ge=0, le=PYTHON_HASH_SEED_UPPER_BOUND - 1, strict=True
    )
    algorithm_timeout_seconds: float = Field(
        default=DEFAULT_ALGORITHM_TIMEOUT_SECONDS, ge=0.1, le=120, allow_inf_nan=False
    )


class StressRequest(BaseModel):
    """Sentetik banka dönemleri, başlangıç düğümleri ve şok büyüklüklerini taşır."""

    model_config = ConfigDict(extra="forbid")
    dataset: str = Field(min_length=1, max_length=100)
    periods: list[str] = Field(min_length=1, max_length=4)
    shocked_nodes: list[str] = Field(min_length=1, max_length=20)
    shock_magnitudes: list[float] = Field(min_length=1, max_length=6)
