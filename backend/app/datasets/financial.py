"""BIS alanı uydurmadan ayrı, açıkça kurgusal banka bilançolarını doğrular."""

import hashlib
import json
import math
from pathlib import Path

import networkx as nx

from app.core.constants import BALANCE_SHEET_ABSOLUTE_TOLERANCE, BALANCE_SHEET_RELATIVE_TOLERANCE
from app.graph.builder import graph_payload

FIXTURE = Path(__file__).with_name("synthetic_banks.json")
DATASET_ID = "synthetic-bank-stress"


def finite_number(value: object, name: str, *, positive: bool = False) -> float:
    """value alanını sonlu tutar olarak döndürür; geçersiz name alanında ValueError verir.

    positive=True özkaynak/exposure için sıfırı da reddeder; diğer tutarlar sıfır olabilir.
    """
    message = f"{name} must be finite and {'positive' if positive else 'nonnegative'}."
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(message)
    try:
        if not math.isfinite(value) or (value <= 0 if positive else value < 0):
            raise ValueError(message)
    except OverflowError as exc:
        raise ValueError(message) from exc
    return float(value)


def validate_financial_graph(graph: nx.DiGraph) -> None:
    """graph sentetik banka kapsamını, birimleri ve bilanço eşitliğini doğrular.

    Hatalar: Yanlış yön, eksik/pozitif olmayan özkaynak, dengesiz bilanço veya
    sıfır ekonomik değer paydasında ValueError. Finansal eksik alanlar türetilmez.
    """
    if (
        graph.graph.get("provenance", {}).get("data_kind") != "synthetic"
        or any(
            edge_attributes.get("entity_type") != "synthetic_bank"
            for _, edge_attributes in graph.nodes(data=True)
        )
        or graph.graph.get("creditor_scope") != "synthetic_banks"
        or graph.graph.get("debtor_scope") != "synthetic_banks"
    ):
        raise ValueError(
            "incompatible_entity_scope: DebtRank is restricted to explicitly synthetic bank networks; BIS countries/all sectors are not banks."
        )
    if not graph or not graph.is_directed() or graph.is_multigraph():
        raise ValueError("A nonempty simple directed synthetic bank graph is required.")
    if graph.graph.get("direction") != "creditor_to_debtor":
        raise ValueError("Financial exposure direction must be creditor_to_debtor.")
    model = graph.graph.get("financial_model", {})
    if not model.get("capital_definition") or not model.get("calibration"):
        raise ValueError(
            "missing_financial_inputs: explicit capital definition and model assumptions required."
        )
    unit = graph.graph.get("exposure_unit")
    if not isinstance(unit, str) or not unit:
        raise ValueError("A nonempty common exposure unit is required for financial analysis.")
    for creditor, debtor, edge in graph.edges(data=True):
        finite_number(edge.get("exposure"), "exposure", positive=True)
        if (
            creditor == debtor
            or edge.get("exposure_unit") != unit
            or edge.get("period") != graph.graph["period"]
        ):
            raise ValueError(
                "Self-loops, mixed periods or inconsistent exposure units are not supported."
            )
    for node, attrs in graph.nodes(data=True):
        financial_features = attrs.get("available_financial_features", {})
        equity = finite_number(financial_features.get("equity"), f"{node}.equity", positive=True)
        assets = finite_number(financial_features.get("external_assets"), f"{node}.external_assets")
        liabilities = finite_number(
            financial_features.get("external_liabilities"), f"{node}.external_liabilities"
        )
        if financial_features.get("unit") != unit or attrs.get("period") != graph.graph["period"]:
            raise ValueError("Financial units and periods must match the exposure snapshot.")
        total_assets = assets + math.fsum(
            edge_attributes["exposure"]
            for _, _, edge_attributes in graph.out_edges(node, data=True)
        )
        total_liabilities = liabilities + math.fsum(
            edge_attributes["exposure"] for _, _, edge_attributes in graph.in_edges(node, data=True)
        )
        # Alacaklar varlığa, borçlar yükümlülüğe katılır; fark defter özkaynağıdır.
        if not math.isclose(
            total_assets - total_liabilities,
            equity,
            rel_tol=BALANCE_SHEET_RELATIVE_TOLERANCE,
            abs_tol=BALANCE_SHEET_ABSOLUTE_TOLERANCE,
        ):
            raise ValueError(
                f"{node}: inconsistent balance sheet; assets - liabilities must equal book equity."
            )
    if (
        math.fsum(edge_attributes["exposure"] for _, _, edge_attributes in graph.edges(data=True))
        <= 0
    ):
        raise ValueError("Economic-value denominator is zero; no uniform weights are imputed.")


def load_synthetic_banks(period: str) -> nx.DiGraph:
    """period etiketli kurgusal banka grafını dosya provenansıyla döndürür.

    Hatalar: Bilinmeyen dönem, yinelenen banka/kenar veya bilanço hatasında ValueError;
    kaynak okunamıyorsa OSError yayılır. Etiketler gerçek tarihsel dönem sayılmaz.
    """
    raw = FIXTURE.read_bytes()
    source = json.loads(raw)
    if period not in source["periods"]:
        raise ValueError("Unknown synthetic bank period.")
    record = source["periods"][period]
    graph = nx.DiGraph(
        period=period,
        direction="creditor_to_debtor",
        exposure_unit=source["unit"],
        creditor_scope="synthetic_banks",
        debtor_scope="synthetic_banks",
        coverage=source["assumptions"]["coverage"],
        financial_model=source["assumptions"],
        provenance=dict(
            dataset_id=source["dataset_id"],
            source_version=source["version"],
            data_kind="synthetic",
            input_sha256=hashlib.sha256(raw).hexdigest(),
            source_url="urn:fnb:synthetic-bank-stress",
        ),
    )
    for bank in record["banks"]:
        node = bank["id"]
        if node in graph:
            raise ValueError("Duplicate bank identifier.")
        graph.add_node(
            node,
            node_id=node,
            source_identifier=node,
            entity_type="synthetic_bank",
            dataset_id=source["dataset_id"],
            period=period,
            available_financial_features={
                field_name: field_value
                for field_name, field_value in bank.items()
                if field_name != "id"
            }
            | {"unit": source["unit"]},
            source_metadata={"label": source["label"]},
        )
    for creditor, debtor, amount in record["exposures"]:
        if creditor not in graph or debtor not in graph or graph.has_edge(creditor, debtor):
            raise ValueError("Invalid or duplicate exposure reference.")
        graph.add_edge(
            creditor,
            debtor,
            exposure=amount,
            exposure_unit=source["unit"],
            period=period,
            source_metadata={"data_kind": "synthetic", "label": source["label"]},
        )
    validate_financial_graph(graph)
    graph.graph["graph_sha256"] = hashlib.sha256(
        json.dumps(graph_payload(graph), sort_keys=True, allow_nan=False).encode()
    ).hexdigest()
    return graph
