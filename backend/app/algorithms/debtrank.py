"""Açıkça sentetik defter özkaynağıyla 2012 tek geçişli DebtRank dinamiği."""

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any, TypedDict

import networkx as nx

from app.algorithms.base import Algorithm, AlgorithmSpec, Computation
from app.core.constants import MAXIMUM_DEBTRANK_NODES
from app.core.enums import DebtRankMode, DistressState
from app.datasets.financial import finite_number, validate_financial_graph

MODEL_ID = "debtrank-single-pass-book-equity"
MODEL_VERSION = "1.0.0"


class DebtRankParameters(TypedDict):
    """Şok senaryosunu veya ayrı tek banka etki sıralamasını tanımlar."""

    mode: DebtRankMode
    initial_shocks: dict[str, float]
    shock_magnitude: float


class Transmission(TypedDict):
    """Borçludan alacaklıya kayıp kanalını özgün exposure yönüyle birlikte taşır."""

    source: str
    target: str
    exposure_source: str
    exposure_target: str
    potential_distress_increment: float


class HistoryStep(TypedDict):
    """Eşzamanlı tek yayılım adımının düğüm durumlarını ve iletimlerini tutar."""

    step: int
    distress: dict[str, float]
    states: dict[str, DistressState]
    transmissions: list[Transmission]


class RiskScenario(TypedDict):
    """Başlangıç şoku ile hesaplanan ek distress etkisini ayrı alanlarda saklar."""

    initial_shocks: dict[str, float]
    affected_nodes: list[str]
    final_distress: dict[str, float]
    economic_value_weights: dict[str, float]
    aggregate_initial_distress: float
    aggregate_distress: float
    debtrank_score: float
    steps: int
    stopping_reason: str
    history: list[HistoryStep]


