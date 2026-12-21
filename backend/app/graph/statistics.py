"""Doğrulanmış yönlü grafın yeniden üretilebilir tanımlayıcı istatistikleri."""

import math
from collections import Counter
from typing import Any

import networkx as nx


def statistics(graph: nx.DiGraph) -> dict[str, Any]:
    """graph'ın sayım, bileşen, derece ve strength dağılımlarını döndürür.

    Girdi, builder/loader tarafından doğrulanmış tek dönemli DiGraph olmalıdır.
    Boş grafın ağırlık özetleri None'dır; gözlenmeyen tutarlar sıfır varsayılmaz.
    Eksik provenans alanında KeyError üst katmana yayılır; graf değiştirilmez.
    """
    values = sorted(attributes["exposure"] for _, _, attributes in graph.edges(data=True))
    weight_count = len(values)
    weights = dict(
        count=weight_count,
        min=min(values) if weight_count else None,
        max=max(values) if weight_count else None,
        mean=math.fsum(values) / weight_count if weight_count else None,
        median=(
            values[weight_count // 2]
            if weight_count % 2
            else (values[weight_count // 2 - 1] + values[weight_count // 2]) / 2
        )
        if weight_count
        else None,
        sorted_values=values,
    )
    weak = sorted(
        [sorted(component) for component in nx.weakly_connected_components(graph)],
        key=lambda component: (-len(component), component),
    )
    strong = sorted(
        [sorted(component) for component in nx.strongly_connected_components(graph)],
        key=lambda component: (-len(component), component),
    )
    per_node = {
        node: dict(
            in_degree=graph.in_degree(node),
            out_degree=graph.out_degree(node),
            in_strength=math.fsum(
                attributes["exposure"] for _, _, attributes in graph.in_edges(node, data=True)
            ),
            out_strength=math.fsum(
                attributes["exposure"] for _, _, attributes in graph.out_edges(node, data=True)
            ),
        )
        for node in sorted(graph)
    }
    return dict(
        node_count=graph.number_of_nodes(),
        edge_count=graph.number_of_edges(),
        density=nx.density(graph),
        self_loop_count=nx.number_of_selfloops(graph),
        in_degree_distribution=dict(
            sorted(Counter(node_metrics["in_degree"] for node_metrics in per_node.values()).items())
        ),
        out_degree_distribution=dict(
            sorted(
                Counter(node_metrics["out_degree"] for node_metrics in per_node.values()).items()
            )
        ),
        weakly_connected_components=dict(count=len(weak), members=weak),
        strongly_connected_components=dict(count=len(strong), members=strong),
        nodes=per_node,
        weight_distribution=weights,
        period=graph.graph["period"],
        exposure_unit=graph.graph["exposure_unit"],
        graph_sha256=graph.graph["graph_sha256"],
        coverage=graph.graph["coverage"],
    )
