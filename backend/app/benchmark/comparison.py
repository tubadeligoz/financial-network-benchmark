"""Sıralama uyumunu karşılaştırır; uyumu tahmin doğruluğu olarak yorumlamaz."""

from __future__ import annotations

import math
import warnings
from collections.abc import Iterable, Mapping
from typing import Any

from scipy.stats import spearmanr


def score_map(result: Mapping[str, Any]) -> dict[str, float]:
    """Tamamlanmış result kaydından düğüm/skor eşlemesi döndürür.

    Hatalar: Tekrarlanan düğüm, sonlu olmayan skor veya başarısız sonuçta ValueError."""
    if result.get("status") != "completed":
        raise ValueError("Only completed rankings can be compared.")
    values = {}
    for row in result["scores"]:
        if row["node_id"] in values or not math.isfinite(row["score"]):
            raise ValueError("Duplicate node or nonfinite score.")
        values[row["node_id"]] = row["score"]
    return values


def compare_rankings(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    top_k: Iterable[int] = (5, 10, 20),
    *,
    temporal: bool = False,
) -> dict[str, Any]:
    """left/right sıralama uyumunu top_k kesimleriyle döndürür; tahmin doğruluğu ölçmez.

    Temporal=False aynı graf/evren ister; True ortak düğüm kesişimini kullanır.
    Sabit skor veya çok büyük K için tanımsız değer None kalır. Uyumsuz hedef,
    yöntem veya geçersiz K durumunda ValueError oluşturur; eksik düğüme sıfır atanmaz."""
    reason = comparison_exclusion(left, right)
    if reason:
        raise ValueError(reason)
    left_scores, right_scores = score_map(left), score_map(right)
    if not temporal and (
        set(left_scores) != set(right_scores) or left["graph_sha256"] != right["graph_sha256"]
    ):
        raise ValueError("Algorithm comparison requires the same graph and node universe.")
    if temporal and (
        left["algorithm_id"] != right["algorithm_id"]
        or left["algorithm_version"] != right["algorithm_version"]
        or left["parameters"] != right["parameters"]
    ):
        raise ValueError("Temporal comparison requires the same algorithm/version/parameters.")
    nodes = sorted(set(left_scores) & set(right_scores))
    constant = (
        len(nodes) < 2
        or len({left_scores[node_id] for node_id in nodes}) <= 1
        or len({right_scores[node_id] for node_id in nodes}) <= 1
    )
    rho = None
    if not constant:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            rho = float(
                spearmanr(
                    [left_scores[node_id] for node_id in nodes],
                    [right_scores[node_id] for node_id in nodes],
                ).statistic
            )
    rows = []
    for top_count in top_k:
        if type(top_count) is not int or top_count < 1:
            raise ValueError("K must be a positive integer.")
        entry: dict[str, Any] = dict(k=top_count, overlap=None, jaccard=None, common_nodes=[])
        if top_count >= len(nodes) or constant:
            entry["undefined_reason"] = (
                "constant_scores_or_too_few_nodes" if constant else "k_not_smaller_than_universe"
            )
        else:
            ordered_left, ordered_right = [
                sorted(nodes, key=lambda node_id: (-score_values[node_id], node_id))
                for score_values in (left_scores, right_scores)
            ]
            left_top_nodes = set(ordered_left[:top_count])
            right_top_nodes = set(ordered_right[:top_count])
            entry.update(
                overlap=len(left_top_nodes & right_top_nodes) / top_count,
                jaccard=len(left_top_nodes & right_top_nodes)
                / len(left_top_nodes | right_top_nodes),
                common_nodes=sorted(left_top_nodes & right_top_nodes),
                left_cutoff_tie=left_scores[ordered_left[top_count - 1]]
                == left_scores[ordered_left[top_count]],
                right_cutoff_tie=right_scores[ordered_right[top_count - 1]]
                == right_scores[ordered_right[top_count]],
            )
        rows.append(entry)
    return dict(
        universe="intersection" if temporal else "identical",
        node_count=len(nodes),
        left_only_nodes=sorted(set(left_scores) - set(right_scores)),
        right_only_nodes=sorted(set(right_scores) - set(left_scores)),
        spearman=rho,
        spearman_undefined_reason="constant_scores_or_too_few_nodes" if constant else None,
        top_k=rows,
        interpretation="ranking agreement, not accuracy; missing nodes never filled with zero",
    )


def comparison_exclusion(left: Mapping[str, Any], right: Mapping[str, Any]) -> str | None:
    """left/right finansal analiz hedefleri uyumsuzsa gerekçe, değilse None döndürür.

    DebtRank distress/etki sonucu merkezilikle aynı bilimsel hedef sayılmaz."""
    if "debtrank" not in (left.get("algorithm_id"), right.get("algorithm_id")):
        return None
    if left.get("algorithm_id") != right.get("algorithm_id"):
        return "Different objectives: financial distress/impact and structural centrality are not comparable."
    if any(
        left.get(field_name) != right.get(field_name)
        for field_name in ("algorithm_version", "parameters")
    ):
        return "DebtRank comparison requires the same model version and shock configuration."
    if left.get("metadata", {}).get("model_id") != right.get("metadata", {}).get("model_id"):
        return "Different financial model definitions."
    return None