def propagate(
    graph: nx.DiGraph, shocks: Mapping[str, float], *, keep_history: bool = True
) -> RiskScenario:
    """Önceden doğrulanmış graph ve shocks ile eşzamanlı U→D→I yayılımı hesaplar.

    Parametreler:
        graph: Pozitif özkaynaklı, dengeli sentetik banka grafı.
        shocks: Banka kimliğini [0,1] başlangıç distress oranına eşler.
        keep_history: False ise adım kaydı üretmeden aynı son değerleri hesaplar.
    Döndürür:
        Başlangıç/son distress, ek etki R, etkilenen düğümler ve isteğe bağlı geçmiş.
    Hatalar:
        RuntimeError: Her banka en fazla bir kez iletirken adım sayısı düğüm sayısını aşarsa.

    Bu çekirdeğin önkoşulları DebtRank.resolve/validate_graph_parameters içinde,
    ölçüm sınırından önce doğrulanır; burada yinelenen maliyet eklenmez.
    """
    nodes = sorted(graph)
    distress = {node_id: float(shocks.get(node_id, 0)) for node_id in nodes}
    initial = dict(distress)
    states = {
        node_id: DistressState.DISTRESSED if distress[node_id] > 0 else DistressState.UNDISTRESSED
        for node_id in nodes
    }
    total = math.fsum(
        edge_attributes["exposure"] for _, _, edge_attributes in graph.edges(data=True)
    )
    values = {
        node_id: math.fsum(
            edge_attributes["exposure"]
            for _, _, edge_attributes in graph.out_edges(node_id, data=True)
        )
        / total
        for node_id in nodes
    }
    # Değer ağırlığı düğümün toplam sentetik bankalararası alacak payıdır.
    # Sıfır payda finansal doğrulamada reddedilir; eşit ağırlık uydurulmaz.
    history: list[HistoryStep] = (
        [dict(step=0, distress=dict(distress), states=dict(states), transmissions=[])]
        if keep_history
        else []
    )
    steps = 0
    while any(state == DistressState.DISTRESSED for state in states.values()):
        transmitting = {node_id for node_id in nodes if states[node_id] == DistressState.DISTRESSED}
        contributions: dict[str, list[float]] = {node_id: [] for node_id in nodes}
        transmissions: list[Transmission] = []
        for creditor, debtor, edge in sorted(graph.edges(data=True)):
            if debtor not in transmitting:
                continue
            equity = graph.nodes[creditor]["available_financial_features"]["equity"]
            # Exposure kenarı alacaklı → borçludur; zarar ters yönde alacaklıya gelir.
            # Etki min(1, exposure / alacaklı özkaynağı); toplam distress 1'de kesilir.
            impact = min(1.0, edge["exposure"] / equity)
            amount = impact * distress[debtor]
            if amount > 0:
                contributions[creditor].append(amount)
                if keep_history:
                    transmissions.append(
                        dict(
                            source=debtor,
                            target=creditor,
                            exposure_source=creditor,
                            exposure_target=debtor,
                            potential_distress_increment=amount,
                        )
                    )
        following = {
            node_id: min(1.0, distress[node_id] + math.fsum(contributions[node_id]))
            for node_id in nodes
        }
        states = {
            node_id: (
                DistressState.INACTIVE
                if states[node_id] in (DistressState.DISTRESSED, DistressState.INACTIVE)
                else DistressState.DISTRESSED
                if following[node_id] > 0
                else DistressState.UNDISTRESSED
            )
            for node_id in nodes
        }
        distress = following
        steps += 1
        if keep_history:
            history.append(
                dict(
                    step=steps,
                    distress=dict(distress),
                    states=dict(states),
                    transmissions=transmissions,
                )
            )
        if steps > len(nodes):
            # Pasif banka kayıp alabilir, ancak ikinci kez iletemez; bitiş güvencesi budur.
            raise RuntimeError("Single-pass stopping invariant violated.")
    aggregate_initial_distress = math.fsum(values[node_id] * initial[node_id] for node_id in nodes)
    final = math.fsum(values[node_id] * distress[node_id] for node_id in nodes)
    return dict(
        initial_shocks={
            node_id: magnitude for node_id, magnitude in initial.items() if magnitude > 0
        },
        affected_nodes=[node_id for node_id in nodes if distress[node_id] > initial[node_id]],
        final_distress=distress,
        economic_value_weights=values,
        aggregate_initial_distress=aggregate_initial_distress,
        aggregate_distress=final,
        debtrank_score=max(0.0, final - aggregate_initial_distress),
        steps=steps,
        stopping_reason="no_distressed_nodes",
        history=history,
    )


