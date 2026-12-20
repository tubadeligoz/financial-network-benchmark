"""Pinned UK minimum-density reconstruction. Never infer book equity or rebalance edges."""

import csv
import hashlib
import io
import json
import math
from pathlib import Path

import networkx as nx

from app.algorithms.engine import fingerprint

DATASET_ID = "uk-interbank-reconstructed"
PERIOD = "2023"
KIND = "reconstructed_interbank"
MANIFEST = Path(__file__).with_name("uk_2023.json")
NODES = "nodes_2023.csv"
EDGES = "network_2023.csv"


def verified_files(folder):
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    files = []
    for name in (NODES, EDGES):
        raw = (Path(folder) / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError(f"{name}: SHA-256 mismatch for the pinned UK reconstruction.")
        files.append(raw)
    return manifest, files


def read_tables(folder):
    manifest, files = verified_files(folder)
    tables = [list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))) for raw in files]
    return manifest, *tables


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("Expected a positive finite GBP amount.")
    return number


def build_interbank(manifest, nodes, edges):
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
        # Targets are separate from realized graph sums. Source stress outputs are not scores.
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
        u, v = row["creditor_bank"], row["borrower_bank"]
        if (
            row["year"] != PERIOD
            or u not in graph
            or v not in graph
            or u == v
            or graph.has_edge(u, v)
            or row["exposure_direction"] != f"{u} -> {v}"
            or row["risk_direction"] != f"{v} -> {u}"
            or graph.nodes[u]["source_metadata"]["bank_name"] != row["creditor_bank_name"]
            or graph.nodes[v]["source_metadata"]["bank_name"] != row["borrower_bank_name"]
        ):
            raise ValueError(f"Invalid UK bank reference, direction or duplicate edge: {u} -> {v}")
        graph.add_edge(u, v, exposure=positive(row["exposure"]), exposure_unit="GBP", period=PERIOD)

    values = [a["exposure"] for _, _, a in graph.edges(data=True)]
    total = math.fsum(values)
    if len(graph) != 80 or len(values) != 2209 or not math.isclose(total, 80827542052.90831):
        raise ValueError("Unexpected UK 2023 graph size or total.")
    report = dict(
        valid=True,
        provenance=provenance,
        node_count=len(graph),
        edge_count=len(values),
        exposure_gbp=total,
        sub_penny_edges=sum(x < 0.01 for x in values),
        issues=[],
    )
    for key in ("interbank_asset_target", "scaled_liability_target"):
        target = math.fsum(
            a["available_financial_features"][key] for _, a in graph.nodes(data=True)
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
