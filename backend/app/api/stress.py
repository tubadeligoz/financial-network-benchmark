"""BIS verisinden bağımsız, açıkça sentetik senaryo deneylerini kaydeder."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.algorithms import AlgorithmEngine
from app.benchmark.source import load_source
from app.core.enums import AlgorithmStatus, DebtRankMode
from app.datasets.io import write_json


def run_stress_suite(
    root: Path, payload: dict[str, Any], progress: Callable[[str], None]
) -> dict[str, Any]:
    """root altında payload sentetik senaryolarını çalıştırıp deney sözlüğünü döndürür.

    progress ilerleme callback'idir. Graf hash'i değişirse veya DebtRank başarısızsa
    ValueError oluşturur; başlangıç şoku ve yayılım ayrı alanlarda kaydedilir."""
    experiment_id = "stress-" + uuid.uuid4().hex
    suite = dict(
        id=experiment_id,
        experiment_id=experiment_id,
        dataset_key=payload["dataset"],
        status="running",
        data_kind="synthetic",
        label="SYNTHETIC — NOT CALIBRATED TO BIS",
        scenarios=[],
        impact_rankings=[],
    )
    engine = AlgorithmEngine()
    total = len(payload["sources"]) * len(payload["shock_magnitudes"]) * 2
    completed = 0
    for source in payload["sources"]:
        graph, _, _ = load_source(source["source"])
        if graph.graph["graph_sha256"] != source["graph_sha256"]:
            raise ValueError("Graph changed since stress submission.")
        for magnitude in payload["shock_magnitudes"]:
            for mode in (DebtRankMode.SCENARIO.value, DebtRankMode.IMPACT_RANKING.value):
                parameters = (
                    dict(
                        mode=mode,
                        initial_shocks={node_id: magnitude for node_id in payload["shocked_nodes"]},
                    )
                    if mode == DebtRankMode.SCENARIO.value
                    else dict(mode=mode, shock_magnitude=magnitude)
                )
                result = engine.run("debtrank", graph, parameters)
                result.experiment_id = experiment_id
                if result.status != AlgorithmStatus.COMPLETED.value:
                    raise ValueError(
                        (result.error or {}).get(
                            "message", "DebtRank failed without an error description."
                        )
                    )
                suite[
                    "scenarios" if mode == DebtRankMode.SCENARIO.value else "impact_rankings"
                ].append(result.to_dict())
                completed += 1
                progress(f"Synthetic stress {completed}/{total} {graph.graph['period']} {mode}")
    suite["status"] = "completed"
    write_json(root / "data/processed/web/stress" / f"{experiment_id}.json", suite)
    return suite
