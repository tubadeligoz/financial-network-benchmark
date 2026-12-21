"""Tamamlanmış deney ve gerçek test raporlarından yeni araştırma belgesi üretir."""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def validation_counts(
    python_report: Path, frontend_report: Path, browser_report: Path
) -> dict[str, Any]:
    """Üç test raporunun gerçek başarı/hata/atlama sayılarını döndürür.

    Parametreler: pytest JUnit XML, Vitest JSON ve Playwright JSON rapor yolları.
    Hatalar: Eksik dosya, bozuk XML/JSON veya eksik sayaçta okuma/ayrıştırma hatası.
    Sayılar kod içine yazılmaz; başarısız ve atlanan testler başarıdan ayrı kalır.
    """
    cases = list(ET.parse(python_report).getroot().iter("testcase"))
    failed = sum(
        case.find("failure") is not None or case.find("error") is not None for case in cases
    )
    skipped = sum(case.find("skipped") is not None for case in cases)
    frontend = json.loads(frontend_report.read_text(encoding="utf-8"))
    browser = json.loads(browser_report.read_text(encoding="utf-8"))["stats"]
    return {
        "python_passed": len(cases) - failed - skipped,
        "python_failed": failed,
        "python_skipped": skipped,
        "frontend_unit_passed": frontend["numPassedTests"],
        "frontend_unit_failed": frontend["numFailedTests"],
        "frontend_unit_skipped": frontend["numPendingTests"],
        "browser_passed": browser["expected"],
        "browser_failed": browser["unexpected"],
        "browser_skipped": browser["skipped"],
        "browser_flaky": browser["flaky"],
        "report_sources": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (python_report, frontend_report, browser_report)
        },
    }


def main(argv: list[str] | None = None) -> None:
    """argv ile seçilen gerçek kanıtlardan yeni klasöre belge yazar; import yan etkisi yoktur.

    Test raporları ve yeni çıktı klasörü açıkça istenir. Mevcut belge/deneylerin
    üzerine yazılmaz; eksik veya başarısız deney seçimi ValueError oluşturur.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-report", type=Path, required=True)
    parser.add_argument("--frontend-report", type=Path, required=True)
    parser.add_argument("--browser-report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--experiment-index", type=Path)
    arguments = parser.parse_args(argv)
    if arguments.output_dir.exists():
        raise ValueError(
            "Output directory exists; choose a new folder to preserve research evidence."
        )
    validation = validation_counts(
        arguments.python_report, arguments.frontend_report, arguments.browser_report
    )
    root = Path(__file__).resolve().parents[1]
    index_path = arguments.experiment_index or root / "data/processed/phase6/experiment-index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    records = []
    lines = [
        "# Experimental Results",
        "",
        "Faz 6 gerçek koşuları; tarihsel Faz 3/5 sonuçlarıyla birleştirilmez. Süreler hesaplama sınırıdır; RSS süreç tabanını içerir.",
        "",
        "| Experiment / case | n / m | Median ms | Mean ms | SD ms | Peak RSS MiB median | Timing / memory successes |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name in index["run_paths"]:
        path = root / name
        summary = json.loads((path / "summary.json").read_text())
        if summary["status"] != "completed":
            raise ValueError(
                f"Final table requires completed runs; {name} has status {summary['status']}."
            )
        record = {
            "path": name,
            "summary": summary,
            "environment": json.loads((path / "environment.json").read_text()),
            "comparisons": json.loads((path / "comparisons.json").read_text()),
        }
        records.append(record)
        for case, aggregate in summary["aggregated"].items():
            runtime_summary = aggregate["runtime_seconds"]
            rss = aggregate["sampled_peak_rss_bytes"]["median"] / 1048576
            lines.append(
                f"| {summary['experiment_id']} / {case} | {summary['graph']['node_count']} / {summary['graph']['edge_count']} | {runtime_summary['median'] * 1000:.4f} | {runtime_summary['mean'] * 1000:.4f} | {runtime_summary['standard_deviation'] * 1000:.4f} | {rss:.3f} | {aggregate['timing_successes']} / {aggregate['memory_successes']} |"
            )
        lines.extend(
            ["", f"Run `{summary['run_id']}`; graph `{summary['graph']['graph_sha256']}`.", ""]
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "Strength measures exposure volume; betweenness structural shortest-path mediation; PageRank directed importance. DebtRank here measures only explicitly synthetic distress. Runtime comparisons do not establish predictive accuracy or a common financial target. Five repeats and uncontrolled system load do not establish statistical significance.",
        "",
        "BIS country edges are published aggregate claims projected to a graph, not reconstructed bank exposures. Missing pairs remain unknown. The separate bank model is handcrafted synthetic data.",
        "",
        "Full parameters, source hashes, hardware, dependencies, comparisons and source archive digests are indexed in [evidence-index.json](evidence-index.json). Raw trials remain under each local run directory. Historical scaling and controlled timeouts are separately documented in [phase3-results.md](phase3-results.md); they use the historical code environment.",
    ]
    evidence = {
        "final_runs": records,
        "profiles": {
            name: json.loads((root / f"data/processed/phase6/{name}.json").read_text())
            for name in ("profile-before", "profile-after", "payloads")
        },
        "validation": validation,
    }
    # Bütün girdiler başarıyla okunmadan çıktı klasörü oluşturulmaz.
    arguments.output_dir.mkdir(parents=True, exist_ok=False)
    (arguments.output_dir / "experimental-results.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    (arguments.output_dir / "evidence-index.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Research tables and evidence index generated from completed runs.")


if __name__ == "__main__":
    main()
