"""Kelas induk abstrak (kontrak) untuk seluruh tenaga medis."""

from __future__ import annotations

from abc import ABC, abstractmethod

from exceptions.custom_exceptions import InvalidShiftError


class MedicalStaff(ABC):
    """Kontrak tenaga medis: setiap peran wajib menghitung tunjangan shift."""

    def __init__(self, staff_id: str, name: str) -> None:
        self.staff_id: str = staff_id
        self.name: str = name

    @abstractmethod
    def calculate_shift_allowance(
        self, shift_hours: float, is_night: bool = False
    ) -> float:
        """Tunjangan satu shift dalam rupiah."""

    @abstractmethod
    def role_title(self) -> str:
        """Sebutan peran untuk ditampilkan."""

    @staticmethod
    def check_hours(shift_hours: float) -> None:
        """Validasi bersama: shift harus 1-16 jam."""
        if not isinstance(shift_hours, (int, float)) or not 1 <= shift_hours <= 16:
            raise InvalidShiftError(shift_hours)

    def describe(self) -> str:
        """Metode konkret yang dipakai bersama oleh semua kelas anak."""
        return f"{self.role_title()} {self.name} ({self.staff_id})"
