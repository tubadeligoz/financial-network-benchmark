"""No bank records are bundled. Integration checks use the pinned local pair when available."""

import json
import math
import os
import shutil
from pathlib import Path

import pytest
from app.algorithms import AlgorithmEngine
from app.api.main import create_app
from app.benchmark.config import validate_config
from app.benchmark.source import load_source
from app.datasets import interbank as uk
from app.datasets.financial import validate_financial_graph
from fastapi.testclient import TestClient

REL = Path("data/raw") / uk.DATASET_ID / uk.PERIOD
FOLDER = Path(__file__).resolve().parents[1] / REL
local = pytest.mark.skipif(
    not all((FOLDER / name).is_file() for name in (uk.NODES, uk.EDGES)),
    reason="UK pair not installed",
)


def test_installation_contract(tmp_path):
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads(uk.MANIFEST.read_text(encoding="utf8"))
    docs = (root / "docs/datasets.md").read_text(encoding="utf8")
    readme = (root / "README.md").read_text(encoding="utf8")
    assert REL.as_posix() in docs and REL.as_posix() in readme
    for name in (uk.NODES, uk.EDGES):
        assert manifest["files"][name]["url"] in docs
        assert manifest["files"][name]["sha256"] in docs
    with TestClient(create_app(tmp_path)) as client:
        catalog = client.get("/api/v1/datasets").json()
        assert uk.DATASET_ID not in {d["id"] for d in catalog}
        assert "synthetic-bank-stress" in {d["id"] for d in catalog}


def test_invalid_optional_pair_does_not_block_catalog(tmp_path):
    folder = tmp_path / REL
    folder.mkdir(parents=True)
    for name in (uk.NODES, uk.EDGES):
        (folder / name).write_bytes(b"invalid")
    with TestClient(create_app(tmp_path)) as client:
        for _ in range(2):
            catalog = {d["id"]: d for d in client.get("/api/v1/datasets").json()}
            assert "SHA-256" in catalog[uk.DATASET_ID]["periods"][0]["error"]
            assert catalog["synthetic-bank-stress"]["data_kind"] == "synthetic"
        (folder / uk.NODES).unlink()
        after = {d["id"]: d for d in client.get("/api/v1/datasets").json()}
        assert after["synthetic-bank-stress"] == catalog["synthetic-bank-stress"]
        assert "restart" in after[uk.DATASET_ID]["periods"][0]["error"]


@local
@pytest.mark.parametrize("failure", ["missing", "changed", "same_stat", "unreadable"])
def test_cached_uk_failure_is_isolated(tmp_path, failure, monkeypatch):
    folder = tmp_path / REL
    folder.mkdir(parents=True)
    for name in (uk.NODES, uk.EDGES):
        shutil.copyfile(FOLDER / name, folder / name)
    shutil.copytree(FOLDER.parents[2] / "demo", tmp_path / "data/demo")
    url = "/api/v1/datasets"
    with TestClient(create_app(tmp_path)) as client:
        before = {d["id"]: d for d in client.get(url).json()}
        assert before[uk.DATASET_ID]["data_kind"] == "reconstructed"
        path = folder / uk.EDGES
        if failure == "missing":
            path.unlink()
        elif failure == "changed":
            path.write_bytes(b"changed")
        elif failure == "same_stat":
            stat = path.stat()
            path.write_bytes(b"!" + path.read_bytes()[1:])
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        else:
            read = Path.read_bytes

            def denied(file):
                if file == path:
                    raise PermissionError
                return read(file)

            monkeypatch.setattr(Path, "read_bytes", denied)
        after = {d["id"]: d for d in client.get(url).json()}
        failed = after.pop(uk.DATASET_ID)
        before.pop(uk.DATASET_ID)
        assert after == before
        assert failed["data_kind"] == "unavailable"
        period = failed["periods"][0]
        assert period["validation_status"] == "failed" and "graph_sha256" not in period
        if failure == "same_stat":
            assert "SHA-256" in period["error"]
        assert (
            client.get(f"{url}/{uk.DATASET_ID}/periods/2023/graph").status_code == 422
        )
        assert (
            client.get(f"{url}/synthetic-demo/periods/2025-Q4/graph").status_code == 200
        )


def test_reject_unpinned_files(tmp_path):
    (tmp_path / uk.NODES).write_bytes(b"unexpected content")
    with pytest.raises(ValueError, match="SHA-256"):
        uk.read_tables(tmp_path)


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_nonpositive_or_nonfinite(value):
    with pytest.raises(ValueError):
        uk.positive(value)


