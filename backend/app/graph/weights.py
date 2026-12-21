"""Kaynak exposure alanını koruyan ayrı türetilmiş ağırlık katmanı."""

import math
from typing import Any, Protocol

import networkx as nx

from app.core.constants import DEFAULT_DISTANCE_SCALE


class WeightView(Protocol):
    """Kaynak exposure üzerine yazmayan saf ağırlık dönüşümü sözleşmesi.

    Mesafe ve kapasite farklı kavramlardır; exposure kendiliğinden ikisine de eşitlenmez.
    """

    name: str

    def derive(self, exposure: float, source_metadata: dict[str, Any]) -> float:
        """exposure ve source_metadata ile yeni ağırlık döndürür; hata dönüşüme bağlıdır."""
        ...


def inverse_exposure_view(graph: nx.DiGraph, scale: float = DEFAULT_DISTANCE_SCALE) -> nx.DiGraph:
    """graph için d=c/exposure uzaklık grafını ayrı ve salt okunur olarak döndürür.

    scale matematiksel c katsayısıdır; büyük exposure daha kısa yapısal uzaklık verir.
    Bu, gözlemlenmiş yayılım mesafesi değildir. Pozitif/sonlu olmayan değer veya
    sayısal taşmada ValueError oluşur; orijinal kenar nitelikleri değiştirilmez.
    """
    if (
        isinstance(scale, bool)
        or not isinstance(scale, (int, float))
        or not math.isfinite(scale)
        or scale <= 0
    ):
        raise ValueError("Distance scale must be finite and positive.")
    view = nx.DiGraph()
    view.add_nodes_from(sorted(graph))
    for source, target, attrs in sorted(graph.edges(data=True)):
        value = attrs.get("exposure")
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError("Inverse exposure requires finite positive weights.")
        distance = scale / value
        if not math.isfinite(distance) or distance <= 0:
            raise ValueError("Inverse exposure distance underflows or overflows.")
        view.add_edge(source, target, distance=distance)
    return nx.freeze(view)
