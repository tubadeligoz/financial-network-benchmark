"""Sentetik girdilerle refactoring sözleşmeleri ve yeni hata yollarının doğrulaması."""

import copy
import importlib.util
import json
import subprocess
import threading
from pathlib import Path
from typing import Any, cast

import pytest
from app.algorithms import AlgorithmEngine
from app.algorithms.base import positive_number
from app.algorithms.betweenness import Betweenness
from app.algorithms.cli import read_snapshot
from app.algorithms.pagerank import PageRank
from app.benchmark.config import validate_config
from app.benchmark.measurement import KernelMeasurement
from app.core.enums import BetweennessMode, MeasurementProfile, SourceKind
from app.core.models import DataError, Dataset, Report
from app.datasets.bis import load_bis
from app.datasets.financial import finite_number, load_synthetic_banks
from app.datasets.io import write_json
from app.graph.builder import build_graph, validate_references

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_numeric_overflow_is_reported_as_invalid_input() -> None:
    """Aşırı büyük tamsayı ham OverflowError yerine alanı açıklayan ValueError verir."""
    with pytest.raises(ValueError, match="capital"):
        finite_number(10**1000, "capital", positive=True)
    with pytest.raises(ValueError, match="interval"):
        positive_number(10**1000, "interval")


def test_empty_nonobject_column_map_is_rejected() -> None:
    """Boş liste, boş kolon eşleme sözlüğü gibi sessizce kabul edilmez."""
    with pytest.raises(DataError, match="Column map"):
        load_bis(
            PROJECT_ROOT / "data/demo/observations.csv",
            PROJECT_ROOT / "data/demo/manifest.json",
            "2025-Q4",
            cast(Any, []),
        )


def synthetic_configuration() -> dict[str, Any]:
    """Gerçek veri içermeyen küçük ve geçerli deney isteği döndürür."""
    return {
        "experiment_id": "refactor-contract",
        "source": {"kind": "synthetic", "generator": {"node_count": 3, "edge_count": 2}},
        "algorithms": [{"algorithm_id": "strength"}],
    }


def load_script(name: str) -> Any:
    """Komut satırı betiğini main çalıştırmadan bağımsız test modülü olarak yükler."""
    specification = importlib.util.spec_from_file_location(
        "review_" + name, PROJECT_ROOT / "scripts" / (name + ".py")
    )
    assert specification and specification.loader
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def test_typed_modes_keep_json_contract_and_do_not_mutate_request() -> None:
    """Enum dönüşümü eski JSON değerini, varsayılanları ve kullanıcı sözlüğünü korur."""
    request = {"mode": "inverse_exposure", "k": 2, "seed": 7}
    original = copy.deepcopy(request)
    parameters = Betweenness().resolve(request)
    assert parameters["mode"] is BetweennessMode.INVERSE_EXPOSURE
    assert json.loads(json.dumps(parameters))["mode"] == "inverse_exposure"
    assert request == original
    assert PageRank().resolve({"weighted": False})["weighted"] is False


def test_configuration_copy_preserves_raw_request_and_source_kind() -> None:
    """Etkin konfigürasyon oluşturulurken dış JSON yerinde değiştirilmez."""
    request = synthetic_configuration()
    original = copy.deepcopy(request)
    resolved = validate_config(request)
    assert request == original
    assert resolved["source"]["kind"] is SourceKind.SYNTHETIC
    assert json.loads(json.dumps(resolved))["source"]["kind"] == "synthetic"


