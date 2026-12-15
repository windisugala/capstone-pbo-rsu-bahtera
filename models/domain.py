"""Kelas konkret domain: tenaga medis, pasien, bangsal, dan rawat inap."""

from __future__ import annotations

from typing import Any, Self

from exceptions.custom_exceptions import (
    EquipmentUnavailableError,
    InvalidAgeError,
    InvalidDaysError,
    InvalidMeasurementError,
    InvalidRateError,
    InvalidRecordError,
    RecordLockedError,
    WardFullError,
)
from models.base import MedicalStaff


# ===========================================================================
# Tenaga medis (Inheritance + overriding metode abstrak)
# ===========================================================================
class Doctor(MedicalStaff):
    HOURLY_RATE: float = 75_000
    VISIT_FEE: float = 50_000
    MAX_PATIENTS: int = 3

    def __init__(
        self, staff_id: str, name: str, specialization: str = "Umum"
    ) -> None:
        super().__init__(staff_id, name)
        self.specialization: str = specialization

    def calculate_shift_allowance(
        self, shift_hours: float, is_night: bool = False
    ) -> float:
        self.check_hours(shift_hours)
        pay = shift_hours * self.HOURLY_RATE
        if is_night:
            pay *= 1.5
        if self.specialization != "Umum":
            pay *= 1.2  # tunjangan spesialis
        return round(pay)

    def role_title(self) -> str:
        return f"dr. ({self.specialization})"

    def to_dict(self) -> dict[str, Any]:
        return {"type": "doctor", "staff_id": self.staff_id, "name": self.name,
                "specialization": self.specialization}


class Nurse(MedicalStaff):
    HOURLY_RATE: float = 35_000
    REGULAR_HOURS: int = 8

    def __init__(self, staff_id: str, name: str, unit: str = "Bangsal") -> None:
        super().__init__(staff_id, name)
        self.unit: str = unit

    def calculate_shift_allowance(
        self, shift_hours: float, is_night: bool = False
    ) -> float:
        self.check_hours(shift_hours)
        regular = min(shift_hours, self.REGULAR_HOURS)
        overtime = max(shift_hours - self.REGULAR_HOURS, 0)
        pay = regular * self.HOURLY_RATE + overtime * self.HOURLY_RATE * 1.5
        if is_night:
            pay *= 1.25
        return round(pay)

    def role_title(self) -> str:
        return f"Ns. ({self.unit})"

    def to_dict(self) -> dict[str, Any]:
        return {"type": "nurse", "staff_id": self.staff_id, "name": self.name,
                "unit": self.unit}


def staff_from_dict(data: dict[str, Any]) -> MedicalStaff:
    """Pabrik sederhana untuk membaca staf dari JSON."""
    if data["type"] == "doctor":
        return Doctor(data["staff_id"], data["name"], data["specialization"])
    return Nurse(data["staff_id"], data["name"], data["unit"])


