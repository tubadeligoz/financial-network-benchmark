"""Yönlü finansal grafın derece ve maruziyet toplamlarını hesaplar."""

import math
from collections.abc import Mapping
from typing import Any, TypedDict

import networkx as nx

from app.algorithms.base import Algorithm, AlgorithmSpec, Computation
from app.core.enums import StrengthMetric


class StrengthParameters(TypedDict):
    """Sıralamaya esas alınacak ölçümü statik olarak sınırlar."""

    sort_by: StrengthMetric


class Strength(Algorithm[StrengthParameters]):
    """Alacaklı → borçlu yönünde in/out derece ve strength ölçümlerini üretir."""

    spec = AlgorithmSpec(
        "strength",
        "Weighted Degree / Strength",
        "1.0.0",
        {"sort_by": StrengthMetric.TOTAL_STRENGTH},
        "positive exposure in a common financial unit",
    )
    fields = tuple(StrengthMetric)

    def resolve(self, parameters: Mapping[str, Any]) -> StrengthParameters:
        """parameters içindeki sort_by seçeneğini doğrular; geçersizse ValueError verir."""
        result = super().resolve(parameters)
        try:
            result["sort_by"] = StrengthMetric(result["sort_by"])
        except (ValueError, TypeError) as exc:
            raise ValueError(
                f"sort_by must be one of {tuple(metric.value for metric in self.fields)}."
            ) from exc
        return result

    def compute(self, graph: nx.DiGraph, parameters: StrengthParameters) -> Computation:
        """Doğrulanmış graph için düğüm skorlarını ve beş yardımcı ölçümü döndürür.

        parameters.sort_by sıralama ölçümünü seçer. Ortak para birimi ve pozitif
        exposure koşulu motorda doğrulanır. Girdi grafı değiştirilmez.
        """
        metrics: dict[str, dict[str, float]] = {}
        for node_id in graph:
            # Alacaklı → borçlu yönünde girişler borçları, çıkışlar alacakları toplar.
            # fsum ve toplama sırası mevcut sayısal sonucu korumak için değişmez.
            incoming = math.fsum(
                attributes["exposure"] for _, _, attributes in graph.in_edges(node_id, data=True)
            )
            outgoing = math.fsum(
                attributes["exposure"] for _, _, attributes in graph.out_edges(node_id, data=True)
            )
            metrics[node_id] = dict(
                in_degree=graph.in_degree(node_id),
                out_degree=graph.out_degree(node_id),
                in_strength=incoming,
                out_strength=outgoing,
                total_strength=incoming + outgoing,
            )
        return Computation(
            {
                node_id: node_metrics[parameters["sort_by"]]
                for node_id, node_metrics in metrics.items()
            },
            metrics,
            dict(
                score_metric=parameters["sort_by"],
                exposure_unit=graph.graph["exposure_unit"],
                score_unit="count"
                if parameters["sort_by"].endswith("degree")
                else graph.graph["exposure_unit"],
            ),
        )