@pytest.mark.parametrize(
    "invalid_configuration",
    [
        None,
        [],
        "",
        False,
        {},
        {"experiment_id": 3},
        {"experiment_id": "x", "source": [], "algorithms": []},
    ],
)
def test_malformed_configuration_has_actionable_error(invalid_configuration: Any) -> None:
    """Yanlış kök/eksik alan girdisi ham KeyError veya TypeError yerine ValueError verir."""
    with pytest.raises(ValueError):
        validate_config(invalid_configuration)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source", {"kind": "snapshot"}),
        ("source", {"kind": ["synthetic"]}),
        ("source", {"kind": "synthetic", "generator": []}),
        ("timeout", []),
        ("measurement", None),
        ("expected_graph", []),
        ("algorithms", [None]),
        ("algorithms", [{"case_id": "missing-id"}]),
        ("algorithms", [{"algorithm_id": "strength", "case_id": []}]),
    ],
)
def test_nested_configuration_types_are_validated(field: str, value: Any) -> None:
    """İç ayar nesneleri kaynak yüklemesi başlamadan reddedilir."""
    configuration = synthetic_configuration()
    configuration[field] = value
    with pytest.raises(ValueError):
        validate_config(configuration)


def test_public_parameter_validation_rejects_oversized_sample() -> None:
    """API özel motor alanına girmeden grafa bağlı örneklem sınırını doğrulayabilir."""
    graph = load_synthetic_banks("synthetic-T0")
    with pytest.raises(ValueError, match="number of nodes"):
        AlgorithmEngine().validate_parameters("betweenness", graph, {"k": len(graph) + 1})


@pytest.mark.parametrize(
    "invalid_weight", [True, False, "3", None, 0, -1, float("nan"), float("inf"), 10**1000]
)
def test_graph_validation_reports_invalid_weight_without_deleting_record(
    invalid_weight: Any,
) -> None:
    """Bool ve sayı dışı/geçersiz tutar veri kaydı silinmeden raporlanır."""
    dataset = Dataset(
        nodes=[{"node_id": "A", "period": "2025-Q4"}, {"node_id": "B", "period": "2025-Q4"}],
        edges=[{"source": "A", "target": "B", "period": "2025-Q4", "exposure": invalid_weight}],
        report=Report({"dataset_id": "synthetic-validation-only"}),
        period="2025-Q4",
    )
    report = validate_references(dataset)
    assert not report.valid
    assert any(issue["code"] == "invalid_exposure" for issue in report.issues)
    assert len(dataset.edges) == 1
    with pytest.raises(DataError):
        build_graph(dataset)


def test_missing_canonical_fields_are_reported() -> None:
    """Eksik ve hash'lenemeyen düğüm/uç alanları beklenmeyen parser hatası oluşturmaz."""
    dataset = Dataset([{}, {"node_id": []}], [{"source": [], "exposure": 1}], Report({}), "2025-Q4")
    report = validate_references(dataset)
    assert {"invalid_node_id", "invalid_endpoint", "period_mismatch"}.issubset(
        {issue["code"] for issue in report.issues}
    )


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"metadata": {}, "nodes": {}, "edges": []},
        {"metadata": {}, "nodes": [{"node_id": ""}], "edges": []},
        {"metadata": {}, "nodes": [], "edges": [{}]},
    ],
)
def test_malformed_snapshot_has_actionable_error(tmp_path: Path, payload: Any) -> None:
    """Bozuk snapshot açık ValueError oluşturur; kısmi graf başarılı sayılmaz."""
    target = tmp_path / "synthetic-malformed-snapshot.json"
    target.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        read_snapshot(target)


def test_atomic_json_does_not_repeat_long_filename(tmp_path: Path) -> None:
    """Windows'ta geçerli hedef yolunu eski uzun geçici dosya öneki bozamaz."""
    suffix_length = 251 - len(str(tmp_path)) - len("/result-.json")
    assert suffix_length > 0
    target = tmp_path / ("result-" + "x" * suffix_length + ".json")
    payload = {"label": "SYNTHETIC FILE IO TEST", "value": 7}
    write_json(target, payload)
    write_json(target, {**payload, "value": 9})
    assert json.loads(target.read_text(encoding="utf-8"))["value"] == 9
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("interval", [0, -1, float("nan"), float("inf"), True])
def test_memory_sampling_interval_is_checked(interval: Any) -> None:
    """Bozuk örnekleme aralığı thread başlamadan reddedilir."""
    with pytest.raises(ValueError):
        KernelMeasurement(MeasurementProfile.MEMORY, interval, lambda stage: None)


