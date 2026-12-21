"""Birim adım ve açık ters maruziyet uzaklığıyla yönlü betweenness hesaplar."""

import random
from collections.abc import Mapping
from typing import Any, TypedDict

import networkx as nx

from app.algorithms.base import Algorithm, AlgorithmSpec, Computation, boolean, positive_number
from app.core.constants import DEFAULT_DISTANCE_SCALE, DEFAULT_RANDOM_SEED
from app.core.enums import BetweennessMode
from app.graph.weights import inverse_exposure_view


class BetweennessParameters(TypedDict):
    """k örneklenen kaynak sayısıdır; None bütün kaynaklarla exact hesaplama seçer."""

    mode: BetweennessMode
    normalized: bool
    k: int | None
    seed: int
    distance_scale: float


class Betweenness(Algorithm[BetweennessParameters]):
    """Exact veya kaynak örneklemeli approximate betweenness yöntemini uygular."""

    spec = AlgorithmSpec(
        "betweenness",
        "Directed Betweenness Centrality",
        "1.0.0",
        dict(
            mode=BetweennessMode.UNWEIGHTED,
            normalized=True,
            k=None,
            seed=DEFAULT_RANDOM_SEED,
            distance_scale=DEFAULT_DISTANCE_SCALE,
        ),
        "unit hop distance, or explicit distance = distance_scale / exposure",
    )

    def resolve(self, parameters: Mapping[str, Any]) -> BetweennessParameters:
        """parameters içindeki mod, örnek sayısı ve seed'i doğrular; hatada ValueError verir."""
        resolved_parameters = super().resolve(parameters)
        try:
            resolved_parameters["mode"] = BetweennessMode(resolved_parameters["mode"])
        except (ValueError, TypeError) as exc:
            raise ValueError("mode must be unweighted or inverse_exposure.") from exc
        boolean(resolved_parameters["normalized"], "normalized")
        positive_number(resolved_parameters["distance_scale"], "distance_scale")
        if (
            resolved_parameters["mode"] == BetweennessMode.UNWEIGHTED
            and resolved_parameters["distance_scale"] != 1
        ):
            raise ValueError("distance_scale is only meaningful for inverse_exposure mode.")
        sample_size = resolved_parameters["k"]
        if sample_size is not None and (type(sample_size) is not int or sample_size < 1):
            raise ValueError("k must be a positive integer or null for exact computation.")
        if type(resolved_parameters["seed"]) is not int or resolved_parameters["seed"] < 0:
            raise ValueError("seed must be a nonnegative integer.")
        return resolved_parameters

    def validate_graph_parameters(
        self, graph: nx.DiGraph, parameters: BetweennessParameters
    ) -> None:
        """k graf boyutunu aşarsa ValueError verir; yerine koymalı örnekleme yapılmaz."""
        if parameters["k"] is not None and parameters["k"] > len(graph):
            raise ValueError("k cannot exceed the number of nodes.")

    def compute(self, graph: nx.DiGraph, parameters: BetweennessParameters) -> Computation:
        """Doğrulanmış graph ve parameters ile skor ve örneklem provenansını döndürür.

        Exposure kendiliğinden mesafe sayılmaz. Ters dönüşümde sıfır/negatif veya
        taşan uzaklık ValueError oluşturur. Rastgele kaynaklar seed ile tekrarlanır.
        """
        weighted = parameters["mode"] == BetweennessMode.INVERSE_EXPOSURE
        working = inverse_exposure_view(graph, parameters["distance_scale"]) if weighted else graph
        # JSON'daki k ve NetworkX'in k adı korunur; yerel isim örnek sayısını açıklar.
        sample_size = parameters["k"]
        pivots = (
            random.Random(parameters["seed"]).sample(list(graph), sample_size)
            if sample_size is not None
            else None
        )
        scores = nx.betweenness_centrality(
            working,
            weight="distance" if weighted else None,
            normalized=parameters["normalized"],
            endpoints=False,
            k=sample_size,
            seed=parameters["seed"],
        )
        return Computation(
            scores,
            metadata=dict(
                method="exact" if sample_size is None else "approximate_source_sampling",
                sampled_sources=pivots,
                sample_size=sample_size,
                seed=parameters["seed"] if pivots is not None else None,
                endpoints=False,
                distance_transform="c/exposure" if weighted else "unit_hops",
                limitations=["Shortest paths are structural, not observed contagion paths."]
                + (
                    ["Floating point distance ties may affect shortest-path counts."]
                    if weighted
                    else []
                ),
            ),
        )
