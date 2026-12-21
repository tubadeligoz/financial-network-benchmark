from __future__ import annotations

import csv
import io
import json
import os
import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.algorithms import AlgorithmEngine
from app.api.jobs import Jobs
from app.api.repository import Repository, read_json
from app.api.schemas import AlgorithmRequest, BenchmarkRequest, StressRequest
from app.benchmark.config import validate_config
from app.core.enums import ExportFormat, JobKind
from app.datasets import interbank
from app.datasets.financial import validate_financial_graph


def node_name(node: str, attrs: Mapping[str, Any]) -> str:
    """node kimliğinin attrs içindeki gerçek banka/ülke adını, yoksa kimliği döndürür."""
    meta = attrs.get("source_metadata", {})
    return meta.get("bank_name") or meta.get("country_name") or node


def create_app(root: str | Path | None = None) -> FastAPI:
    """root yerel çalışma alanı için FastAPI uygulaması döndürür.

    Kaynak yolları istemciden serbestçe alınmaz; Repository kayıtları kullanılır.
    Eksik/bozuk temel fixture ve kalıcı IO hataları başlatmayı durdurabilir."""
    root = Path(
        root or os.environ.get("FNB_PROJECT_ROOT", str(Path(__file__).resolve().parents[3]))
    ).resolve()
    repo = Repository(root)
    jobs = Jobs(root)
    engine = AlgorithmEngine()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """app yaşam döngüsünde iş kuyruğunu açar ve kapanırken işleri sonlandırır."""
        jobs.start()
        try:
            yield
        finally:
            # İstek/uygulama hatası olsa da worker süreçleri açık bırakılmaz.
            jobs.close()

    app = FastAPI(title="Financial Network Benchmark", version="0.5.0", lifespan=lifespan)
    app.state.repository = repo
    app.state.jobs = jobs
    origins = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-FNB-Client"],
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def local_mutations(request: Request, call_next: RequestResponseEndpoint) -> Response:
        """request değişikliklerini yerel origin/header ve gövde boyutuyla sınırlar.

        call_next uygun isteği işler; geçersiz istekte açıklayıcı HTTP yanıtı döner."""
        if request.method == "POST":
            if request.headers.get("x-fnb-client") != "local-web" or request.headers.get(
                "origin"
            ) not in (None, *origins):
                return JSONResponse(
                    status_code=403, content={"detail": "Local application header/origin required."}
                )
            length = request.headers.get("content-length")
            try:
                size = int(length) if length else 0
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length."})
            if size < 0:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length."})
            if size > 65536 or len(await request.body()) > 65536:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request exceeds 64 KiB. File upload is not enabled."},
                )
        return await call_next(request)

    @app.exception_handler(KeyError)
    async def missing(request: Request, exc: KeyError) -> JSONResponse:
        """request sırasında oluşan exc KeyError bilgisini HTTP 404 yanıtına dönüştürür."""
        return JSONResponse(status_code=404, content={"detail": str(exc.args[0])})

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError) -> JSONResponse:
        """request sırasında oluşan exc ValueError bilgisini HTTP 422 yanıtına dönüştürür."""
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        """Yerel araştırma kipini ve dosya yükleme durumunu döndürür."""
        return dict(status="ok", mode="local_research", uploads_enabled=False)

    @app.get("/api/v1/datasets")
    def datasets() -> list[dict[str, Any]]:
        """Kayıtlı kaynakları, doğrulama durumları ve dönemleriyle döndürür."""
        return repo.datasets()

    @app.get("/api/v1/datasets/{dataset}")
    def dataset_detail(dataset: str) -> dict[str, Any]:
        """dataset kaydını döndürür; kayıt yoksa KeyError HTTP 404'e dönüşür."""
        entry = next(
            (dataset_entry for dataset_entry in repo.datasets() if dataset_entry["id"] == dataset),
            None,
        )
        if not entry:
            raise KeyError("Dataset not found.")
        return entry

    @app.get("/api/v1/datasets/{dataset}/periods")
    def periods(dataset: str) -> list[dict[str, Any]]:
        """dataset için kayıtlı dönemleri döndürür; bilinmeyen kaynakta KeyError verir."""
        return cast(list[dict[str, Any]], dataset_detail(dataset)["periods"])

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/validation")
    def validation(dataset: str, period: str) -> dict[str, Any]:
        """dataset/period seçiminin kaynak doğrulama raporunu döndürür."""
        return repo.get(dataset, period)[2]

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/statistics")
    def stats(dataset: str, period: str, summary: bool = False) -> dict[str, Any]:
        """dataset/period istatistiklerini döndürür; summary büyük üye listelerini çıkarır.

        Özet, grafı veya hesaplanan dağılımları değiştirmez; kapsam alanında belirtilir."""
        values = repo.get(dataset, period)[1]
        if not summary:
            return values
        return {
            field_name: (
                {
                    subfield: subvalue
                    for subfield, subvalue in statistic_value.items()
                    if subfield not in ("members", "sorted_values")
                }
                if isinstance(statistic_value, dict)
                else statistic_value
            )
            for field_name, statistic_value in values.items()
            if field_name != "nodes"
        } | {"statistics_scope": "summary"}

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/analyses")
    def analyses(dataset: str, period: str) -> dict[str, Any]:
        """dataset/period graf hash'iyle eşleşen tamamlanmış analizleri döndürür."""
        validated_graph, _, _ = repo.get(dataset, period)
        return repo.analyses(validated_graph.graph["graph_sha256"])

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/search")
    def search(
        dataset: str, period: str, search_text: str = Query("", alias="q", max_length=80)
    ) -> list[dict[str, Any]]:
        """Seçilen dataset/period içinde kimlik veya gerçek kaynak adıyla düğüm arar.

        En fazla kayıtlı arama sınırı kadar eşleşme döner; skor hesabı yapılmaz."""
        validated_graph, _, _ = repo.get(dataset, period)
        return [
            dict(node_id=node_id, name=node_name(node_id, attributes))
            for node_id, attributes in sorted(validated_graph.nodes(data=True))
            if search_text.lower() in node_id.lower()
            or search_text.lower() in node_name(node_id, attributes).lower()
        ][:20]

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/graph")
    def graph(
        dataset: str,
        period: str,
        limit_nodes: int = Query(60, ge=1, le=250),
        min_exposure: float = Query(0, ge=0, allow_inf_nan=False),
        focus: str | None = None,
    ) -> dict[str, Any]:
        """Seçilen dataset/period için sınırlı görselleştirme altkümesini döndürür.

        limit_nodes/min_exposure/focus yalnız görünümü etkiler, tam graf skorlarını etkilemez.
        Hatalar: Bilinmeyen odak düğümünde KeyError; geçersiz filtrede HTTP doğrulama hatası."""
        validated_graph, graph_statistics, _ = repo.get(dataset, period)
        if focus is not None and focus not in validated_graph:
            raise KeyError("Node not found in selected graph.")
        uk_focus = dataset == interbank.DATASET_ID and focus is not None

        def order(node_id: str) -> tuple[float, str]:
            """node_id için komşu exposure veya tam strength önceliği ve deterministik eşitlik anahtarı döndürür."""
            if uk_focus:
                strongest = max(
                    validated_graph.get_edge_data(source_node, target_node, {}).get("exposure", 0)
                    for source_node, target_node in ((focus, node_id), (node_id, focus))
                )
                return -strongest, node_id
            return -graph_statistics["nodes"][node_id]["in_strength"] - graph_statistics["nodes"][
                node_id
            ]["out_strength"], node_id

        if focus:
            candidates = set(validated_graph.predecessors(focus)) | set(
                validated_graph.successors(focus)
            )
            nodes = [focus] + sorted(candidates - {focus}, key=order)[: limit_nodes - 1]
        else:
            nodes = sorted(validated_graph, key=order)[:limit_nodes]
        chosen = set(nodes)
        eligible = [
            (source_node, target_node, attributes)
            for source_node, target_node, attributes in validated_graph.edges(data=True)
            if source_node in chosen
            and target_node in chosen
            and attributes["exposure"] >= min_exposure
        ]
        eligible.sort(
            key=lambda edge: (
                uk_focus and focus not in edge[:2],
                -edge[2]["exposure"],
                edge[0],
                edge[1],
            )
        )
        # Görünüm sınırı yalnız çizimi sınırlar; algoritmalar tam grafı kullanır.
        edges = eligible[:400]
        return dict(
            graph_sha256=validated_graph.graph["graph_sha256"],
            period=period,
            total_nodes=len(validated_graph),
            total_edges=validated_graph.number_of_edges(),
            visible_nodes=len(nodes),
            visible_edges=len(edges),
            filtered=len(nodes) < len(validated_graph)
            or len(edges) < validated_graph.number_of_edges(),
            filter_description=(
                "Strongest direct neighbors first; exposure filter; up to 400 edges, direct links first."
                if uk_focus
                else "Top strength nodes or focused neighbors; minimum exposure; highest 400 visible edges."
            ),
            analysis_scope="full_validated_graph",
            exposure_unit=validated_graph.graph["exposure_unit"],
            nodes=[
                dict(
                    id=node_id,
                    label=node_id,
                    name=node_name(node_id, validated_graph.nodes[node_id]),
                    **graph_statistics["nodes"][node_id],
                )
                for node_id in nodes
            ],
            edges=[
                dict(
                    id=f"{source_node}:{target_node}",
                    source=source_node,
                    target=target_node,
                    exposure=attributes["exposure"],
                )
                for source_node, target_node, attributes in edges
            ],
        )

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/nodes/{node}")
    def node_detail(dataset: str, period: str, node: str) -> dict[str, Any]:
        """dataset/period içindeki node için tam toplamları ve sınırlı bağlantı listesini döndürür.

        Gösterim sınırı toplamı değiştirmez; eksik düğümde KeyError oluşturur."""
        validated_graph, graph_statistics, _ = repo.get(dataset, period)
        if node not in validated_graph:
            raise KeyError("Node not found.")
        results = repo.analyses(validated_graph.graph["graph_sha256"])
        scores = {
            algorithm_id: next(
                (result["score"] for result in result["scores"] if result["node_id"] == node), None
            )
            for algorithm_id, result in results.items()
        }
        connections = sorted(
            [
                (source_node, target_node, attributes)
                for source_node, target_node, attributes in validated_graph.in_edges(
                    node, data=True
                )
            ]
            + [
                (source_node, target_node, attributes)
                for source_node, target_node, attributes in validated_graph.out_edges(
                    node, data=True
                )
            ],
            key=lambda edge: (-edge[2]["exposure"], edge[0], edge[1]),
        )
        listed = []
        for source_node, target_node, attributes in connections[:100]:
            item = dict(source=source_node, target=target_node, exposure=attributes["exposure"])
            if dataset == interbank.DATASET_ID:
                other = target_node if source_node == node else source_node
                item["counterparty_name"] = node_name(other, validated_graph.nodes[other])
            listed.append(item)
        return dict(
            node_id=node,
            attributes=validated_graph.nodes[node],
            statistics=graph_statistics["nodes"][node],
            scores=scores,
            exposure_unit=validated_graph.graph["exposure_unit"],
            graph_sha256=validated_graph.graph["graph_sha256"],
            neighbors=sorted(
                set(validated_graph.predecessors(node)) | set(validated_graph.successors(node))
            ),
            connections=listed,
            total_connections=len(connections),
        )

    @app.get("/api/v1/algorithms")
    def algorithms() -> list[dict[str, Any]]:
        """Yöntem sürümlerini, varsayılan parametrelerini ve semantiklerini döndürür."""
        return engine.catalog()

    @app.get("/api/v1/datasets/{dataset}/periods/{period}/financial-eligibility")
    def eligibility(dataset: str, period: str) -> dict[str, Any]:
        """dataset/period finansal modele uygunluğunu gerekçesiyle döndürür.

        Eksik sermaye veya banka kapsamı engeli olumsuz sonuçtur; alanlar uydurulmaz."""
        validated_graph, _, _ = repo.get(dataset, period)
        try:
            validate_financial_graph(validated_graph)
        except ValueError as exc:
            return dict(eligible=False, reason=str(exc), banks=[], assumptions=None)
        return dict(
            eligible=True,
            reason="SYNTHETIC — NOT CALIBRATED TO BIS",
            banks=[
                dict(node_id=node_id, **attributes["available_financial_features"])
                for node_id, attributes in sorted(validated_graph.nodes(data=True))
            ],
            assumptions=validated_graph.graph["financial_model"],
        )

    @app.post("/api/v1/stress-tests", status_code=202)
    def stress(body: StressRequest) -> dict[str, Any]:
        """body sentetik şok isteğini doğrulayıp kuyruğa alınmış işi döndürür.

        Yinelenen senaryo alanı veya uygunsuz finansal graf ValueError oluşturur."""
        if (
            len(set(body.periods)) != len(body.periods)
            or len(set(body.shocked_nodes)) != len(body.shocked_nodes)
            or len(set(body.shock_magnitudes)) != len(body.shock_magnitudes)
        ):
            raise ValueError("Duplicate periods, shock nodes or magnitudes are not allowed.")
        sources = []
        for period in body.periods:
            validated_graph, _, _ = repo.get(body.dataset, period)
            for magnitude in body.shock_magnitudes:
                engine.validate_parameters(
                    "debtrank",
                    validated_graph,
                    dict(initial_shocks={node_id: magnitude for node_id in body.shocked_nodes}),
                )
            sources.append(
                dict(
                    source=repo.source(body.dataset, period),
                    graph_sha256=validated_graph.graph["graph_sha256"],
                )
            )
        return jobs.submit(
            JobKind.STRESS.value,
            dict(
                dataset=body.dataset,
                sources=sources,
                shocked_nodes=body.shocked_nodes,
                shock_magnitudes=body.shock_magnitudes,
            ),
        )

    @app.get("/api/v1/stress-experiments")
    def stress_experiments(dataset: str | None = None) -> list[dict[str, Any]]:
        """İsteğe bağlı dataset filtresiyle tamamlanmış yerel stres kayıtlarını döndürür."""
        records = [
            read_json(artifact_path)
            for artifact_path in sorted(
                (repo.web / "stress").glob("stress-*.json"),
                key=lambda artifact_path: artifact_path.stat().st_mtime,
                reverse=True,
            )
        ]
        return [
            result
            for result in records
            if result and (dataset is None or result["dataset_key"] == dataset)
        ]

    @app.get("/api/v1/stress-experiments/{experiment_id}/export")
    def stress_export(
        experiment_id: str, export_format: ExportFormat = Query(ExportFormat.JSON, alias="format")
    ) -> Response:
        """experiment_id stres kaydını istenen biçimde HTTP dosyası olarak döndürür.

        Başlangıç şoku, model varsayımı ve risk skoru ayrı korunur; yoksa KeyError verir."""
        suite = next(
            (
                stress_suite
                for stress_suite in stress_experiments()
                if stress_suite["id"] == experiment_id
            ),
            None,
        )
        if not suite:
            raise KeyError("Stress experiment not found.")
        if export_format == ExportFormat.JSON:
            content = json.dumps(suite, ensure_ascii=False, allow_nan=False)
            mime = "application/json"
        else:
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(
                [
                    "experiment_id",
                    "dataset_id",
                    "dataset_version",
                    "period",
                    "graph_sha256",
                    "model_id",
                    "mode",
                    "parameters",
                    "model_assumptions",
                    "node_id",
                    "risk_score",
                    "rank",
                    "status",
                ]
            )
            for result in suite["scenarios"] + suite["impact_rankings"]:
                for score in result["scores"]:
                    writer.writerow(
                        [
                            suite["id"],
                            result["dataset_id"],
                            result["dataset_version"],
                            result["period"],
                            result["graph_sha256"],
                            result["metadata"]["model_id"],
                            result["parameters"]["mode"],
                            json.dumps(result["parameters"]),
                            json.dumps(result["metadata"]["model_assumptions"]),
                            score["node_id"],
                            score["score"],
                            score["rank"],
                            result["status"],
                        ]
                    )
            content = buffer.getvalue()
            mime = "text/csv"
        return Response(
            content,
            media_type=mime,
            headers={
                "Content-Disposition": f'attachment; filename="{experiment_id}.{export_format}"'
            },
        )

    @app.post("/api/v1/analyses", status_code=202)
    def run_analysis(body: AlgorithmRequest) -> dict[str, Any]:
        """body yöntemini ve grafa bağlı parametrelerini doğrulayıp işi kuyruğa alır.

        Kaynak hash'i worker'da tekrar doğrulanır; uygunsuz parametrede ValueError oluşur."""
        validated_graph, _, _ = repo.get(body.dataset, body.period)
        parameters = engine.validate_parameters(body.algorithm_id, validated_graph, body.parameters)
        return jobs.submit(
            JobKind.ALGORITHM.value,
            dict(
                source=repo.source(body.dataset, body.period),
                algorithm_id=body.algorithm_id,
                parameters=parameters,
                expected_graph_sha256=validated_graph.graph["graph_sha256"],
            ),
        )

    @app.post("/api/v1/benchmarks", status_code=202)
    def benchmark(body: BenchmarkRequest) -> dict[str, Any]:
        """body deneyini mevcut süre/bellek protokolüyle kuyruğa alıp iş kaydı döndürür.

        Geçersiz konfigürasyon ValueError oluşturur; eski deney sonuçlarına yazılmaz."""
        validated_graph, _, _ = repo.get(body.dataset, body.period)
        for case in body.algorithms:
            engine.validate_parameters(case.algorithm_id, validated_graph, case.parameters)
        config = validate_config(
            dict(
                experiment_id="web-" + uuid.uuid4().hex[:16],
                source=repo.source(body.dataset, body.period),
                algorithms=[case.model_dump() for case in body.algorithms],
                repeat_count=body.repeat_count,
                random_seed=body.random_seed,
                warmup_count=1,
                timeout=dict(
                    trial_seconds=body.algorithm_timeout_seconds + 30,
                    algorithm_seconds=body.algorithm_timeout_seconds,
                ),
                measurement=dict(
                    memory_repeats=body.repeat_count, sample_interval_ms=5, rss_limit_mb=2048
                ),
                expected_graph={"graph_sha256": validated_graph.graph["graph_sha256"]},
            )
        )
        return jobs.submit(JobKind.BENCHMARK.value, dict(config=config))

    @app.get("/api/v1/jobs/{job_id}")
    def job(job_id: str) -> dict[str, Any]:
        """job_id durumunu döndürür; bulunmayan işte KeyError oluşturur."""
        return jobs.get(job_id)

    @app.post("/api/v1/jobs/{job_id}/cancel")
    def cancel(job_id: str) -> dict[str, Any]:
        """job_id işinin iptalini talep edip durumunu döndürür; yoksa KeyError verir."""
        return jobs.cancel(job_id)

    @app.get("/api/v1/experiments")
    def experiments() -> list[dict[str, Any]]:
        """Yerel deney özetlerini dışarıya yalnız opak kimliklerle döndürür."""
        return [dict(id=result["id"], **result["summary"]) for result in repo.experiments()]

    @app.get("/api/v1/experiments/{experiment_id}")
    def results(experiment_id: str, top: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
        """experiment_id için ilk top skorları ve ayrı ölçüm özetlerini döndürür."""
        return repo.results(experiment_id, top)

    @app.get("/api/v1/experiments/{experiment_id}/export")
    def export(
        experiment_id: str, export_format: ExportFormat = Query(ExportFormat.JSON, alias="format")
    ) -> Response:
        """experiment_id sonuçlarını JSON/CSV dosya yanıtı olarak döndürür.

        JSON ham ölçümleri de taşır; dosya sistemi yolu istemciye seçim olarak verilmez."""
        item = repo.experiment(experiment_id)
        if export_format == ExportFormat.JSON:
            payload = repo.results(experiment_id, 100)
            payload["raw_measurements"] = read_json(item["path"] / "raw-measurements.json")
            payload["rankings"] = {
                artifact_path.stem: read_json(artifact_path)
                for artifact_path in (item["path"] / "rankings").glob("*.json")
            }
            text = json.dumps(payload, ensure_ascii=False, allow_nan=False)
            mime = "application/json"
        else:
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(
                [
                    "case_id",
                    "algorithm_id",
                    "dataset_id",
                    "dataset_version",
                    "period",
                    "graph_sha256",
                    "node_id",
                    "score",
                    "rank",
                ]
            )
            for file in (item["path"] / "rankings").glob("*.json"):
                result = read_json(file)
                if not result:
                    continue
                for row in result["scores"]:
                    writer.writerow(
                        [
                            file.stem,
                            result["algorithm_id"],
                            result["dataset_id"],
                            result["dataset_version"],
                            result["period"],
                            result["graph_sha256"],
                            row["node_id"],
                            row["score"],
                            row["rank"],
                        ]
                    )
            text = buffer.getvalue()
            mime = "text/csv"
        return Response(
            text,
            media_type=mime,
            headers={
                "Content-Disposition": f'attachment; filename="{experiment_id}.{export_format}"'
            },
        )

    @app.get("/api/v1/analysis/scalability")
    def scalability() -> list[dict[str, Any]]:
        """Açıkça sentetik deneylerin boyut, başarı sayısı ve medyan sürelerini döndürür.

        Başarısız medyanlar None kalır; gerçek veri ölçeklenebilirliği gibi sunulmaz."""
        rows = []
        seen = set()
        for item in repo.experiments():
            graph_statistics = item["summary"]
            if graph_statistics["graph"]["data_kind"] != "synthetic":
                continue
            key = graph_statistics["experiment_id"]
            if key in seen:
                continue
            seen.add(key)
            for case, attributes in graph_statistics["aggregated"].items():
                rows.append(
                    dict(
                        experiment_id=item["id"],
                        dataset=graph_statistics["graph"]["dataset_id"],
                        node_count=graph_statistics["graph"]["node_count"],
                        edge_count=graph_statistics["graph"]["edge_count"],
                        case_id=case,
                        median_seconds=attributes["runtime_seconds"]["median"],
                        timing_successes=attributes["timing_successes"],
                        status=graph_statistics["status"],
                    )
                )
        return rows

    @app.get("/api/v1/analysis/temporal")
    def temporal() -> dict[str, Any]:
        """Son dönemsel karşılaştırmayı veya kayıt yoksa boş pairs sözlüğünü döndürür."""
        paths = sorted(
            (root / "experiments/temporal").glob("*.json"),
            key=lambda artifact_path: artifact_path.stat().st_mtime,
            reverse=True,
        )
        return read_json(paths[0]) if paths else {"pairs": []}

    dist = root / "frontend/dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


app = create_app()
