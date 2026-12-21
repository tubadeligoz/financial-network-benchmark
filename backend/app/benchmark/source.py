from __future__ import annotations

from collections.abc import Mapping
from time import perf_counter_ns
from typing import Any

import networkx as nx

from app.algorithms.cli import read_snapshot
from app.algorithms.engine import fingerprint
from app.benchmark.synthetic import generate_synthetic
from app.core.enums import MissingValuePolicy, SelfLoopPolicy, SourceKind
from app.datasets import interbank
from app.datasets.bis import load_bis
from app.datasets.financial import load_synthetic_banks
from app.graph.builder import build_graph


def load_source(source: Mapping[str, Any]) -> tuple[nx.DiGraph, dict[str, Any], dict[str, Any]]:
    """source seçimine göre doğrulanmış graf, aşama süreleri ve doğrulama raporu döndürür.

    Hatalar: Bilinmeyen kaynak, yanlış dönem veya graf hash'inde ValueError;
    okuma hataları yayılır. Uygulanmayan aşamalar None kalır, süreye sıfır eklenmez."""
    times: dict[str, float | None] = dict(
        dataset_load_validation_seconds=None,
        graph_build_seconds=None,
        snapshot_read_seconds=None,
        synthetic_generation_seconds=None,
    )
    start = perf_counter_ns()
    source_kind = SourceKind(source["kind"])
    if source_kind == SourceKind.BIS:
        data = load_bis(
            source["input"],
            source["manifest"],
            source["period"],
            missing_policy=MissingValuePolicy(
                source.get("missing_policy", MissingValuePolicy.ERROR)
            ),
            zero_policy=MissingValuePolicy(source.get("zero_policy", MissingValuePolicy.ERROR)),
            self_loop_policy=SelfLoopPolicy(source.get("self_loop_policy", SelfLoopPolicy.ERROR)),
        )
        times["dataset_load_validation_seconds"] = (perf_counter_ns() - start) / 1e9
        start = perf_counter_ns()
        graph = build_graph(data)
        times["graph_build_seconds"] = (perf_counter_ns() - start) / 1e9
        warnings = data.report.to_dict()
    elif source_kind == SourceKind.RECONSTRUCTED_INTERBANK:
        if source.get("period") != interbank.PERIOD:
            raise ValueError("UK reconstruction requires period 2023.")
        tables = interbank.read_tables(source["path"])
        times["dataset_load_validation_seconds"] = (perf_counter_ns() - start) / 1e9
        start = perf_counter_ns()
        graph, warnings = interbank.build_interbank(*tables)
        times["graph_build_seconds"] = (perf_counter_ns() - start) / 1e9
    elif source_kind == SourceKind.SNAPSHOT:
        graph = read_snapshot(source["path"])
        times["snapshot_read_seconds"] = (perf_counter_ns() - start) / 1e9
        warnings = {"note": "Snapshot input: original table loading/build costs were not measured."}
    elif source_kind == SourceKind.SYNTHETIC:
        graph = generate_synthetic(source["generator"])
        times["synthetic_generation_seconds"] = (perf_counter_ns() - start) / 1e9
        warnings = {"note": "Synthetic observations; no actual banks or financial amounts."}
    elif source_kind == SourceKind.SYNTHETIC_FINANCIAL:
        graph = load_synthetic_banks(source["period"])
        times["synthetic_generation_seconds"] = (perf_counter_ns() - start) / 1e9
        warnings = {
            "note": "SYNTHETIC — NOT CALIBRATED TO BIS; explicit book-equity balance sheets validated."
        }
    else:
        raise ValueError("Unknown benchmark source kind.")
    if fingerprint(graph) != graph.graph.get("graph_sha256"):
        raise ValueError("Input graph fingerprint mismatch.")
    return graph, times, warnings


def identity(graph: nx.DiGraph) -> dict[str, Any]:
    """graph'ın veri seti/sürüm/dönem/hash/kapsam kimliğini döndürür.

    Doğrulanmış graf gerektirir; zorunlu provenans yoksa KeyError yayılır."""
    provenance = graph.graph["provenance"]
    return dict(
        dataset_id=provenance["dataset_id"],
        dataset_version=provenance["source_version"],
        selected_period=graph.graph["period"],
        graph_sha256=graph.graph["graph_sha256"],
        data_kind=provenance["data_kind"],
        node_count=len(graph),
        edge_count=graph.number_of_edges(),
        density=nx.density(graph),
        direction=graph.graph["direction"],
        exposure_unit=graph.graph["exposure_unit"],
        creditor_scope=graph.graph.get("creditor_scope"),
        debtor_scope=graph.graph.get("debtor_scope"),
    )
