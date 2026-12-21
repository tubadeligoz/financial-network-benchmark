"""Yeni deneyler için taşınabilir kod kanıtı; ham veya gizli veri arşivlenmez."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from app.datasets.io import write_json


def archive_source(run: Path) -> dict[str, str]:
    """run dizinine yalnız kod ve manifestleri deterministik ZIP olarak arşivler.

    Döndürür: Göreli arşiv/manifest yolları ve SHA-256. Ham finansal veri veya
    secret dosyası eklenmez; kalıcı okuma/yazma hataları üst katmana yayılır."""
    backend = Path(__file__).resolve().parents[2]
    project = backend.parent
    files = sorted(
        source_path
        for source_path in (backend / "app").rglob("*")
        if source_path.suffix in (".py", ".json")
    )
    files += [backend / "pyproject.toml", backend / "requirements-lock.txt"]
    files += [
        source_path
        for source_path in (
            project / "frontend/package.json",
            project / "frontend/package-lock.json",
        )
        if source_path.exists()
    ]
    manifest = {}
    target = run / "source-code.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            name = path.relative_to(project).as_posix()
            content = path.read_bytes()
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content)
            manifest[name] = hashlib.sha256(content).hexdigest()
    write_json(run / "source-manifest.json", manifest)
    return dict(
        path="source-code.zip",
        sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        manifest="source-manifest.json",
    )
