"""Service layer: mengoordinasikan pasien, tenaga medis, bangsal, rawat inap."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from exceptions.custom_exceptions import (
    AdmissionNotFoundError,
    AdmissionStateError,
    DoctorOverloadError,
    HospitalError,
    PatientNotFoundError,
    StaffNotFoundError,
    StaffRoleError,
    StorageError,
    WardNotFoundError,
)
from models.base import MedicalStaff
from models.domain import (
    Doctor,
    HospitalWard,
    Nurse,
    Patient,
    PatientAdmission,
    staff_from_dict,
)
from storage.persistence import JsonStore

MAX_LOG = 50


@dataclass(frozen=True)
class ActionResult:
    success: bool
    message: str
    cost: float = 0.0


class HospitalService:
    """Otak aplikasi. Menerima JsonStore dari luar (Aggregation)."""

    def __init__(self, store: JsonStore) -> None:
        self._store: JsonStore = store
        self.patients: dict[str, Patient] = {}
        self.staff: dict[str, MedicalStaff] = {}
        self.wards: dict[str, HospitalWard] = {}
        self.admissions: dict[str, PatientAdmission] = {}
        self.audit_log: list[str] = []

    # --- memuat & menyimpan ---------------------------------------------
    def load(self) -> None:
        data = self._store.load()
        self.patients = {p["patient_id"]: Patient.from_dict(p)
                         for p in data.get("patients", [])}
        self.staff = {s["staff_id"]: staff_from_dict(s)
                      for s in data.get("staff", [])}
        self.wards = {w["ward_id"]: HospitalWard.from_dict(w)
                      for w in data.get("wards", [])}
        self.admissions = {
            a["admission_id"]: PatientAdmission.from_dict(
                a, self.patients, self.staff, self.wards)
            for a in data.get("admissions", [])
        }
        self.audit_log = list(data.get("audit_log", []))

    def save(self) -> None:
        self._store.save({
            "patients": [p.to_dict() for p in self.patients.values()],
            "staff": [s.to_dict() for s in self.staff.values()],  # type: ignore
            "wards": [w.to_dict() for w in self.wards.values()],
            "admissions": [a.to_dict() for a in self.admissions.values()],
            "audit_log": self.audit_log[-MAX_LOG:],
        })

    def seed_defaults(self) -> None:
        """Data awal RSU Bahtera Manado."""
        self.staff = {
            "D01": Doctor("D01", "Jessica", "Umum"),
            "D02": Doctor("D02", "Kevin", "Bedah"),
            "N01": Nurse("N01", "Cinta", "Bangsal"),
        }
        people = [
            ("P001", "Jonathan", 34, 250_000, 70, 175),
            ("P002", "Deflo", 52, 300_000, 88, 168),
            ("P003", "Rifky", 27, 250_000, 62, 170),
        ]
        self.patients = {}
        for pid, name, age, rate, w, h in people:
            patient = Patient(pid, name, age, rate, w, h)
            patient.add_record("Pemeriksaan awal pendaftaran", "Admin")
            self.patients[pid] = patient
        oxy = ("Konsentrator Oksigen", "OKSIGEN")
        self.wards = {
            "W01": HospitalWard("W01", "Mawar (Rawat Umum)", 4, 1.0,
                                [("Tensimeter Digital", "TENSI"), oxy, oxy]),
            "W02": HospitalWard("W02", "Melati (VIP)", 2, 2.0, [oxy]),
            "W03": HospitalWard("W03", "ICU", 2, 3.5,
                                [("Ventilator A", "VENTILATOR"),
                                 ("Ventilator B", "VENTILATOR"),
                                 ("Monitor Jantung", "MONITOR")]),
            "W04": HospitalWard("W04", "IGD", 3, 1.5,
                                [("Defibrillator", "DEFIB"), ("EKG", "EKG")]),
        }
        self.admissions = {}
        self.audit_log = []
        self._log("Data awal rumah sakit dibuat")
        self.save()

    # --- pencarian ---------------------------------------------------------
    def get_patient(self, patient_id: str) -> Patient:
        try:
            return self.patients[patient_id.strip().upper()]
        except KeyError:
            raise PatientNotFoundError(patient_id) from None

    def get_staff(self, staff_id: str) -> MedicalStaff:
        try:
            return self.staff[staff_id.strip().upper()]
        except KeyError:
            raise StaffNotFoundError(staff_id) from None

    def get_ward(self, ward_id: str) -> HospitalWard:
        try:
            return self.wards[ward_id.strip().upper()]
        except KeyError:
            raise WardNotFoundError(ward_id) from None

    def get_admission(self, admission_id: str) -> PatientAdmission:
        try:
            return self.admissions[admission_id.strip().upper()]
        except KeyError:
            raise AdmissionNotFoundError(admission_id) from None

    # --- pasien -----------------------------------------------------------
    def register_emergency(self, name: str, age: int, triage: str) -> Patient:
        pid = f"P{len(self.patients) + 1:03d}"
        patient = Patient.register_emergency_patient(pid, name, age, triage)
        self.patients[pid] = patient
        self._log(f"Pasien IGD terdaftar: {pid} {name} ({patient.triage})")
        self._safe_save()
        return patient

    def add_medical_record(self, patient_id: str, staff_id: str, note: str) -> None:
        patient = self.get_patient(patient_id)
        staff = self.get_staff(staff_id)
        patient.add_record(note, staff.name)
        self._log(f"Rekam medis {patient.name} diperbarui oleh {staff.name}")
        self._safe_save()

    def is_admitted(self, patient_id: str) -> bool:
        return any(a.patient.patient_id == patient_id
                   and a.status == PatientAdmission.ACTIVE
                   for a in self.admissions.values())

    def doctor_load(self, doctor_id: str) -> int:
        return sum(a.doctor.staff_id == doctor_id
                   and a.status == PatientAdmission.ACTIVE
                   for a in self.admissions.values())

    # --- alur rawat inap -----------------------------------------------
    def admit_patient(self, patient_id: str, doctor_id: str, ward_id: str,
                      equipment_kind: str | None = None) -> ActionResult:
        """Alur kritis: validasi -> ambil tempat tidur -> reservasi alat."""
        bed_taken = False
        label = "GAGAL"
        try:
            patient = self.get_patient(patient_id)
            doctor = self.get_staff(doctor_id)
            ward = self.get_ward(ward_id)
            if not isinstance(doctor, Doctor):
                raise StaffRoleError(doctor.name, doctor.role_title())
            if self.is_admitted(patient.patient_id):
                raise AdmissionStateError(
                    f"{patient.name} masih dirawat dan belum dipulangkan")
            if self.doctor_load(doctor.staff_id) >= Doctor.MAX_PATIENTS:
                raise DoctorOverloadError(doctor.name, Doctor.MAX_PATIENTS)
            ward.admit_bed()
            bed_taken = True
            if equipment_kind:
                ward.reserve_equipment(equipment_kind)
        except HospitalError as exc:
            if bed_taken:                      # rollback tempat tidur
                ward.release_bed()
            result = ActionResult(False, f"Rawat inap ditolak -> {exc}")
        else:
            adm = PatientAdmission(f"ADM-{len(self.admissions) + 1:04d}",
                                   patient, doctor, ward, equipment_kind)
            self.admissions[adm.admission_id] = adm
            patient.add_record(f"Dirawat di {ward.name}", doctor.name)
            label = adm.admission_id
            result = ActionResult(True, f"Rawat inap {adm.admission_id} berhasil")
        finally:
            self._log(f"Rawat inap {patient_id} -> {ward_id} [{label}]")
            self._safe_save()
        return result

    def discharge_patient(self, admission_id: str, days: int) -> ActionResult:
        cost = 0.0
        try:
            adm = self.get_admission(admission_id)
            if adm.status != PatientAdmission.ACTIVE:
                raise AdmissionStateError(f"{adm.admission_id} sudah dipulangkan")
            cost = adm.calculate_cost(days)
        except HospitalError as exc:
            result = ActionResult(False, f"Pemulangan ditolak -> {exc}")
        else:
            adm.ward.release_bed()
            if adm.equipment_kind:
                adm.ward.release_equipment(adm.equipment_kind)
            adm.status = PatientAdmission.DISCHARGED
            adm.days = days
            adm.total_cost = cost
            adm.patient.add_record(f"Pulang setelah {days} hari rawat",
                                   adm.doctor.name)
            result = ActionResult(True, "Pasien dipulangkan", cost)
        finally:
            self._log(f"Pemulangan {admission_id} {days} hari "
                      f"Rp{cost:,.0f}".replace(",", "."))
            self._safe_save()
        return result

    # --- laporan ---------------------------------------------------------
    def allowance_report(self, hours: float, is_night: bool) -> list[tuple]:
        """Polimorfisme: satu pemanggilan, rumus berbeda per peran."""
        return [(s, s.calculate_shift_allowance(hours, is_night))
                for s in self.staff.values()]

    def summary(self) -> dict[str, Any]:
        done = [a for a in self.admissions.values()
                if a.status == PatientAdmission.DISCHARGED]
        active = [a for a in self.admissions.values()
                  if a.status == PatientAdmission.ACTIVE]
        return {
            "active": len(active), "discharged": len(done),
            "revenue": sum(a.total_cost for a in done),
            "beds_used": sum(w.occupied for w in self.wards.values()),
            "beds_total": sum(w.capacity for w in self.wards.values()),
        }

    # --- internal -----------------------------------------------------------
    def _log(self, text: str) -> None:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.audit_log.append(f"{stamp} | {text}")

    def _safe_save(self) -> None:
        try:
            self.save()
        except StorageError as exc:
            self.audit_log.append(f"PERINGATAN penyimpanan gagal: {exc}")
