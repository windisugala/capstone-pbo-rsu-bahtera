"""Pembaca & penyimpan data JSON memakai pathlib.Path."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from exceptions.custom_exceptions import StorageError

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "app_data.json"


class JsonStore:
    """Menyimpan seluruh status aplikasi ke satu berkas JSON."""

    def __init__(self, path: Path | str = DEFAULT_PATH) -> None:
        self._path: Path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def exists(self) -> bool:
        return self._path.is_file()

    def load(self) -> dict[str, Any]:
        try:
            raw = self._path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except FileNotFoundError as exc:
            raise StorageError(f"Berkas data belum ada: {self._path.name}") from exc
        except json.JSONDecodeError as exc:
            raise StorageError(
                f"Berkas {self._path.name} rusak (baris {exc.lineno}): {exc.msg}"
            ) from exc
        except OSError as exc:
            raise StorageError(f"Gagal membaca berkas: {exc}") from exc
        else:
            if not isinstance(data, dict):
                raise StorageError("Isi berkas bukan objek JSON yang valid")
            return data

    def backup_corrupt(self) -> Path | None:
        """Pindahkan berkas rusak ke .corrupt agar tidak tertimpa data baru."""
        if not self.exists():
            return None
        target = self._path.with_suffix(".corrupt")
        try:
            self._path.replace(target)
        except OSError as exc:
            raise StorageError(f"Gagal mencadangkan berkas rusak: {exc}") from exc
        return target

    def save(self, data: dict[str, Any]) -> None:
        """Tulis ke berkas sementara lalu ganti, supaya data tidak setengah tertulis."""
        temp = self._path.with_suffix(".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            temp.replace(self._path)
        except OSError as exc:
            raise StorageError(f"Gagal menyimpan data: {exc}") from exc