# ===========================================================================
# Patient
# ===========================================================================
class Patient:
    """Pasien; rekam medis dan tarif perawatan dilindungi (private)."""

    EMERGENCY_RATE: float = 500_000
    TRIAGE_LEVELS: tuple[str, ...] = ("STABIL", "SEDANG", "BERAT", "KRITIS")

    def __init__(
        self,
        patient_id: str,
        name: str,
        age: int,
        daily_rate: float,
        weight_kg: float | None = None,
        height_cm: float | None = None,
        triage: str = "STABIL",
    ) -> None:
        self.patient_id: str = patient_id
        self.name: str = name
        self.weight_kg: float | None = weight_kg
        self.height_cm: float | None = height_cm
        self.triage: str = triage
        self.__age: int = 0
        self.__daily_rate: float = 0.0
        self.__medical_history: list[str] = []
        self.age = age
        self.daily_rate = daily_rate

    # --- static method ---------------------------------------------------
    @staticmethod
    def calculate_bmi(weight_kg: float, height_cm: float) -> float:
        """Indeks massa tubuh = berat / tinggi(m)^2."""
        if weight_kg <= 0 or height_cm <= 0:
            raise InvalidMeasurementError(weight_kg, height_cm)
        return round(weight_kg / (height_cm / 100) ** 2, 1)

    @staticmethod
    def bmi_category(bmi: float) -> str:
        if bmi < 18.5:
            return "Kurus"
        if bmi < 25:
            return "Normal"
        if bmi < 30:
            return "Gemuk"
        return "Obesitas"

    # --- getter & setter terkunci ---------------------------------------
    @property
    def age(self) -> int:
        return self.__age

    @age.setter
    def age(self, value: int) -> None:
        if not isinstance(value, int) or not 0 <= value <= 120:
            raise InvalidAgeError(value)
        self.__age = value

    @property
    def daily_rate(self) -> float:
        return self.__daily_rate

    @daily_rate.setter
    def daily_rate(self, value: float) -> None:
        if not isinstance(value, (int, float)) or value <= 0:
            raise InvalidRateError(value)
        self.__daily_rate = float(value)

    @property
    def medical_history(self) -> tuple[str, ...]:
        return tuple(self.__medical_history)  # salinan: tidak bisa diubah luar

    @medical_history.setter
    def medical_history(self, records: list[str]) -> None:
        """Terkunci: boleh menambah catatan, tidak boleh menghapus/mengubah."""
        current = self.__medical_history
        if list(records[: len(current)]) != current:
            raise RecordLockedError()
        for note in records[len(current):]:
            self.add_record(note)

    # --- instance method -------------------------------------------------
    def add_record(self, note: str, author: str = "") -> None:
        if not isinstance(note, str) or not note.strip():
            raise InvalidRecordError()
        prefix = f"[{author}] " if author else ""
        self.__medical_history.append(prefix + note.strip())

    def bmi(self) -> float | None:
        if self.weight_kg is None or self.height_cm is None:
            return None
        return self.calculate_bmi(self.weight_kg, self.height_cm)

    def to_dict(self) -> dict[str, Any]:
        return {
            "patient_id": self.patient_id, "name": self.name, "age": self.__age,
            "daily_rate": self.__daily_rate, "weight_kg": self.weight_kg,
            "height_cm": self.height_cm, "triage": self.triage,
            "medical_history": list(self.__medical_history),
        }

    # --- class method (alternative constructor) -------------------------
    @classmethod
    def register_emergency_patient(
        cls, patient_id: str, name: str, estimated_age: int,
        triage: str = "KRITIS",
    ) -> Self:
        """Pendaftaran cepat IGD: tarif darurat, data tubuh menyusul."""
        if triage not in cls.TRIAGE_LEVELS:
            triage = "BERAT"
        patient = cls(patient_id, name, estimated_age, cls.EMERGENCY_RATE,
                      triage=triage)
        patient.add_record(f"Pasien masuk lewat IGD, triase {triage}")
        return patient

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        patient = cls(
            data["patient_id"], data["name"], data["age"], data["daily_rate"],
            data.get("weight_kg"), data.get("height_cm"),
            data.get("triage", "STABIL"),
        )
        for note in data.get("medical_history", []):
            patient.add_record(note)
        return patient

    def __repr__(self) -> str:
        return f"Patient({self.patient_id}, {self.name})"


# ===========================================================================
# Bangsal & peralatan
# ===========================================================================
class MedicalEquipment:
    """Alat medis. Dibuat oleh HospitalWard sendiri (Composition)."""

    def __init__(self, name: str, kind: str, in_use: bool = False) -> None:
        self.name: str = name
        self.kind: str = kind
        self.in_use: bool = in_use

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "kind": self.kind, "in_use": self.in_use}


