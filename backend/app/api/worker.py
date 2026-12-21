"""Yerel iş isteğini ayrı süreçte yürütüp sonucunu kalıcı olarak kaydeder."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from app.algorithms import AlgorithmEngine
from app.api.stress import run_stress_suite
from app.benchmark.manager import run_experiment
from app.benchmark.source import load_source
from app.core.enums import AlgorithmStatus, JobKind, JobStatus
from app.datasets.io import write_json


def main() -> int:
    """Komut satırındaki yerel işi yürütür; başarıda 0, hata kaydında 2 döndürür.

    İş hataları result.json içinde saklanır; kaynak kimliği değişimi reddedilir."""
    request = Path(sys.argv[1])
    job = json.loads(request.read_text(encoding="utf-8"))
    folder = request.parent
    root = Path(job["root"])
    payload = job["payload"]

    def progress(message: str) -> None:
        """message içindeki tamamlanan/toplam sayıları varsa ilerleme JSON'una kaydeder."""
        match = re.search(r" (\d+)/(\d+) ", message)
        write_json(
            folder / "progress.json",
            dict(
                message=message,
                completed=int(match[1]) if match else None,
                total=int(match[2]) if match else None,
            ),
        )

    try:
        if job["kind"] == JobKind.ALGORITHM.value:
            progress("Loading and validating selected graph")
            graph, _, _ = load_source(payload["source"])
            if graph.graph["graph_sha256"] != payload["expected_graph_sha256"]:
                raise ValueError(
                    "Source changed since submission. Restart the API and select the validated graph again."
                )
            progress("Computing " + payload["algorithm_id"])
            result = (
                AlgorithmEngine()
                .run(payload["algorithm_id"], graph, payload["parameters"])
                .to_dict()
            )
            result["experiment_id"] = "analysis-" + folder.name
            if result["status"] == AlgorithmStatus.COMPLETED.value:
                key = hashlib.sha256(
                    json.dumps(result["parameters"], sort_keys=True).encode()
                ).hexdigest()[:12]
                write_json(
                    root
                    / "data/processed/web/analyses"
                    / result["graph_sha256"]
                    / (payload["algorithm_id"] + "-" + key + ".json"),
                    result,
                )
            output = dict(
                status=(
                    JobStatus.COMPLETED.value
                    if result["status"] == AlgorithmStatus.COMPLETED.value
                    else JobStatus.FAILED.value
                ),
                analysis=result,
                error=result["error"],
            )
        elif job["kind"] == JobKind.STRESS.value:
            suite = run_stress_suite(root, payload, progress)
            output = dict(
                status=JobStatus.COMPLETED.value, stress_experiment_id=suite["id"], error=None
            )
        else:
            progress("Preparing benchmark experiment")
            run = run_experiment(payload["config"], root / "experiments", progress=progress)
            summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
            opaque = hashlib.sha256(str(run.relative_to(root)).encode()).hexdigest()[:20]
            output = dict(
                status=(
                    JobStatus.COMPLETED.value
                    if summary["status"] == "completed"
                    else JobStatus.FAILED.value
                ),
                experiment_id=opaque,
                run_id=summary["run_id"],
                summary=summary,
                error=None
                if summary["status"] == "completed"
                else "Experiment finished with failed trials; inspect results.",
            )
    except Exception as exc:
        output = dict(status=JobStatus.FAILED.value, error=str(exc))
    write_json(folder / "result.json", output)
    return 0 if output["status"] == JobStatus.COMPLETED.value else 2


if __name__ == "__main__":
    sys.exit(main())
