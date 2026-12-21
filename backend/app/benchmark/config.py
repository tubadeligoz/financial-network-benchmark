"""Dış JSON ayarlarını yan etkisiz doğrular; deney protokolünü tek yerde tanımlar."""

import copy
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from app.algorithms import AlgorithmEngine
from app.algorithms.base import positive_number
from app.benchmark.models import BenchmarkConfig
from app.core.constants import (
    DEFAULT_ALGORITHM_TIMEOUT_SECONDS,
    DEFAULT_MEMORY_SAMPLE_INTERVAL_MS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_RSS_LIMIT_MIB,
    DEFAULT_TOP_COUNTS,
    DEFAULT_TRIAL_TIMEOUT_SECONDS,
    DEFAULT_WARMUP_COUNT,
    MAXIMUM_WARMUP_COUNT,
    MINIMUM_MEASUREMENT_REPEATS,
    PYTHON_HASH_SEED_UPPER_BOUND,
)
from app.core.enums import SourceKind
from app.datasets import interbank


def positive(value: object, name: str) -> None:
    """name bütçesinin pozitifliğini doğrular; uygun değilse ValueError oluşturur."""
    positive_number(value, name)


def validate_config(config: Mapping[str, Any]) -> BenchmarkConfig:
    """config girdisini doğrular, kopyasında varsayılanları tamamlayıp döndürür.

    Hatalar: Eksik/yanlış türde alan, bilinmeyen seçenek veya geçersiz sayıda ValueError.
    Girdi sözlüğü ve eski deney dosyaları değiştirilmez. Algoritma parametrelerinin
    matematiksel kontrolü yöntemin resolve arayüzüne bırakılır.
    """
    if not isinstance(config, Mapping) or any(not isinstance(key, str) for key in config):
        raise ValueError("Benchmark configuration must be an object with string field names.")
    validated_config = copy.deepcopy(dict(config))
    try:
        json.dumps(validated_config, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Benchmark configuration must contain JSON values with finite numbers."
        ) from exc
    missing_fields = {"experiment_id", "source", "algorithms"} - set(validated_config)
    if missing_fields:
        raise ValueError(f"Missing required configuration fields: {sorted(missing_fields)}")
    allowed = {
        "experiment_id",
        "source",
        "algorithms",
        "repeat_count",
        "random_seed",
        "warmup_count",
        "timeout",
        "measurement",
        "top_k",
        "expected_graph",
    }
    if set(validated_config) - allowed:
        raise ValueError(f"Unknown config fields: {sorted(set(validated_config) - allowed)}")
    if not isinstance(validated_config["experiment_id"], str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", validated_config.get("experiment_id", "")
    ):
        raise ValueError("experiment_id must be a safe 1..80 character identifier.")
    validated_config.setdefault("repeat_count", MINIMUM_MEASUREMENT_REPEATS)
    validated_config.setdefault("random_seed", DEFAULT_RANDOM_SEED)
    validated_config.setdefault("warmup_count", DEFAULT_WARMUP_COUNT)
    if (
        type(validated_config["repeat_count"]) is not int
        or validated_config["repeat_count"] < MINIMUM_MEASUREMENT_REPEATS
    ):
        raise ValueError("repeat_count must be at least 5.")
    if (
        type(validated_config["random_seed"]) is not int
        or not 0 <= validated_config["random_seed"] < PYTHON_HASH_SEED_UPPER_BOUND
    ):
        raise ValueError("random_seed must be an integer in 0..2**32-1 (PYTHONHASHSEED).")
    if (
        type(validated_config["warmup_count"]) is not int
        or not 0 <= validated_config["warmup_count"] <= MAXIMUM_WARMUP_COUNT
    ):
        raise ValueError("warmup_count must be 0..10.")
    for object_field in ("timeout", "measurement", "expected_graph"):
        if object_field in validated_config and not isinstance(
            validated_config[object_field], dict
        ):
            raise ValueError(f"{object_field} must be an object.")
    validated_config["timeout"] = dict(
        {
            "trial_seconds": DEFAULT_TRIAL_TIMEOUT_SECONDS,
            "algorithm_seconds": DEFAULT_ALGORITHM_TIMEOUT_SECONDS,
        },
        **validated_config.get("timeout", {}),
    )
    if set(validated_config["timeout"]) != {"trial_seconds", "algorithm_seconds"}:
        raise ValueError("Unknown timeout settings.")
    for key, value in validated_config["timeout"].items():
        positive(value, key)
    validated_config["measurement"] = dict(
        {
            "memory_repeats": MINIMUM_MEASUREMENT_REPEATS,
            "sample_interval_ms": DEFAULT_MEMORY_SAMPLE_INTERVAL_MS,
            "rss_limit_mb": DEFAULT_RSS_LIMIT_MIB,
        },
        **validated_config.get("measurement", {}),
    )
    if set(validated_config["measurement"]) != {
        "memory_repeats",
        "sample_interval_ms",
        "rss_limit_mb",
    }:
        raise ValueError("Unknown measurement settings.")
    if (
        type(validated_config["measurement"]["memory_repeats"]) is not int
        or validated_config["measurement"]["memory_repeats"] < MINIMUM_MEASUREMENT_REPEATS
    ):
        raise ValueError("memory_repeats must be >=5, separate from timing repeats.")
    for key in ("sample_interval_ms", "rss_limit_mb"):
        positive(validated_config["measurement"][key], key)
    validated_config.setdefault("top_k", list(DEFAULT_TOP_COUNTS))
    if not isinstance(validated_config["top_k"], list) or any(
        type(top_count) is not int or top_count < 1 for top_count in validated_config["top_k"]
    ):
        raise ValueError("top_k must contain positive integers.")
    if len(validated_config["top_k"]) != len(set(validated_config["top_k"])):
        raise ValueError("Duplicate top_k.")
    source = validated_config["source"]
    if not isinstance(source, dict):
        raise ValueError("source must be an object.")
    try:
        source_kind = source.get("kind")
        if not isinstance(source_kind, str):
            raise ValueError("source.kind must be a string.")
        source["kind"] = SourceKind(source_kind)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Unknown source kind; choose one of {tuple(SourceKind)}.") from exc
    kinds = {
        SourceKind.BIS.value: {
            "kind",
            "input",
            "manifest",
            "period",
            "missing_policy",
            "zero_policy",
            "self_loop_policy",
        },
        SourceKind.SNAPSHOT.value: {"kind", "path"},
        SourceKind.SYNTHETIC.value: {"kind", "generator"},
        interbank.KIND: {"kind", "path", "period"},
        SourceKind.SYNTHETIC_FINANCIAL.value: {"kind", "period"},
    }
    if source.get("kind") not in kinds or set(source) - kinds[source["kind"]]:
        raise ValueError("Unknown source kind/fields.")
    required_source_fields = {
        SourceKind.BIS: {"input", "manifest", "period"},
        SourceKind.SNAPSHOT: {"path"},
        SourceKind.SYNTHETIC: {"generator"},
        SourceKind.SYNTHETIC_FINANCIAL: {"period"},
        SourceKind.RECONSTRUCTED_INTERBANK: {"path", "period"},
    }
    missing_source_fields = required_source_fields[source["kind"]] - set(source)
    if missing_source_fields:
        raise ValueError(
            f"Missing source fields for {source['kind']}: {sorted(missing_source_fields)}"
        )
    if source["kind"] == SourceKind.SYNTHETIC and not isinstance(source["generator"], dict):
        raise ValueError("source.generator must be an object.")
    if "period" in source and (not isinstance(source["period"], str) or not source["period"]):
        raise ValueError("source.period must be a nonempty string.")
    if source["kind"] == interbank.KIND and (
        not source.get("path") or source.get("period") != interbank.PERIOD
    ):
        raise ValueError("UK reconstruction requires a local folder and period 2023.")
    for key in ("input", "manifest", "path"):
        if key in source:
            if not isinstance(source[key], str) or not source[key]:
                raise ValueError(f"source.{key} must be a nonempty path string.")
            source[key] = str(Path(source[key]).resolve())
    algorithms = validated_config["algorithms"]
    if not isinstance(algorithms, list) or not algorithms:
        raise ValueError("At least one algorithm case is required.")
    engine = AlgorithmEngine()
    catalog = {
        algorithm_spec["algorithm_id"]: algorithm_spec for algorithm_spec in engine.catalog()
    }
    seen = set()
    for case in algorithms:
        if not isinstance(case, dict) or not isinstance(case.get("algorithm_id"), str):
            raise ValueError("Every algorithm case must be an object with a string algorithm_id.")
        if set(case) - {"case_id", "algorithm_id", "parameters"}:
            raise ValueError("Unknown algorithm case fields.")
        case.setdefault("case_id", case["algorithm_id"])
        if (
            not isinstance(case["case_id"], str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", case["case_id"])
            or case["case_id"] in seen
        ):
            raise ValueError("Algorithm case IDs must be unique safe identifiers.")
        seen.add(case["case_id"])
        if case["algorithm_id"] not in catalog:
            raise ValueError("Unknown algorithm ID.")
        params = case.setdefault("parameters", {})
        if not isinstance(params, dict):
            raise ValueError("Algorithm parameters must be an object.")
        if case["algorithm_id"] == "betweenness":
            params.setdefault("seed", validated_config["random_seed"])
        # Varsayılanları case'e yeniden yazmayız; eski etkin konfigürasyon kimliği korunur.
        # Matematiksel doğrulama algoritmanın sorumluluğudur, burada çoğaltılmaz.
        engine.resolve_parameters(case["algorithm_id"], params)
    return cast(BenchmarkConfig, validated_config)
