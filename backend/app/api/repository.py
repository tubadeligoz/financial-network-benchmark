"""İstemciye yalnız kayıtlı yerel kaynakları ve opak deney kimliklerini sunar."""

from __future__ import annotations

import copy
import hashlib
import logging
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

import networkx as nx

from app.benchmark.source import identity, load_source
from app.core.enums import AlgorithmStatus, BetweennessMode, SourceKind, StrengthMetric
from app.datasets import interbank
from app.datasets.financial import DATASET_ID, FIXTURE
from app.datasets.io import read_json_file
from app.graph.statistics import statistics

logger = logging.getLogger(__name__)


def read_json(path: str | Path) -> Any:
    """path yerel JSON'unu döndürür; isteğe bağlı kayıt okunamıyorsa None döner.

    Kalıcı bozuk/erişilemeyen kayıt loglanır; eksik dosya geçerli sonuç gibi üretilmez."""
    try:
        return read_json_file(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        logger.warning("Cannot read optional local JSON artifact %s: %s", path, exc)
        return None


class Repository:
    """Kayıtlı yerel kaynakları ve sınırlı graf/sonuç önbelleklerini yönetir."""

    def __init__(self, root: str | Path) -> None:
        """root kaynak kataloğunu mevcut dosya ve dönem alanlarından kurar.

        Dosya adına bakarak dönem veya kaynak finansal alanı tahmin edilmez."""
        self.root = Path(root).resolve()
        self.web = self.root / "data/processed/web"
        self.sources: dict[str, dict[str, dict[str, Any]]] = {}
        self.cache: OrderedDict[
            tuple[str, str], tuple[nx.DiGraph, dict[str, Any], dict[str, Any]]
        ] = OrderedDict()
        self._catalog: list[dict[str, Any]] | None = None
        self._artifact_cache: OrderedDict[Path, tuple[tuple[int, int], Any]] = OrderedDict()
        self._source_signatures: dict[tuple[str, str], tuple[tuple[str, int, int], ...]] = {}
        self._hash_keys: dict[str, str] = {}
        self.lock = threading.RLock()
        periods = read_json(FIXTURE)["periods"]
        self.sources[DATASET_ID] = {
            period: dict(kind=SourceKind.SYNTHETIC_FINANCIAL.value, period=period)
            for period in periods
        }
        for folder in sorted((self.root / "data/raw").glob("bis-all-sectors-*")):
            manifest = read_json(folder / "manifest.json")
            if (
                not manifest
                or manifest.get("dataset_id") != "bis-lbs"
                or not (folder / "observations.csv").exists()
            ):
                continue
            # Dönem dosya adından tahmin edilmez; gerçek TIME_PERIOD alanından okunur.
            import csv

            with (folder / "observations.csv").open(encoding="utf-8-sig") as stream:
                row = next(csv.DictReader(stream), {})
            period = row.get("TIME_PERIOD")
            if period:
                self.sources.setdefault("bis-lbs", {})[period] = dict(
                    kind=SourceKind.BIS.value,
                    input=str(folder / "observations.csv"),
                    manifest=str(folder / "manifest.json"),
                    period=period,
                    missing_policy="exclude",
                )
        demo = self.root / "data/demo"
        if (demo / "observations.csv").exists() and (demo / "manifest.json").exists():
            self.sources["synthetic-demo"] = {
                "2025-Q4": dict(
                    kind=SourceKind.BIS.value,
                    input=str(demo / "observations.csv"),
                    manifest=str(demo / "manifest.json"),
                    period="2025-Q4",
                )
            }
        uk_folder = self.root / "data/raw" / interbank.DATASET_ID / interbank.PERIOD
        if all((uk_folder / name).is_file() for name in (interbank.NODES, interbank.EDGES)):
            self.sources[interbank.DATASET_ID] = {
                interbank.PERIOD: dict(
                    kind=interbank.KIND, period=interbank.PERIOD, path=str(uk_folder)
                )
            }
        seen = set()
        for folder in (
            sorted((self.root / "experiments").iterdir())
            if (self.root / "experiments").exists()
            else []
        ):
            config = read_json(folder / "configuration.json")
            if not config or config.get("source", {}).get("kind") != SourceKind.SYNTHETIC.value:
                continue
            fingerprint = config.get("expected_graph", {}).get("graph_sha256")
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            self.sources[folder.name] = {"synthetic": config["source"]}

    def source(self, dataset: str, period: str) -> dict[str, Any]:
        """dataset/period kaynak ayarını döndürür; kayıt yoksa KeyError oluşturur."""
        try:
            return self.sources[dataset][period]
        except KeyError:
            raise KeyError("Dataset or period is not registered in this local workspace.")

    def check_source(self, dataset: str, period: str) -> None:
        """dataset/period kaynak değişimini kontrol eder; eksik/değişmiş girdide ValueError verir.

        Önbellekteki eski graf yeni kaynak dosyası için geçerli kabul edilmez."""
        source = self.source(dataset, period)
        with self.lock:
            paths = (
                [source["input"], source["manifest"]]
                if source["kind"] == SourceKind.BIS.value
                else [
                    interbank.MANIFEST,
                    Path(source["path"]) / interbank.NODES,
                    Path(source["path"]) / interbank.EDGES,
                ]
                if source["kind"] == interbank.KIND
                else [source["path"]]
                if source["kind"] == SourceKind.SNAPSHOT.value
                else [FIXTURE]
                if source["kind"] == SourceKind.SYNTHETIC_FINANCIAL.value
                else []
            )
            try:
                signature = tuple(
                    (
                        str(artifact_path),
                        Path(artifact_path).stat().st_mtime_ns,
                        Path(artifact_path).stat().st_size,
                    )
                    for artifact_path in paths
                )
            except OSError as exc:
                raise ValueError(
                    "Registered source is unavailable; restore files and restart the API."
                ) from exc
            key = (dataset, period)
            previous = self._source_signatures.setdefault(key, signature)
            if signature != previous:
                raise ValueError(
                    "Registered source changed; restart the API before using this dataset."
                )
            # Başarılı stat, okuma iznini veya içeriğin değişmediğini tek başına kanıtlamaz.
            if source["kind"] == interbank.KIND and (
                key in self.cache or self._catalog is not None
            ):
                try:
                    interbank.verified_files(source["path"])
                except OSError as exc:
                    raise ValueError(
                        "UK source unreadable; restore files and restart the API."
                    ) from exc

    def get(self, dataset: str, period: str) -> tuple[nx.DiGraph, dict[str, Any], dict[str, Any]]:
        """dataset/period için doğrulanmış graf, istatistik ve rapor üçlüsünü döndürür.

        Kaynak hataları yayılır; kilit ve LRU sınırı paralel erişimde tutarlılığı korur."""
        source = self.source(dataset, period)
        with self.lock:
            self.check_source(dataset, period)
            if (dataset, period) not in self.cache:
                graph, pipeline, validation = load_source(source)
                stats = statistics(graph)
                self.cache[dataset, period] = (graph, stats, validation)
                self._hash_keys[graph.graph["graph_sha256"]] = dataset
                # Bellek kullanımını sınırlamak için en eski kullanılan graf çıkarılır.
                while len(self.cache) > 3:
                    self.cache.popitem(last=False)
            self.cache.move_to_end((dataset, period))
            return self.cache[dataset, period]

    def datasets(self) -> list[dict[str, Any]]:
        """Kaynak listesinin bağımsız kopyasını kilit altında döndürür."""
        with self.lock:
            return self._datasets()

    def _datasets(self) -> list[dict[str, Any]]:
        """Kaynak kataloğunu doğrulayarak döndürür; isteğe bağlı UK hatasını kaydına yazar.

        UK kaydı bozuksa diğer veri kaynakları gizlenmez; eski UK grafı sunulmaz."""
        if self._catalog is not None:
            entries = copy.deepcopy(self._catalog)
            for entry in entries:
                dataset = entry["id"]
                # Önbellekten çıkan büyük grafı tekrar kurmadan kaynak imzalarını kontrol eder.
                for observation in entry["periods"]:
                    period = observation["period"]
                    try:
                        self.check_source(dataset, period)
                    except ValueError as exc:
                        if dataset != interbank.DATASET_ID:
                            raise
                        # Yalnız UK 2023 isteğe bağlıdır; eski graf metadatası güncel gibi sunulmaz.
                        entry.update(data_kind="unavailable", version="unavailable")
                        observation.clear()
                        observation.update(
                            period=period, validation_status="failed", error=str(exc)
                        )
            return entries
        entries = []
        for dataset, periods in self.sources.items():
            observations = []
            for period in sorted(periods):
                try:
                    validated_graph, graph_statistics, validation_report = self.get(dataset, period)
                    observations.append(
                        dict(
                            period=period,
                            **identity(validated_graph),
                            validation_status="warnings"
                            if validation_report.get("issues")
                            else "valid",
                            warning_count=len(validation_report.get("issues", [])),
                        )
                    )
                except (ValueError, OSError) as exc:
                    observations.append(
                        dict(period=period, validation_status="failed", error=str(exc))
                    )
            good = next(
                (observation for observation in observations if "dataset_id" in observation), {}
            )
            entries.append(
                dict(
                    id=dataset,
                    name="UK Interbank Network · Reconstructed"
                    if dataset == interbank.DATASET_ID
                    else "BIS Locational Banking Statistics"
                    if dataset == "bis-lbs"
                    else ("Synthetic demo · 3 nodes" if dataset == "synthetic-demo" else dataset),
                    source="HEIDIcell · BvD balance sheets · Minimum density"
                    if dataset == interbank.DATASET_ID
                    else "BIS"
                    if good.get("data_kind") == "observed_aggregate"
                    else "Explicitly synthetic fixture / generator",
                    data_kind=good.get("data_kind", "unavailable"),
                    periods=observations,
                    version=good.get("dataset_version", "unavailable"),
                )
            )
        self._catalog = entries
        return copy.deepcopy(entries)

    def artifact(self, path: str | Path) -> Any:
        """path tamamlanmış JSON kaydını boyut/LRU sınırıyla önbelleğe alıp döndürür.

        Değişen dosya stat bilgisi önbelleği geçersiz kılar; okunamıyorsa None döner."""
        path = Path(path)
        try:
            stat = path.stat()
        except OSError:
            return None
        # Büyük kayıtlar ve en eski kayıtlar önbellekte tutulmaz.
        if stat.st_size > 512 * 1024:
            return read_json(path)
        signature = (stat.st_mtime_ns, stat.st_size)
        with self.lock:
            cached = self._artifact_cache.get(path)
            if cached and cached[0] == signature:
                self._artifact_cache.move_to_end(path)
                return cached[1]
            value = read_json(path)
            if value is None:
                return None
            self._artifact_cache[path] = (signature, value)
            while len(self._artifact_cache) > 64:
                self._artifact_cache.popitem(last=False)
            return value

    def experiments(self) -> list[dict[str, Any]]:
        """Yerel summary dosyalarını opak kimlik ve değişiklik sırasıyla döndürür."""
        records = []
        for path in (self.root / "experiments").glob("*/runs/*/summary.json"):
            summary = self.artifact(path)
            if not summary:
                continue
            opaque = hashlib.sha256(str(path.parent.relative_to(self.root)).encode()).hexdigest()[
                :20
            ]
            records.append(
                dict(id=opaque, path=path.parent, summary=summary, modified=path.stat().st_mtime)
            )
        return sorted(records, key=lambda record: record["modified"], reverse=True)

    def experiment(self, experiment_id: str) -> dict[str, Any]:
        """experiment_id kaydını döndürür; bilinmeyen kimlikte KeyError oluşturur."""
        item = next(
            (record for record in self.experiments() if record["id"] == experiment_id), None
        )
        if not item:
            raise KeyError("Experiment not found.")
        return item

    def results(self, experiment_id: str, limit: int = 20) -> dict[str, Any]:
        """experiment_id sıralamalarını ilk limit düğüm ve tam kapsam bilgisiyle döndürür."""
        item = self.experiment(experiment_id)
        rankings = {}
        for file in (item["path"] / "rankings").glob("*.json"):
            result = self.artifact(file)
            if not result:
                continue
            rankings[file.stem] = dict(
                result,
                scores=result["scores"][:limit],
                node_count=len(result["scores"]),
                constant_scores=len({row["score"] for row in result["scores"]}) <= 1,
            )
        return dict(
            id=experiment_id,
            summary=item["summary"],
            rankings=rankings,
            comparisons=read_json(item["path"] / "comparisons.json") or [],
            environment=read_json(item["path"] / "environment.json"),
            dataset_key=self.key_for_hash(item["summary"]["graph"]["graph_sha256"]),
        )

    def key_for_hash(self, fingerprint: str) -> str | None:
        """fingerprint ile kayıtlı veri seti anahtarını, eşleşme yoksa None döndürür."""
        if fingerprint not in self._hash_keys:
            self.datasets()
        return self._hash_keys.get(fingerprint)

    def analyses(self, fingerprint: str) -> dict[str, Any]:
        """fingerprint ile eşleşen tamamlanmış skorları döndürür; graf sürümleri karışmaz."""
        paths = list((self.web / "analyses" / fingerprint).glob("*.json"))
        paths += list((self.root / "data/processed/phase2").glob("*.json"))
        # Tamamlanmış gerçek benchmark sıralamaları da hesaplanmış analiz kaydıdır.
        for item in self.experiments():
            if item["summary"]["graph"]["graph_sha256"] == fingerprint:
                paths += list((item["path"] / "rankings").glob("*.json"))
        found = {}
        for path in sorted(
            paths, key=lambda artifact_path: artifact_path.stat().st_mtime, reverse=True
        ):
            result = self.artifact(path)
            if (
                not result
                or result.get("status") != AlgorithmStatus.COMPLETED.value
                or result.get("graph_sha256") != fingerprint
            ):
                continue
            algorithm_id = result["algorithm_id"]
            parameters = result["parameters"]
            if (
                algorithm_id == "strength"
                and parameters.get("sort_by") != StrengthMetric.TOTAL_STRENGTH.value
            ):
                continue
            if algorithm_id == "betweenness" and (
                parameters.get("mode") != BetweennessMode.UNWEIGHTED.value
                or parameters.get("k") is not None
            ):
                continue
            if algorithm_id == "pagerank" and not parameters.get("weighted"):
                continue
            if algorithm_id == "debtrank":
                continue  # Senaryo kimliği açıkça seçilmelidir; son kayıt olduğu varsayılamaz.
            if algorithm_id not in found:
                found[algorithm_id] = result
        return found
