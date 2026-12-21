from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import networkx as nx

from app.algorithms.engine import AlgorithmEngine
from app.datasets.io import write_json


def read_snapshot(path: str | Path) -> nx.DiGraph:
    """path JSON anlık görüntüsünden yönlü graf döndürür.

    Hatalar: Yinelenen düğüm/kenar veya bilinmeyen uçta ValueError; okuma ve JSON
    hataları üst katmana yayılır. Graf kimliği motor tarafından ayrıca doğrulanır."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("metadata"), dict):
        raise ValueError("Graph snapshot must be an object with metadata, nodes and edges.")
    if not isinstance(data.get("nodes"), list) or not isinstance(data.get("edges"), list):
        raise ValueError("Graph snapshot nodes and edges must be lists.")
    graph = nx.DiGraph(**data["metadata"])
    for node in data["nodes"]:
        if (
            not isinstance(node, dict)
            or not isinstance(node.get("node_id"), str)
            or not node["node_id"]
            or node["node_id"] in graph
        ):
            raise ValueError("Node IDs must be unique strings.")
        graph.add_node(node["node_id"], **node)
    for edge in data["edges"]:
        if not isinstance(edge, dict) or not all(
            isinstance(edge.get(key), str) and edge[key] for key in ("source", "target")
        ):
            raise ValueError("Every snapshot edge requires nonempty string source and target IDs.")
        source, target = edge["source"], edge["target"]
        if source not in graph or target not in graph or graph.has_edge(source, target):
            raise ValueError("Unknown edge endpoints or duplicate edge in snapshot.")
        graph.add_edge(source, target, **edge)
    return graph


def main(argv: list[str] | None = None) -> int:
    """argv seçenekleriyle snapshot skorlar; başarıda 0, geçersiz girdide 2 döndürür.

    Mevcut çıktı üzerine yazılmaz. Parametre/graf/IO hataları stderr'e açıklanır;
    argparse eksik seçeneklerde SystemExit oluşturabilir."""
    parser = argparse.ArgumentParser(
        description="Score a validated Phase 1 graph snapshot; no benchmarking."
    )
    parser.add_argument("--graph", required=True)
    parser.add_argument(
        "--algorithm", required=True, help="Algorithm ID: strength, betweenness, pagerank"
    )
    parser.add_argument(
        "--parameters-file", help="JSON parameter object; otherwise documented defaults"
    )
    parser.add_argument("--output", required=True, help="New result JSON file")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args(argv)
    output = Path(args.output)
    if output.exists():
        print("Output exists; choose a new result filename.", file=sys.stderr)
        return 2
    try:
        if args.top < 1:
            raise ValueError("top must be positive.")
        graph = read_snapshot(args.graph)
        parameters = (
            json.loads(Path(args.parameters_file).read_text(encoding="utf-8"))
            if args.parameters_file
            else {}
        )
        result = AlgorithmEngine().run(args.algorithm, graph, parameters)
        write_json(output, result.to_dict())
        print(
            json.dumps(
                dict(
                    status=result.status,
                    algorithm=result.algorithm_id,
                    graph_sha256=result.graph_sha256,
                    top=result.top(args.top),
                    error=result.error,
                ),
                ensure_ascii=False,
            )
        )
        return 0 if result.status == "completed" else 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Cannot score snapshot: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
