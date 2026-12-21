"""Sabit UK yeniden yapılandırmasını doğrular; özkaynak uydurmaz, kenarları dengelemez."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any

import networkx as nx

from app.algorithms.engine import fingerprint

DATASET_ID = "uk-interbank-reconstructed"
PERIOD = "2023"
KIND = "reconstructed_interbank"
MANIFEST = Path(__file__).with_name("uk_2023.json")
NODES = "nodes_2023.csv"
EDGES = "network_2023.csv"

# Sabit kaynak sürümünden doğrulanan referanslar; risk modeli parametreleri değildir.
EXPECTED_NODE_COUNT = 80
EXPECTED_EDGE_COUNT = 2209
EXPECTED_TOTAL_EXPOSURE_GBP = 80827542052.90831


def verified_files(folder: str | Path) -> tuple[dict[str, Any], list[bytes]]:
    """folder içindeki iki UK CSV'sini sabit manifest hash'leriyle doğrulayıp döndürür.

    Hash farkında ValueError, okunamayan dosyada OSError yayılır; kaynak revize edilmez."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    files = []
    for name in (NODES, EDGES):
        raw = (Path(folder) / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError(f"{name}: SHA-256 mismatch for the pinned UK reconstruction.")
        files.append(raw)
    return manifest, files


def read_tables(
    folder: str | Path,
) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]]]:
    """folder doğrulanmış CSV'lerini özgün metin alanlarıyla okuyup manifest/nodes/edges döndürür.

    Hash, çözümleme ve okuma hataları üst katmana yayılır; henüz graf kurulmaz."""
    manifest, files = verified_files(folder)
    tables = [list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))) for raw in files]
    return manifest, tables[0], tables[1]


def positive(value: str) -> float:
    """value GBP alanını pozitif sonlu sayıya dönüştürür; geçersizse ValueError verir."""
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("Expected a positive finite GBP amount.")
    return number


def build_interbank(
    manifest: dict[str, Any], nodes: list[dict[str, str]], edges: list[dict[str, str]]
) -> tuple[nx.DiGraph, dict[str, Any]]:
    """manifest/nodes/edges UK 2023 tablolarından graf ve doğrulama raporu döndürür.

    Alacaklı → borçlu yönü ve sabit kaynak toplamı doğrulanır. Bilanço hedefleri
    kenar toplamına zorla eşitlenmez; Total Capital, book equity varsayılmaz.
    Yanlış kimlik, yön, tutar veya beklenen boyutta ValueError oluşur."""
    digest = hashlib.sha256(json.dumps(manifest["files"], sort_keys=True).encode()).hexdigest()
    provenance = dict(**manifest, data_kind="reconstructed", input_sha256=digest)
    graph = nx.DiGraph(
        period=PERIOD,
        provenance=provenance,
        direction="creditor_to_debtor",
        exposure_unit="GBP",
        creditor_scope="UK banks",
        debtor_scope="UK banks",
        coverage="Estimated bilateral GBP claims from a minimum-density reconstruction.",
    )
    for row in nodes:
        bank, name = row["bank"], row["bank_name"]
        if not bank.strip() or not name.strip() or bank in graph or row["year"] != PERIOD:
            raise ValueError("Invalid or duplicate UK bank or wrong period.")
        # Bilanço hedefleri graf toplamından ayrıdır; kaynak stres çıktıları skor sayılmaz.
        graph.add_node(
            bank,
            node_id=bank,
            source_identifier=bank,
            entity_type="bank",
            dataset_id=DATASET_ID,
            period=PERIOD,
            source_metadata={"bank_name": name},
            available_financial_features=dict(
                interbank_asset_target=positive(row["assets"]),
                scaled_liability_target=positive(row["liabilities"]),
                total_capital=positive(row["buffer"]),
                total_liabilities=positive(row["weights"]),
                unit="GBP",
            ),
        )
    for row in edges:
        creditor, debtor = row["creditor_bank"], row["borrower_bank"]
        if (
            row["year"] != PERIOD
            or creditor not in graph
            or debtor not in graph
            or creditor == debtor
            or graph.has_edge(creditor, debtor)
            or row["exposure_direction"] != f"{creditor} -> {debtor}"
            or row["risk_direction"] != f"{debtor} -> {creditor}"
            or graph.nodes[creditor]["source_metadata"]["bank_name"] != row["creditor_bank_name"]
            or graph.nodes[debtor]["source_metadata"]["bank_name"] != row["borrower_bank_name"]
        ):
            raise ValueError(
                f"Invalid UK bank reference, direction or duplicate edge: {creditor} -> {debtor}"
            )
        graph.add_edge(
            creditor, debtor, exposure=positive(row["exposure"]), exposure_unit="GBP", period=PERIOD
        )

    values = [attributes["exposure"] for _, _, attributes in graph.edges(data=True)]
    total = math.fsum(values)
    if (
        len(graph) != EXPECTED_NODE_COUNT
        or len(values) != EXPECTED_EDGE_COUNT
        or not math.isclose(total, EXPECTED_TOTAL_EXPOSURE_GBP)
    ):
        raise ValueError("Unexpected UK 2023 graph size or total.")
    report = dict(
        valid=True,
        provenance=provenance,
        node_count=len(graph),
        edge_count=len(values),
        exposure_gbp=total,
        sub_penny_edges=sum(exposure < 0.01 for exposure in values),
        issues=[],
    )
    for key in ("interbank_asset_target", "scaled_liability_target"):
        target = math.fsum(
            attributes["available_financial_features"][key]
            for _, attributes in graph.nodes(data=True)
        )
        report[key] = dict(
            gbp=target, gap_gbp=target - total, gap_fraction=(target - total) / target
        )
        if not math.isclose(target, total):
            report["issues"].append(
                f"{key} exceeds reconstructed total by GBP {target - total:,.2f}. No adjustment applied."
            )
    graph.graph["graph_sha256"] = fingerprint(graph)
    return graph, report
