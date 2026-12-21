"""Maruziyet yönünü koruyarak PageRank hesaplar; skoru risk olasılığı saymaz."""

from collections.abc import Mapping
from typing import Any, TypedDict

import networkx as nx

from app.algorithms.base import Algorithm, AlgorithmSpec, Computation, boolean, positive_number
from app.core.constants import (
    DEFAULT_DAMPING_FACTOR,
    DEFAULT_MAX_ITERATIONS,
    DEFAULT_PAGERANK_TOLERANCE,
)


class PageRankParameters(TypedDict):
    """alpha sönümlemeyi, tolerance toplam L1 farkını, weighted geçiş ağırlığını seçer."""

    alpha: float
    tolerance: float
    max_iterations: int
    weighted: bool


class PageRank(Algorithm[PageRankParameters]):
    """Önemi alacaklıdan borçluya aktaran yönlü PageRank yöntemini uygular."""

    spec = AlgorithmSpec(
        "pagerank",
        "Directed PageRank",
        "1.0.0",
        dict(
            alpha=DEFAULT_DAMPING_FACTOR,
            tolerance=DEFAULT_PAGERANK_TOLERANCE,
            max_iterations=DEFAULT_MAX_ITERATIONS,
            weighted=True,
        ),
        "positive exposure normalized per outgoing row, or unit transition weights",
    )

    def resolve(self, parameters: Mapping[str, Any]) -> PageRankParameters:
        """parameters değerlerini doğrular; katsayı, tolerans veya tür hatasında ValueError verir."""
        resolved_parameters = super().resolve(parameters)
        positive_number(resolved_parameters["alpha"], "alpha")
        if resolved_parameters["alpha"] >= 1:
            raise ValueError("alpha must satisfy 0 < alpha < 1.")
        positive_number(resolved_parameters["tolerance"], "tolerance")
        if resolved_parameters["tolerance"] >= 1:
            raise ValueError("tolerance must be less than 1 (global L1 threshold).")
        if (
            type(resolved_parameters["max_iterations"]) is not int
            or resolved_parameters["max_iterations"] < 1
        ):
            raise ValueError("max_iterations must be a positive integer.")
        boolean(resolved_parameters["weighted"], "weighted")
        return resolved_parameters

    def compute(self, graph: nx.DiGraph, parameters: PageRankParameters) -> Computation:
        """graph ve etkin parameters ile boyutsuz düğüm skorlarını döndürür.

        Hatalar: NetworkX PowerIterationFailedConvergence yakınsamama durumunda
        motora aktarılır; yarım skorlar başarılı sonuç olarak yayımlanmaz.
        """
        # NetworkX düğüm sayısı * tol ile durur. API ise küresel L1 eşiği kullanır;
        # bu bölme kaldırılırsa aynı tolerans farklı büyüklükte başka anlam taşır.
        # weighted bir bool sözleşmesidir; eski JSON biçimi korunur.
        scores = nx.pagerank(
            graph,
            alpha=parameters["alpha"],
            tol=parameters["tolerance"] / max(1, len(graph)),
            max_iter=parameters["max_iterations"],
            weight="exposure" if parameters["weighted"] else None,
        )
        return Computation(
            scores,
            metadata=dict(
                personalization="uniform",
                dangling="uniform",
                tolerance_semantics="global L1 iterate difference",
                networkx_tol=parameters["tolerance"] / max(1, len(graph)),
                score_unit="dimensionless",
                limitations=[
                    "Incoming financial connectivity is not default probability or credit quality."
                ],
            ),
        )