def test_unknown_measurement_profile_is_rejected() -> None:
    """Yanlış profil sessizce timing denemesi olarak yorumlanmaz."""
    with pytest.raises(ValueError):
        KernelMeasurement(cast(MeasurementProfile, "unknown"), 5, lambda stage: None)


def test_sampler_failure_cannot_be_reported_as_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """Arka plan RSS örnekleyicisi hatası bağlamdan görünür RuntimeError olarak yayılır."""
    measurement = KernelMeasurement(MeasurementProfile.MEMORY, 1, lambda stage: None)
    background_reached = threading.Event()
    original_sample = measurement.sample

    def injected_failure() -> None:
        """Yalnız örnekleyici thread'inde kurgusal OS okuma hatası üretir."""
        if threading.current_thread() is not threading.main_thread():
            background_reached.set()
            raise OSError("SYNTHETIC SAMPLER FAILURE")
        original_sample()

    monkeypatch.setattr(measurement, "sample", injected_failure)
    with pytest.raises(RuntimeError, match="RSS sampler failed") as captured:
        with measurement:
            assert background_reached.wait(2)
    assert isinstance(captured.value.__cause__, OSError)


@pytest.mark.parametrize(
    "script_name", ["audit_publication", "prepare_public_docs", "report_final"]
)
def test_publication_scripts_have_no_import_side_effects(
    monkeypatch: pytest.MonkeyPatch, script_name: str
) -> None:
    """Bir betiği incelemek/import etmek mevcut belgeyi değiştirmez veya Git komutu çalıştırmaz."""

    def forbidden(*arguments: Any, **keywords: Any) -> None:
        """Import sırasında dosya yazma veya komut yürütmeyi test hatası sayar."""
        raise AssertionError("Unexpected publication side effect during import")

    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(subprocess, "check_output", forbidden)
    assert callable(load_script(script_name).main)


def test_research_report_counts_are_read_from_supplied_evidence(tmp_path: Path) -> None:
    """Sentetik rapor oracle'ında hata/atlama başarı sayısına eklenmez; sabit tarihsel sayı kullanılmaz."""
    python_report = tmp_path / "synthetic-python.xml"
    python_report.write_text(
        '<testsuites><testsuite><testcase name="ok"/><testcase name="failed"><failure/></testcase><testcase name="skip"><skipped/></testcase></testsuite></testsuites>',
        encoding="utf-8",
    )
    frontend_report = tmp_path / "synthetic-frontend.json"
    frontend_report.write_text(
        json.dumps({"numPassedTests": 2, "numFailedTests": 1, "numPendingTests": 1}),
        encoding="utf-8",
    )
    browser_report = tmp_path / "synthetic-browser.json"
    browser_report.write_text(
        json.dumps({"stats": {"expected": 4, "unexpected": 2, "skipped": 1, "flaky": 1}}),
        encoding="utf-8",
    )
    result = load_script("report_final").validation_counts(
        python_report, frontend_report, browser_report
    )
    assert (result["python_passed"], result["python_failed"], result["python_skipped"]) == (1, 1, 1)
    assert (
        result["frontend_unit_passed"],
        result["frontend_unit_failed"],
        result["frontend_unit_skipped"],
    ) == (2, 1, 1)
    assert (
        result["browser_passed"],
        result["browser_failed"],
        result["browser_skipped"],
        result["browser_flaky"],
    ) == (4, 2, 1, 1)


def test_research_report_refuses_existing_output(tmp_path: Path) -> None:
    """Yeni belge üretimi eski araştırma kanıtını istemeden değiştiremez."""
    marker = tmp_path / "historical-evidence.txt"
    marker.write_text("ORIGINAL RESEARCH EVIDENCE", encoding="utf-8")
    with pytest.raises(ValueError, match="Output directory exists"):
        load_script("report_final").main(
            [
                "--python-report",
                "missing.xml",
                "--frontend-report",
                "missing.json",
                "--browser-report",
                "missing-browser.json",
                "--output-dir",
                str(tmp_path),
            ]
        )
    assert marker.read_text(encoding="utf-8") == "ORIGINAL RESEARCH EVIDENCE"
