"""Hirarki Custom Exception untuk sistem RSU Bahtera Manado."""

from __future__ import annotations


def _rp(value: float) -> str:
    """Format rupiah gaya Indonesia: Rp1.250.000."""
    return "Rp" + f"{value:,.0f}".replace(",", ".")


class HospitalError(Exception):
    """Induk semua kesalahan aplikasi rumah sakit."""

    def __init__(self, message: str, code: str = "HOS-000") -> None:
        super().__init__(message)
        self.message = message
        self.code = code

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


# --- Kesalahan validasi masukan -------------------------------------------
class ValidationError(HospitalError):
    def __init__(self, message: str, code: str = "VAL-000") -> None:
        super().__init__(message, code)


class InvalidRateError(ValidationError):
    def __init__(self, value: object) -> None:
        super().__init__(f"Tarif tidak valid: {value!r} (harus > 0)", "VAL-101")


class InvalidAgeError(ValidationError):
    def __init__(self, value: object) -> None:
        super().__init__(f"Usia tidak valid: {value!r} (0-120 tahun)", "VAL-102")


class InvalidMeasurementError(ValidationError):
    def __init__(self, weight: object, height: object) -> None:
        super().__init__(
            f"Berat/tinggi tidak valid: {weight!r} kg, {height!r} cm (harus > 0)",
            "VAL-103",
        )


class InvalidShiftError(ValidationError):
    def __init__(self, hours: object) -> None:
        super().__init__(
            f"Jam shift tidak valid: {hours!r} (harus 1-16 jam)", "VAL-104"
        )


class InvalidDaysError(ValidationError):
    def __init__(self, days: object) -> None:
        super().__init__(
            f"Lama rawat tidak valid: {days!r} (bilangan bulat >= 1)", "VAL-105"
        )


class InvalidRecordError(ValidationError):
    def __init__(self) -> None:
        super().__init__("Catatan rekam medis tidak boleh kosong", "VAL-106")


class RecordLockedError(HospitalError):
    def __init__(self) -> None:
        super().__init__(
            "Rekam medis terkunci: riwayat hanya boleh ditambah, tidak dihapus",
            "SEC-201",
        )


# --- Kesalahan data tidak ditemukan ----------------------------------------
class NotFoundError(HospitalError):
    def __init__(self, kind: str, key: str, code: str) -> None:
        super().__init__(f"{kind} dengan ID '{key}' tidak ditemukan", code)


class PatientNotFoundError(NotFoundError):
    def __init__(self, key: str) -> None:
        super().__init__("Pasien", key, "NF-301")


class StaffNotFoundError(NotFoundError):
    def __init__(self, key: str) -> None:
        super().__init__("Tenaga medis", key, "NF-302")


class WardNotFoundError(NotFoundError):
    def __init__(self, key: str) -> None:
        super().__init__("Bangsal", key, "NF-303")


class AdmissionNotFoundError(NotFoundError):
    def __init__(self, key: str) -> None:
        super().__init__("Rawat inap", key, "NF-304")


# --- Kesalahan alokasi sumber daya -----------------------------------------
class ResourceError(HospitalError):
    """Induk kesalahan alokasi sumber daya."""


class WardFullError(ResourceError):
    def __init__(self, ward_name: str, capacity: int) -> None:
        super().__init__(
            f"Bangsal {ward_name} penuh (kapasitas {capacity} tempat tidur)",
            "RES-401",
        )


class EquipmentUnavailableError(ResourceError):
    def __init__(self, kind: str, ward_name: str) -> None:
        super().__init__(
            f"Alat '{kind}' tidak tersedia di bangsal {ward_name}", "RES-402"
        )


class DoctorOverloadError(ResourceError):
    def __init__(self, doctor_name: str, limit: int) -> None:
        super().__init__(
            f"dr. {doctor_name} sudah menangani {limit} pasien (batas maksimum)",
            "RES-403",
        )


class StaffRoleError(ResourceError):
    def __init__(self, staff_name: str, role: str) -> None:
        super().__init__(
            f"{staff_name} berperan sebagai {role}, bukan dokter penanggung jawab",
            "RES-404",
        )


# --- Kesalahan status rawat inap & penyimpanan -----------------------------
class AdmissionStateError(HospitalError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "ADM-501")


class StorageError(HospitalError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "STO-601")


def format_rupiah(value: float) -> str:
    return _rp(value)
