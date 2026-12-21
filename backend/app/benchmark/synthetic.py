"""Mevcut seed ve ağırlık düzenini koruyan açıkça sentetik topoloji üretimi."""

import hashlib
import json
import math
import random
from collections.abc import Mapping
from typing import Any

import networkx as nx

from app.algorithms.engine import fingerprint
from app.core.constants import DEFAULT_RANDOM_SEED, MAXIMUM_SYNTHETIC_EDGES, MAXIMUM_SYNTHETIC_NODES
from app.core.enums import SyntheticModel

# benchmark-methodology.md içindeki mevcut Uniform(1,100), m=4n ve yönleme modeli.
DEFAULT_SYNTHETIC_NODES = 100
DEFAULT_EDGES_PER_NODE = 4
DEFAULT_ATTACHMENT_COUNT = 2
WEIGHT_SEED_OFFSET = 1
REVERSE_EDGE_PROBABILITY = 0.5
MINIMUM_SYNTHETIC_EXPOSURE = 1
MAXIMUM_SYNTHETIC_EXPOSURE = 100


def generate_synthetic(parameters: Mapping[str, Any]) -> nx.Graph:
    """parameters ile deterministik sentetik graf döndürür; gerçek banka verisi üretmez.

    Parametreler: node_count, model, seed, directed, weighted ve modele özgü alanlar.
    Hatalar: Tür, yoğunluk, çelişen alan veya güvenlik sınırı hatasında ValueError.
    Varsayılanlar kalibrasyon sonucu değildir; belgelenen mevcut deney düzenidir.
    """
    if not isinstance(parameters, Mapping):
        raise ValueError("Synthetic generator parameters must be an object.")
    defaults = dict(
        node_count=DEFAULT_SYNTHETIC_NODES,
        model=SyntheticModel.ERDOS_RENYI,
        seed=DEFAULT_RANDOM_SEED,
        directed=True,
        weighted=True,
    )
    resolved_parameters = dict(defaults, **parameters)
    if set(resolved_parameters) - set(defaults) - {"edge_count", "density", "attachment_m"}:
        raise ValueError("Unknown synthetic generator parameter.")
    node_count = resolved_parameters["node_count"]
    if (
        type(node_count) is not int
        or not 1 <= node_count <= MAXIMUM_SYNTHETIC_NODES
        or type(resolved_parameters["seed"]) is not int
        or resolved_parameters["seed"] < 0
    ):
        raise ValueError("node_count must be 1..100000 and seed a nonnegative integer.")
    if (
        type(resolved_parameters["directed"]) is not bool
        or type(resolved_parameters["weighted"]) is not bool
    ):
        raise ValueError("directed and weighted must be boolean.")
    try:
        resolved_parameters["model"] = SyntheticModel(resolved_parameters["model"])
    except (ValueError, TypeError) as exc:
        raise ValueError("model must be erdos_renyi or preferential_attachment.") from exc
    # Topoloji RNG'sinden ayrı akış; mevcut seed+1 sırası korunur.
    rng = random.Random(resolved_parameters["seed"] + WEIGHT_SEED_OFFSET)
    if resolved_parameters["model"] == SyntheticModel.ERDOS_RENYI:
        if "attachment_m" in resolved_parameters or (
            "edge_count" in resolved_parameters and "density" in resolved_parameters
        ):
            raise ValueError("G(n,m) takes edge_count OR density, not attachment_m.")
        maximum = (
            node_count * (node_count - 1)
            if resolved_parameters["directed"]
            else node_count * (node_count - 1) // 2
        )
        if "density" in resolved_parameters:
            density = resolved_parameters["density"]
            if (
                isinstance(density, bool)
                or not isinstance(density, (int, float))
                or not math.isfinite(density)
                or not 0 <= density <= 1
            ):
                raise ValueError("density must be between 0 and 1.")
            edge_count = round(maximum * density)
        else:
            edge_count = resolved_parameters.get(
                "edge_count", min(DEFAULT_EDGES_PER_NODE * node_count, maximum)
            )
        if type(edge_count) is not int or not 0 <= edge_count <= maximum:
            raise ValueError("Invalid edge_count.")
        if edge_count > MAXIMUM_SYNTHETIC_EDGES:
            raise ValueError("Phase 3 generator safety cap: 250000 edges.")
        graph = nx.gnm_random_graph(
            node_count,
            edge_count,
            seed=resolved_parameters["seed"],
            directed=resolved_parameters["directed"],
        )
    elif resolved_parameters["model"] == SyntheticModel.PREFERENTIAL_ATTACHMENT:
        if "edge_count" in resolved_parameters or "density" in resolved_parameters:
            raise ValueError("Preferential attachment uses attachment_m, not edge_count/density.")
        attachment_count = resolved_parameters.get("attachment_m", DEFAULT_ATTACHMENT_COUNT)
        if type(attachment_count) is not int or not 1 <= attachment_count < node_count:
            raise ValueError("Require 1 <= attachment_m < node_count.")
        if attachment_count * (node_count - attachment_count) > MAXIMUM_SYNTHETIC_EDGES:
            raise ValueError("Phase 3 generator safety cap: 250000 edges.")
        base = nx.barabasi_albert_graph(
            node_count, attachment_count, seed=resolved_parameters["seed"]
        )
        graph = nx.DiGraph() if resolved_parameters["directed"] else nx.Graph()
        graph.add_nodes_from(base)
        for source_node, target_node in sorted(base.edges()):
            graph.add_edge(
                *(
                    (target_node, source_node)
                    if resolved_parameters["directed"] and rng.random() < REVERSE_EDGE_PROBABILITY
                    else (source_node, target_node)
                )
            )
    else:
        raise ValueError("model must be erdos_renyi or preferential_attachment.")
    graph = nx.relabel_nodes(graph, {node_index: f"syn-{node_index:08}" for node_index in graph})
    for source_node, target_node in sorted(graph.edges()):
        graph[source_node][target_node].update(
            exposure=rng.uniform(MINIMUM_SYNTHETIC_EXPOSURE, MAXIMUM_SYNTHETIC_EXPOSURE)
            if resolved_parameters["weighted"]
            else 1.0,
            exposure_unit="synthetic units",
            period="synthetic",
            source_metadata=dict(data_kind="synthetic"),
        )
    config_hash = hashlib.sha256(
        json.dumps(resolved_parameters, sort_keys=True).encode()
    ).hexdigest()
    graph.graph.update(
        period="synthetic",
        direction="creditor_to_debtor",
        exposure_unit="synthetic units",
        coverage="synthetic; no real financial observations",
        creditor_scope="synthetic_entities",
        debtor_scope="synthetic_entities",
        provenance=dict(
            dataset_id="synthetic-" + resolved_parameters["model"],
            source_version="generator-v1",
            input_sha256=config_hash,
            data_kind="synthetic",
        ),
        generator=resolved_parameters,
        directed=resolved_parameters["directed"],
        weighted=resolved_parameters["weighted"],
    )
    graph.graph["graph_sha256"] = fingerprint(graph)
    return graph
