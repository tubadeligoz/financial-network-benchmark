"""No bank records are bundled. Integration checks use the pinned local pair when available."""

import math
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
    not (FOLDER / uk.NODES).exists(), reason="UK pair not installed"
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
