"""BIS projeksiyonunun kayıtlarını doğrular ve kanonik exposure grafı kurar."""

import hashlib
import json
import math
from typing import Any

import networkx as nx

from app.core.models import DataError, Dataset, Report


def validate_references(dataset: Dataset) -> Report:
    """dataset kimliklerini, referanslarını, dönemini ve pozitif tutarlarını raporlar.

    Döndürür: Aynı Report nesnesi; hatalı kayıtlar dataset içinden silinmez.
    Eksik alan ve bool ağırlık gibi girdiler ham KeyError yerine rapora yazılır.
    """
    report = dataset.report
    ids = []
    for node_record in dataset.nodes:
        node_id = node_record.get("node_id")
        if not isinstance(node_id, str) or not node_id:
            report.add("error", "invalid_node_id", "Every node requires a nonempty string node_id.")
        else:
            ids.append(node_id)
    if len(ids) != len(set(ids)):
        report.add("error", "duplicate_node", "Node IDs must be unique.")
    known = set(ids)
    seen = set()
    for edge in dataset.edges:
        pair = edge.get("source"), edge.get("target")
        valid_endpoints = all(isinstance(node_id, str) and node_id for node_id in pair)
        if not valid_endpoints:
            report.add(
                "error",
                "invalid_endpoint",
                "Every edge requires nonempty string source and target IDs.",
            )
        elif any(node not in known for node in pair):
            report.add("error", "missing_reference", f"Unknown endpoint: {pair}")
        if valid_endpoints:
            if pair in seen:
                report.add("error", "duplicate_edge", f"Duplicate edge: {pair}")
            seen.add(pair)
        if edge.get("period") != dataset.period:
            report.add("error", "period_mismatch", "Mixed edge periods.")
        weight = edge.get("exposure")
        try:
            valid_weight = (
                not isinstance(weight, bool)
                and isinstance(weight, (int, float))
                and math.isfinite(weight)
                and weight > 0
            )
        except OverflowError:
            valid_weight = False
        if not valid_weight:
            report.add("error", "invalid_exposure", "Graph requires finite positive exposures.")
    for node in dataset.nodes:
        if node.get("period") != dataset.period:
            report.add("error", "period_mismatch", "Mixed node periods.")
    return report


def graph_payload(graph: nx.DiGraph) -> dict[str, Any]:
    """graph niteliklerini koruyan, düğüm/kenar sırası kanonik sözlük döndürür.

    Kaynak alanları silinmez. Sıralama hash'in ekleme sırasından bağımsız olmasını sağlar.
    """
    return dict(
        metadata=dict(graph.graph),
        nodes=[
            dict(
                node_id=node_id,
                **{
                    field_name: field_value
                    for field_name, field_value in attrs.items()
                    if field_name != "node_id"
                },
            )
            for node_id, attrs in sorted(graph.nodes(data=True))
        ],
        edges=[
            dict(
                source=source_node,
                target=target_node,
                **{
                    field_name: field_value
                    for field_name, field_value in attrs.items()
                    if field_name not in ("source", "target")
                },
            )
            for source_node, target_node, attrs in sorted(graph.edges(data=True))
        ],
    )


def build_graph(dataset: Dataset) -> nx.DiGraph:
    """Doğrulanmış BIS dataset kaydından alacaklı → borçlu DiGraph döndürür.

    Hatalar: Report geçerli değilse DataError; graf oluşturulmaz. Bu builder'ın
    birimi million USD'dir; banka/sentetik kaynaklar kendi adaptörünü kullanır.
    """
    if not validate_references(dataset).valid:
        raise DataError("Validation failed; inspect validation report. Graph not created.")
    graph = nx.DiGraph(
        period=dataset.period,
        provenance=dataset.report.provenance,
        selection=dataset.report.selection,
        direction="creditor_to_debtor",
        exposure_unit="million USD",
        relationship="cross_border_loans_and_deposits",
        creditor_scope="resident_reporting_banks",
        debtor_scope="all_sectors",
        node_scope="country_or_territory; asymmetric institutional coverage",
        coverage="partial_observed_network; absent pairs are unknown",
    )
    for node in sorted(dataset.nodes, key=lambda node_record: node_record["node_id"]):
        graph.add_node(node["node_id"], **node)
    for edge in sorted(
        dataset.edges, key=lambda edge_record: (edge_record["source"], edge_record["target"])
    ):
        graph.add_edge(edge["source"], edge["target"], **edge)
    # Kaynak dosya hash'i, seçim politikaları ve özgün satırlar graf kimliğine katılır.
    encoded = json.dumps(graph_payload(graph), sort_keys=True, allow_nan=False).encode()
    graph.graph["graph_sha256"] = hashlib.sha256(encoded).hexdigest()
    return graph
