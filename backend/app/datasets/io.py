"""Kaynakları kayıpsız okur ve sonuç JSON'unu atomik olarak yazar."""

import csv
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.constants import (
    FILE_ACCESS_RETRY_COUNT,
    FILE_HASH_BLOCK_BYTES,
    JSON_RETRY_DELAY_SECONDS,
)
from app.core.models import DataError


def sha256(path: str | Path) -> str:
    """path dosyasının SHA-256 kimliğini bloklar halinde döndürür.

    OSError okunamayan dosyada yayılır; büyük kaynak dosyası bütünüyle RAM'e alınmaz.
    """
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(FILE_HASH_BLOCK_BYTES), b""):
            digest.update(block)
    return digest.hexdigest()


def read_table(path: str | Path) -> pd.DataFrame:
    """path CSV/Parquet tablosunu özgün metin değerlerini koruyarak döndürür.

    Hatalar: Yinelenen CSV kolonu, desteklenmeyen biçim veya okuma hatasında DataError.
    NA ülke kodu (Namibya), baştaki sıfırlar ve eksik gözlem işaretleri sayılaştırılmaz.
    """
    path = Path(path)
    try:
        if path.suffix.lower() == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as stream:
                header = next(csv.reader(stream), [])
            if len(header) != len(set(header)):
                raise DataError("Duplicate CSV column names are forbidden.")
            # pandas'ın otomatik NA yorumu Namibya kodunu veya kaynak işaretini silebilir.
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        if path.suffix.lower() == ".parquet":
            frame = pd.read_parquet(path)
            return frame.astype(object).where(frame.notna(), "").astype(str)
        raise DataError("Supported formats: .csv and .parquet (BIS flat/SDMX CSV).")
    except (OSError, ValueError, ImportError) as exc:
        raise DataError(f"Cannot read {path}: {exc}") from exc


def read_json_file(path: str | Path) -> Any:
    """path JSON'unu okur; geçici Windows paylaşım ihlalini sınırlı sayıda tekrarlar.

    Döndürür: Ayrıştırılmış JSON değeri. OSError/ValueError kalıcı hatada yayılır.
    Eksik veya bozuk dosya geçerli boş veri gibi kabul edilmez.
    """
    for attempt in range(FILE_ACCESS_RETRY_COUNT):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except PermissionError:
            if attempt == FILE_ACCESS_RETRY_COUNT - 1:
                raise
            time.sleep(JSON_RETRY_DELAY_SECONDS)
    raise RuntimeError("Unreachable JSON read retry state")


def read_manifest(path: str | Path) -> dict[str, Any]:
    """path manifestinin zorunlu provenans alanlarını doğrulayıp sözlüğü döndürür.

    Hatalar: Okuma, nesne türü veya boş provenans alanı hatasında DataError.
    Kaynak sürümü ve veri türü tahmin edilmez; dosyadan gelmelidir.
    """
    try:
        data = read_json_file(path)
    except (OSError, ValueError) as exc:
        raise DataError(f"Cannot read manifest: {exc}") from exc
    if not isinstance(data, dict):
        raise DataError("Manifest must be a JSON object.")
    for key in ("dataset_id", "source_url", "source_version", "accessed_at", "data_kind"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise DataError(f"Manifest requires nonempty string: {key}")
    if data["data_kind"] not in ("observed_aggregate", "synthetic"):
        raise DataError("data_kind must be observed_aggregate or synthetic.")
    return data


def write_json(path: str | Path, data: Any) -> None:
    """data değerini path konumuna tam ve atomik bir JSON belgesi olarak yazar.

    Hatalar: OSError kalıcı dosya hatasında; ValueError NaN/sonsuz girdide yayılır.
    Geçici dosya aynı dizindedir; okuyucu yarım sonuç yerine eski/yeni tam belge görür.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            # Hedefin uzun adını tekrar etmek Windows MAX_PATH sınırını aşabiliyordu.
            # Kısa önek atomik değiştirme düzenini ve hedef dosya adını değiştirmez.
            prefix=".fnb-",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
        for attempt in range(FILE_ACCESS_RETRY_COUNT):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == FILE_ACCESS_RETRY_COUNT - 1:
                    raise
                time.sleep(JSON_RETRY_DELAY_SECONDS)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