@local
def test_uk_validation_and_rankings():
    source = {"kind": uk.KIND, "path": str(FOLDER), "period": uk.PERIOD}
    config = validate_config(
        {
            "experiment_id": "uk-test",
            "source": source,
            "algorithms": [{"algorithm_id": "strength"}],
        }
    )
    graph, _, report = load_source(config["source"])
    assert len(graph) == 80 and graph.number_of_edges() == 2209
    assert graph.graph["provenance"]["data_kind"] == "reconstructed"
    assert graph.graph["direction"] == "creditor_to_debtor"
    assert report["sub_penny_edges"] == 776
    assert report["exposure_gbp"] == pytest.approx(80827542052.90831, abs=0.001)
    for key in ("interbank_asset_target", "scaled_liability_target"):
        assert report[key]["gap_gbp"] == pytest.approx(417643284.68, abs=0.01)
    assert (
        min(a["exposure"] for _, _, a in graph.edges(data=True)) == 1.16415321826935e-10
    )
    assert all(
        math.isfinite(a["exposure"]) and a["exposure"] > 0
        for _, _, a in graph.edges(data=True)
    )
    assert graph["b1"]["b19"]["exposure"] == 436217117.337399
    engine = AlgorithmEngine()
    for method, params in [
        ("strength", {}),
        ("betweenness", {}),
        ("betweenness", {"mode": "inverse_exposure"}),
        ("pagerank", {}),
    ]:
        result = engine.run(method, graph, params).to_dict()
        assert result["status"] == "completed" and len(result["scores"]) == 80
        if method == "strength":
            row = next(r for r in result["scores"] if r["node_id"] == "b1")
            assert row["score"] == pytest.approx(808005772.7551724, abs=1e-5)
    with pytest.raises(ValueError, match="incompatible_entity_scope"):
        validate_financial_graph(graph)


@local
def test_bad_direction_and_duplicates():
    manifest, nodes, edges = uk.read_tables(FOLDER)
    with pytest.raises(ValueError, match="duplicate UK bank"):
        uk.build_interbank(manifest, nodes + nodes[:1], edges)
    with pytest.raises(ValueError, match="direction"):
        uk.build_interbank(
            manifest, nodes, [dict(edges[0], exposure_direction="reversed")]
        )
    with pytest.raises(ValueError, match="duplicate edge"):
        uk.build_interbank(manifest, nodes, edges[:1] * 2)


@local
def test_uk_api(tmp_path):
    (tmp_path / REL).mkdir(parents=True)
    for name in (uk.NODES, uk.EDGES):
        shutil.copyfile(FOLDER / name, tmp_path / REL / name)
    prefix = f"/api/v1/datasets/{uk.DATASET_ID}/periods/2023"
    with TestClient(create_app(tmp_path)) as client:
        catalog = {d["id"]: d for d in client.get("/api/v1/datasets").json()}
        assert catalog[uk.DATASET_ID]["data_kind"] == "reconstructed"
        assert catalog["synthetic-bank-stress"]["data_kind"] == "synthetic"
        assert client.get(prefix + "/financial-eligibility").json()["eligible"] is False
        assert (
            client.post(
                "/api/v1/benchmarks",
                headers={"X-FNB-Client": "local-web"},
                json={
                    "dataset": uk.DATASET_ID,
                    "period": "2023",
                    "algorithms": [
                        {
                            "case_id": "risk",
                            "algorithm_id": "debtrank",
                            "parameters": {"mode": "impact_ranking"},
                        }
                    ],
                },
            ).status_code
            == 422
        )
        assert any(
            n["node_id"] == "b19"
            for n in client.get(prefix + "/search?q=barclays").json()
        )
        node = client.get(prefix + "/nodes/b19").json()
        assert node["total_connections"] == 158 and len(node["connections"]) == 100
        assert node["connections"][0]["counterparty_name"]
        view = client.get(prefix + "/graph?focus=b19&limit_nodes=80").json()
        assert view["visible_nodes"] == 80 and view["visible_edges"] == 400
        assert sum("b19" in (e["source"], e["target"]) for e in view["edges"]) == 158
        limited = client.get(prefix + "/graph?focus=b19&limit_nodes=30").json()
        assert limited["visible_nodes"] == 30 and limited["visible_edges"] <= 400
