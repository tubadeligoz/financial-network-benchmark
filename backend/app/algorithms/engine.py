"""Aynı doğrulanmış grafı koruyarak algoritma çalıştıran ortak motor."""

import copy
import hashlib
import json
import math
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import asdict
from importlib.metadata import version
from types import MappingProxyType
from typing import Any, cast

import networkx as nx

from app.algorithms.base import Algorithm, AlgorithmResult
from app.algorithms.betweenness import Betweenness
from app.algorithms.debtrank import DebtRank
from app.algorithms.pagerank import PageRank
from app.algorithms.strength import Strength
from app.core.enums import AlgorithmStatus
from app.graph.builder import graph_payload


def fingerprint(graph: nx.DiGraph) -> str:
    """graph içeriğinin kanonik SHA-256 kimliğini döndürür; grafı değiştirmez.

    Grafın kendi graph_sha256 alanı öz-referans oluşturmaması için hesap dışıdır.
    JSON dışı veya sonlu olmayan veri varsa serileştirme hatası üst katmana yayılır.
    """
    payload = graph_payload(graph)
    payload["metadata"].pop("graph_sha256", None)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _immutable(value: Any) -> Any:
    """value içindeki sözlük/listeleri özyinelemeli olarak salt okunur yapar."""
    if isinstance(value, dict):
        return MappingProxyType({key: _immutable(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_immutable(item) for item in value)
    return value


def readonly_snapshot(graph: nx.DiGraph) -> nx.DiGraph:
    """graph'ın yapı ve nitelikleri değiştirilemeyen, bağımsız kopyasını döndürür.

    Yalnız nx.freeze nitelik sözlüklerini korumaz; bu nedenle nitelikler de
    kilitlenir. Kanonik dolaşım sırası örnekleme ve skorların tekrarını korur.
    """
    snapshot = nx.DiGraph(**copy.deepcopy(graph.graph))
    for node, attrs in sorted(graph.nodes(data=True)):
        snapshot.add_node(node, **copy.deepcopy(attrs))
    for source, target, attrs in sorted(graph.edges(data=True)):
        snapshot.add_edge(source, target, **copy.deepcopy(attrs))
    snapshot.graph = _immutable(snapshot.graph)
    for node in snapshot:
        snapshot._node[node] = _immutable(snapshot._node[node])
    for source, target in snapshot.edges:
        attrs = _immutable(snapshot._succ[source][target])
        snapshot._succ[source][target] = attrs
        snapshot._pred[target][source] = attrs
    return nx.freeze(snapshot)


class AlgorithmEngine:
    """Yöntem kaydı, doğrulama, ölçüm sınırı ve deterministik sonuç sırasını yönetir."""

    def __init__(self) -> None:
        """Mevcut dört yöntemi kaydeder; veri veya deney dosyası oluşturmaz."""
        self._algorithms: dict[str, Algorithm[Any]] = {}
        for algorithm in (Strength(), Betweenness(), PageRank(), DebtRank()):
            self.register(algorithm)

    def register(self, algorithm: Algorithm[Any]) -> None:
        """algorithm yöntemini kaydeder; yinelenen kimlikte ValueError oluşturur."""
        if algorithm.spec.algorithm_id in self._algorithms:
            raise ValueError(f"Algorithm already registered: {algorithm.spec.algorithm_id}")
        self._algorithms[algorithm.spec.algorithm_id] = algorithm

    def catalog(self) -> list[dict[str, Any]]:
        """Kayıtlı yöntemlerin sözleşmelerini kimlik sırasıyla döndürür."""
        return [asdict(algorithm.spec) for _, algorithm in sorted(self._algorithms.items())]

    def resolve_parameters(
        self, algorithm_id: str, parameters: Mapping[str, Any]
    ) -> dict[str, Any]:
        """algorithm_id için parameters değerlerini doğrular; bilinmeyen yöntemde ValueError verir."""
        if algorithm_id not in self._algorithms:
            raise ValueError(f"Unknown algorithm: {algorithm_id}")
        return cast(dict[str, Any], self._algorithms[algorithm_id].resolve(parameters))

    def validate_parameters(
        self, algorithm_id: str, graph: nx.DiGraph, parameters: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Parametreleri ve grafa bağlı koşulları birlikte doğrulayıp ayarları döndürür.

        HTTP katmanı özel _algorithms alanına erişmek yerine bu arayüzü kullanır.
        Eksik finansal alan veya geçersiz örnek sayısında ValueError oluşturur.
        """
        resolved_parameters = self.resolve_parameters(algorithm_id, parameters)
        self._algorithms[algorithm_id].validate_graph_parameters(graph, resolved_parameters)
        return resolved_parameters

    def run(
        self,
        algorithm_id: str,
        graph: nx.DiGraph,
        parameters: dict[str, Any] | None = None,
        *,
        compute_context: Callable[[], AbstractContextManager[Any]] | None = None,
    ) -> AlgorithmResult:
        """Yöntemi salt okunur graph üzerinde çalıştırıp standart sonuç döndürür.

        Parametreler:
            algorithm_id: Kayıtlı yöntemin kimliği; parameters dış JSON ayarlarıdır.
            compute_context: Yalnız compute çağrısını gözlemleyen isteğe bağlı bağlam.
        Döndürür:
            Başarıda bütün düğüm skorları; hatada aşamaya özgü durum ve açıklama.
        Hatalar:
            Parametre/graf/hesaplama hataları sessizce atılmaz; error alanına yazılır.
            Yakınsamayan PageRank için skor yayımlanmayan nonconverged sonucu oluşur.
        """
        algorithm = self._algorithms.get(algorithm_id)
        provenance = graph.graph.get("provenance", {})
        result = AlgorithmResult(
            algorithm_id=algorithm_id,
            algorithm_name=algorithm.spec.name if algorithm else algorithm_id,
            algorithm_version=algorithm.spec.version if algorithm else "unknown",
            dataset_id=provenance.get("dataset_id"),
            dataset_version=provenance.get("source_version"),
            period=graph.graph.get("period"),
            graph_sha256=graph.graph.get("graph_sha256"),
            parameters=parameters if isinstance(parameters, dict) else {},
            status=AlgorithmStatus.PENDING,
            metadata=dict(
                implementation="networkx",
                networkx_version=nx.__version__,
                direction=graph.graph.get("direction"),
                coverage=graph.graph.get("coverage"),
                creditor_scope=graph.graph.get("creditor_scope"),
                debtor_scope=graph.graph.get("debtor_scope"),
                source_file_sha256=provenance.get("input_sha256"),
                data_kind=provenance.get("data_kind"),
                tie_policy="score descending, node_id ascending (lexicographic); ordinal rank",
                score_scales_comparable_across_algorithms=False,
            ),
        )
        result.metadata["scipy_version"] = version("scipy")
        stage = "parameters"
        try:
            if algorithm is None:
                raise ValueError(f"Unknown algorithm: {algorithm_id}")
            if parameters is not None and not isinstance(parameters, dict):
                raise ValueError("parameters must be an object.")
            json.dumps(parameters, allow_nan=False)
            resolved_parameters = algorithm.resolve(parameters or {})
            result.parameters = resolved_parameters
            stage = "graph"
            if not graph.is_directed() or graph.is_multigraph():
                raise ValueError("Only simple directed DiGraph snapshots are supported.")
            if any(not isinstance(node_id, str) or not node_id for node_id in graph):
                raise ValueError("Node IDs must be nonempty strings.")
            if not result.dataset_id or not result.dataset_version or not result.period:
                raise ValueError("Validated dataset provenance and period are required.")
            if graph.graph.get("direction") != "creditor_to_debtor" or not graph.graph.get(
                "exposure_unit"
            ):
                raise ValueError("Exposure unit and creditor_to_debtor direction are required.")
            for _, _, attrs in graph.edges(data=True):
                exposure = attrs.get("exposure")
                if (
                    isinstance(exposure, bool)
                    or not isinstance(exposure, (int, float))
                    or not math.isfinite(exposure)
                    or exposure <= 0
                ):
                    raise ValueError(
                        "Every edge requires a finite positive exposure, including unweighted modes."
                    )
            if fingerprint(graph) != result.graph_sha256:
                raise ValueError("Graph fingerprint mismatch: rebuild the validated snapshot.")
            stage = "parameters"
            algorithm.validate_graph_parameters(graph, resolved_parameters)
            stage = "execution"
            snapshot = readonly_snapshot(graph)
            # Doğrulama, kopyalama ve sıralama compute ölçüm aralığının dışındadır.
            with compute_context() if compute_context else nullcontext():
                computation = algorithm.compute(snapshot, resolved_parameters)
            if set(computation.scores) != set(graph):
                raise ValueError("Algorithm must return a score for every node.")
            if any(not math.isfinite(score) for score in computation.scores.values()) or any(
                not math.isfinite(metric_value)
                for metrics in computation.metrics.values()
                for metric_value in metrics.values()
            ):
                raise ValueError("Algorithm returned nonfinite scores.")
            # Eşit skorda node_id sırası kullanılır; ordinal rank ve Top-N tekrarlanır.
            ordered = sorted(
                computation.scores, key=lambda node_id: (-computation.scores[node_id], node_id)
            )
            result.scores = [
                dict(
                    node_id=node_id,
                    score=float(computation.scores[node_id]),
                    rank=rank,
                    metrics=computation.metrics.get(node_id, {}),
                )
                for rank, node_id in enumerate(ordered, 1)
            ]
            result.metadata.update(computation.metadata)
            result.status = AlgorithmStatus.COMPLETED
        except nx.PowerIterationFailedConvergence:
            result.status = AlgorithmStatus.NONCONVERGED
            result.error = dict(
                code="pagerank_nonconvergence",
                message="Power iteration did not reach tolerance within max_iterations; no scores published.",
            )
        except Exception as exc:
            # Eklenti yöntemi hatası da kaybolmaz; hangi aşamada oluştuğu saklanır.
            result.status = {
                "parameters": AlgorithmStatus.INVALID_PARAMETERS,
                "graph": AlgorithmStatus.INVALID_GRAPH,
            }.get(stage, AlgorithmStatus.FAILED)
            result.error = dict(code=result.status, message=str(exc))
        return result
