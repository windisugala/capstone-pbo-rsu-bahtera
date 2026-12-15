"""Pengujian otomatis end-to-end (Hari 13)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from exceptions.custom_exceptions import (  # noqa: E402
    DoctorOverloadError,
    EquipmentUnavailableError,
    HospitalError,
    InvalidAgeError,
    InvalidDaysError,
    InvalidMeasurementError,
    InvalidRateError,
    InvalidRecordError,
    InvalidShiftError,
    RecordLockedError,
    StorageError,
    WardFullError,
)
from models.base import MedicalStaff  # noqa: E402
from models.domain import Doctor, HospitalWard, Nurse, Patient  # noqa: E402
from models.services import HospitalService  # noqa: E402
from storage.persistence import JsonStore  # noqa: E402


class DomainTests(unittest.TestCase):
    def test_abstract_class_cannot_be_instantiated(self) -> None:
        with self.assertRaises(TypeError):
            MedicalStaff("X", "Tes")  # type: ignore[abstract]

    def test_polymorphic_allowance(self) -> None:
        self.assertEqual(Doctor("D", "A", "Umum")
                         .calculate_shift_allowance(8), 600_000)
        self.assertEqual(Doctor("D", "B", "Bedah")
                         .calculate_shift_allowance(8, True), 1_080_000)
        self.assertEqual(Nurse("N", "C").calculate_shift_allowance(10), 385_000)

    def test_invalid_shift_hours(self) -> None:
        with self.assertRaises(InvalidShiftError):
            Nurse("N", "C").calculate_shift_allowance(30)

    def test_encapsulation_and_locked_history(self) -> None:
        p = Patient("P1", "Tes", 30, 100_000)
        p.add_record("Catatan 1")
        with self.assertRaises(RecordLockedError):
            p.medical_history = []
        with self.assertRaises(AttributeError):
            p.medical_history.append("x")  # type: ignore[attr-defined]
        p.medical_history = ["Catatan 1", "Catatan 2"]
        self.assertEqual(len(p.medical_history), 2)
        self.assertFalse(hasattr(p, "__daily_rate"))

    def test_validation(self) -> None:
        with self.assertRaises(InvalidRateError):
            Patient("P1", "Tes", 30, -5)
        with self.assertRaises(InvalidAgeError):
            Patient("P1", "Tes", 200, 1000)
        with self.assertRaises(InvalidRecordError):
            Patient("P1", "Tes", 30, 1000).add_record("   ")

    def test_static_and_class_methods(self) -> None:
        self.assertEqual(Patient.calculate_bmi(70, 175), 22.9)
        self.assertEqual(Patient.bmi_category(22.9), "Normal")
        with self.assertRaises(InvalidMeasurementError):
            Patient.calculate_bmi(70, 0)
        er = Patient.register_emergency_patient("P9", "Tanpa Identitas", 40)
        self.assertEqual(er.triage, "KRITIS")
        self.assertEqual(er.daily_rate, Patient.EMERGENCY_RATE)

    def test_composition_equipment_created_by_ward(self) -> None:
        ward = HospitalWard("W", "Uji", 1, 1.0, [("Vent", "VENT")])
        self.assertEqual(len(ward.equipment), 1)
        ward.reserve_equipment("VENT")
        with self.assertRaises(EquipmentUnavailableError):
            ward.reserve_equipment("VENT")


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.service = HospitalService(JsonStore(Path(self._dir.name) / "d.json"))
        self.service.seed_defaults()

    def tearDown(self) -> None:
        self._dir.cleanup()

    def test_admit_and_discharge_cost(self) -> None:
        r = self.service.admit_patient("P001", "D01", "W01")
        self.assertTrue(r.success)
        self.assertEqual(self.service.get_ward("W01").occupied, 1)
        out = self.service.discharge_patient("ADM-0001", 3)
        self.assertEqual(out.cost, 900_000)
        self.assertEqual(self.service.get_ward("W01").occupied, 0)

    def test_equipment_failure_rolls_back_bed(self) -> None:
        r = self.service.admit_patient("P001", "D01", "W02", "VENTILATOR")
        self.assertFalse(r.success)
        self.assertEqual(self.service.get_ward("W02").occupied, 0)

    def test_ward_full(self) -> None:
        self.service.admit_patient("P001", "D02", "W03")
        self.service.admit_patient("P002", "D02", "W03")
        r = self.service.admit_patient("P003", "D02", "W03")
        self.assertFalse(r.success)
        self.assertIn("penuh", r.message)
        with self.assertRaises(WardFullError):
            ward = self.service.get_ward("W03")
            ward.admit_bed()

    def test_nurse_cannot_be_attending(self) -> None:
        r = self.service.admit_patient("P001", "N01", "W01")
        self.assertFalse(r.success)

    def test_double_admission_blocked(self) -> None:
        self.service.admit_patient("P001", "D01", "W01")
        self.assertFalse(self.service.admit_patient("P001", "D01", "W01").success)

    def test_doctor_overload(self) -> None:
        for _ in range(2):
            self.service.register_emergency("Pasien", 30, "BERAT")
        for pid in ("P001", "P002", "P003"):
            self.assertTrue(self.service.admit_patient(pid, "D01", "W01").success)
        r = self.service.admit_patient("P004", "D01", "W04")
        self.assertFalse(r.success)
        self.assertIn("batas maksimum", r.message)
        self.assertTrue(issubclass(DoctorOverloadError, HospitalError))

    def test_invalid_days(self) -> None:
        self.service.admit_patient("P001", "D01", "W01")
        self.assertFalse(self.service.discharge_patient("ADM-0001", 0).success)
        with self.assertRaises(InvalidDaysError):
            self.service.get_admission("ADM-0001").calculate_cost(-1)

    def test_persistence_round_trip(self) -> None:
        self.service.admit_patient("P002", "D02", "W03", "VENTILATOR")
        fresh = HospitalService(JsonStore(self.service._store.path))
        fresh.load()
        self.assertEqual(fresh.get_ward("W03").occupied, 1)
        self.assertIn("VENTILATOR 1/2", fresh.get_ward("W03").equipment_summary())
        self.assertEqual(fresh.get_admission("ADM-0001").patient.name, "Deflo")

    def test_corrupt_file_raises_storage_error(self) -> None:
        path = self.service._store.path
        path.write_text("{bukan json", encoding="utf-8")
        with self.assertRaises(StorageError):
            HospitalService(JsonStore(path)).load()


if __name__ == "__main__":
    unittest.main(verbosity=2)