class DebtRank(Algorithm[DebtRankParameters]):
    """Sentetik banka verisinde doğrulanmış tek geçişli DebtRank varyantını uygular."""

    spec = AlgorithmSpec(
        "debtrank",
        "DebtRank · synthetic single-pass",
        "1.0.0",
        {"mode": DebtRankMode.SCENARIO, "initial_shocks": {}, "shock_magnitude": 1.0},
        "bilateral synthetic bank claims and consistent book-equity balance sheets",
    )

    def resolve(self, parameters: Mapping[str, Any]) -> DebtRankParameters:
        """parameters şoklarını doğrular; eksik/geçersiz tür veya aralıkta ValueError verir."""
        resolved_parameters = super().resolve(parameters)
        try:
            resolved_parameters["mode"] = DebtRankMode(resolved_parameters["mode"])
        except (ValueError, TypeError) as exc:
            raise ValueError("DebtRank mode must be scenario or impact_ranking.") from exc
        if not isinstance(resolved_parameters["initial_shocks"], dict):
            raise ValueError("initial_shocks must map bank IDs to relative equity distress.")
        for node_id, magnitude in resolved_parameters["initial_shocks"].items():
            if not isinstance(node_id, str) or not node_id:
                raise ValueError("Shock IDs must be nonempty strings.")
            if finite_number(magnitude, "shock magnitude") > 1:
                raise ValueError("Shock magnitude must be in [0,1].")
        if finite_number(resolved_parameters["shock_magnitude"], "shock_magnitude") > 1:
            raise ValueError("shock_magnitude must be in [0,1].")
        if (
            resolved_parameters["mode"] == DebtRankMode.IMPACT_RANKING
            and resolved_parameters["initial_shocks"]
        ):
            raise ValueError(
                "impact_ranking uses one seed at a time; initial_shocks must be empty."
            )
        if (
            resolved_parameters["mode"] == DebtRankMode.SCENARIO
            and resolved_parameters["shock_magnitude"] != 1
        ):
            raise ValueError(
                "Scenario magnitudes belong in initial_shocks; shock_magnitude is reserved for impact_ranking."
            )
        return resolved_parameters

    def validate_graph_parameters(self, graph: nx.DiGraph, parameters: DebtRankParameters) -> None:
        """Finansal kapsamı ve şok düğümlerini doğrular; uygun değilse ValueError verir.

        BIS ülkeleri ve UK yeniden yapılandırması doğrulanmış sentetik banka
        bilançosu yerine geçmez. 500 banka sınırı mevcut yerel çalışma sınırıdır.
        """
        validate_financial_graph(graph)
        if set(parameters["initial_shocks"]) - set(graph):
            raise ValueError("Shock node not found in graph.")
        if len(graph) > MAXIMUM_DEBTRANK_NODES:
            raise ValueError("Synthetic DebtRank v1 is limited to 500 banks.")

    def compute(self, graph: nx.DiGraph, parameters: DebtRankParameters) -> Computation:
        """graph üzerinde parameters senaryosunu veya tek tohum etki sıralamasını döndürür.

        Senaryo skoru alınan son distress'tir; impact_ranking skoru ayrı başlangıç
        şokunun ürettiği ek ağırlıklı etkidir. İki hedefin skoru aynı yorumlanmaz.
        """
        scenario_hash = hashlib.sha256(
            json.dumps(
                dict(
                    model_id=MODEL_ID,
                    model_version=MODEL_VERSION,
                    graph_sha256=graph.graph["graph_sha256"],
                    parameters=parameters,
                ),
                sort_keys=True,
            ).encode()
        ).hexdigest()
        metadata: dict[str, Any] = dict(
            model_id=MODEL_ID,
            model_version=MODEL_VERSION,
            scenario_id=scenario_hash[:16],
            implementation="python synchronous single-pass",
            scenario_sha256=scenario_hash,
            model_assumptions=dict(graph.graph["financial_model"]),
            financial_interpretation="synthetic distress propagation; not default probability or payment clearing",
            loss_direction="debtor_to_creditor",
            value_weight_definition="share of fictional interbank assets",
            risk_score_interpretation="final node distress"
            if parameters["mode"] == DebtRankMode.SCENARIO
            else "single-seed additional aggregate distress",
            analysis_objective="scenario_distress"
            if parameters["mode"] == DebtRankMode.SCENARIO
            else "seed_systemic_impact",
            score_scales_comparable_across_algorithms=False,
        )
        if parameters["mode"] == DebtRankMode.SCENARIO:
            scenario = propagate(graph, parameters["initial_shocks"])
            metadata["scenario"] = scenario
            metrics = {
                node_id: dict(
                    initial_distress=parameters["initial_shocks"].get(node_id, 0),
                    additional_distress=scenario["final_distress"][node_id]
                    - parameters["initial_shocks"].get(node_id, 0),
                )
                for node_id in graph
            }
            return Computation(scenario["final_distress"], metrics, metadata)
        scenarios = {
            node_id: propagate(graph, {node_id: parameters["shock_magnitude"]}, keep_history=False)
            for node_id in sorted(graph)
        }
        metadata["seed_scenarios"] = scenarios
        return Computation(
            {node_id: scenario["debtrank_score"] for node_id, scenario in scenarios.items()},
            {
                node_id: dict(
                    aggregate_distress=scenario["aggregate_distress"],
                    initial_aggregate_distress=scenario["aggregate_initial_distress"],
                )
                for node_id, scenario in scenarios.items()
            },
            metadata,
        )