class HospitalWard:
    """Bangsal. Peralatan dibuat di konstruktor dan hidup selama bangsal ada."""

    def __init__(
        self, ward_id: str, name: str, capacity: int, rate_factor: float,
        equipment_specs: list[tuple[str, str]],
    ) -> None:
        self.ward_id: str = ward_id
        self.name: str = name
        self.capacity: int = capacity
        self.rate_factor: float = rate_factor
        self._equipment: list[MedicalEquipment] = [   # composition
            MedicalEquipment(n, k) for n, k in equipment_specs
        ]
        self.__occupied: int = 0

    @property
    def occupied(self) -> int:
        return self.__occupied

    @property
    def available_beds(self) -> int:
        return self.capacity - self.__occupied

    @property
    def equipment(self) -> tuple[MedicalEquipment, ...]:
        return tuple(self._equipment)

    def admit_bed(self) -> None:
        if self.__occupied >= self.capacity:
            raise WardFullError(self.name, self.capacity)
        self.__occupied += 1

    def release_bed(self) -> None:
        self.__occupied = max(self.__occupied - 1, 0)

    def reserve_equipment(self, kind: str) -> MedicalEquipment:
        for item in self._equipment:
            if item.kind == kind and not item.in_use:
                item.in_use = True
                return item
        raise EquipmentUnavailableError(kind, self.name)

    def release_equipment(self, kind: str) -> None:
        for item in self._equipment:
            if item.kind == kind and item.in_use:
                item.in_use = False
                return

    def equipment_summary(self) -> str:
        kinds = sorted({e.kind for e in self._equipment})
        parts = []
        for k in kinds:
            total = sum(e.kind == k for e in self._equipment)
            free = sum(e.kind == k and not e.in_use for e in self._equipment)
            parts.append(f"{k} {free}/{total}")
        return ", ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ward_id": self.ward_id, "name": self.name,
            "capacity": self.capacity, "rate_factor": self.rate_factor,
            "occupied": self.__occupied,
            "equipment": [e.to_dict() for e in self._equipment],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        ward = cls(data["ward_id"], data["name"], data["capacity"],
                   data["rate_factor"], [])
        ward._equipment = [
            MedicalEquipment(e["name"], e["kind"], e["in_use"])
            for e in data["equipment"]
        ]
        ward.__occupied = data["occupied"]
        return ward


# ===========================================================================
# Rawat inap (Aggregation: Patient, Doctor, HospitalWard dari luar)
# ===========================================================================
class PatientAdmission:
    ACTIVE, DISCHARGED = "AKTIF", "PULANG"
    EQUIPMENT_FEE: float = 100_000

    def __init__(
        self, admission_id: str, patient: Patient, doctor: Doctor,
        ward: HospitalWard, equipment_kind: str | None = None,
    ) -> None:
        self.admission_id: str = admission_id
        self.patient: Patient = patient          # aggregation
        self.doctor: Doctor = doctor             # aggregation
        self.ward: HospitalWard = ward           # aggregation
        self.equipment_kind: str | None = equipment_kind
        self.status: str = self.ACTIVE
        self.days: int = 0
        self.total_cost: float = 0.0

    def calculate_cost(self, days: int) -> float:
        if not isinstance(days, int) or days < 1:
            raise InvalidDaysError(days)
        per_day = self.patient.daily_rate * self.ward.rate_factor
        per_day += Doctor.VISIT_FEE
        if self.equipment_kind:
            per_day += self.EQUIPMENT_FEE
        return per_day * days

    def to_dict(self) -> dict[str, Any]:
        return {
            "admission_id": self.admission_id,
            "patient_id": self.patient.patient_id,
            "doctor_id": self.doctor.staff_id,
            "ward_id": self.ward.ward_id,
            "equipment_kind": self.equipment_kind,
            "status": self.status, "days": self.days,
            "total_cost": self.total_cost,
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], patients: dict[str, Patient],
        staff: dict[str, MedicalStaff], wards: dict[str, HospitalWard],
    ) -> Self:
        doctor = staff[data["doctor_id"]]
        adm = cls(data["admission_id"], patients[data["patient_id"]],
                  doctor, wards[data["ward_id"]],  # type: ignore[arg-type]
                  data["equipment_kind"])
        adm.status = data["status"]
        adm.days = data["days"]
        adm.total_cost = data["total_cost"]
        return adm
