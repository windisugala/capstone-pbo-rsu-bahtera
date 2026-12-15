"""Titik masuk: Sistem Alokasi Sumber Daya RSU Bahtera Manado."""

from __future__ import annotations

from exceptions.custom_exceptions import HospitalError, StorageError
from models.domain import Patient
from models.services import HospitalService
from storage.persistence import JsonStore

LINE = "=" * 64


def rp(value: float) -> str:
    return f"Rp{value:,.0f}".replace(",", ".")


# --- masukan aman -----------------------------------------------------------
def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print("\n(input selesai, keluar)")
        raise SystemExit(0) from None


def ask_number(prompt: str) -> float | None:
    text = ask(prompt)
    try:
        return float(text.replace(",", "."))
    except ValueError:
        print(f"  ! '{text}' bukan angka.")
        return None


def ask_int(prompt: str) -> int | None:
    value = ask_number(prompt)
    if value is None:
        return None
    if value != int(value):
        print(f"  ! {value:g} bukan bilangan bulat.")
        return None
    return int(value)


# --- tampilan -----------------------------------------------------------------
def show_banner() -> None:
    print(f"\n{LINE}")
    print("  RSU BAHTERA MANADO - Alokasi Sumber Daya Rumah Sakit")
    print(LINE)


def show_patients(service: HospitalService) -> None:
    print(f"\n{'ID':<6}{'Nama':<18}{'Usia':>5}{'BMI':>7}  {'Triase':<8}"
          f"{'Tarif/hari':>12}  Status")
    print("-" * 70)
    for p in service.patients.values():
        bmi = p.bmi()
        status = "Dirawat" if service.is_admitted(p.patient_id) else "-"
        print(f"{p.patient_id:<6}{p.name:<18}{p.age:>5}"
              f"{(f'{bmi:.1f}' if bmi else '-'):>7}  {p.triage:<8}"
              f"{rp(p.daily_rate):>12}  {status}")


def show_staff(service: HospitalService) -> None:
    print(f"\n{'ID':<6}{'Nama':<10}{'Peran':<22}{'Pasien aktif':>13}")
    print("-" * 51)
    for s in service.staff.values():
        print(f"{s.staff_id:<6}{s.name:<10}{s.role_title():<22}"
              f"{service.doctor_load(s.staff_id):>13}")


def show_wards(service: HospitalService) -> None:
    print(f"\n{'ID':<6}{'Bangsal':<22}{'Bed':>6}{'Faktor':>8}  Alat (bebas/total)")
    print("-" * 74)
    for w in service.wards.values():
        print(f"{w.ward_id:<6}{w.name:<22}{f'{w.occupied}/{w.capacity}':>6}"
              f"{f'x{w.rate_factor:g}':>8}  {w.equipment_summary()}")


# --- alur interaktif --------------------------------------------------------
def emergency_flow(service: HospitalService) -> None:
    name = ask("Nama pasien (IGD): ")
    age = ask_int("Perkiraan usia: ")
    if not name or age is None:
        print("  ! Pendaftaran darurat dibatalkan.")
        return
    print("Triase: 1) KRITIS  2) BERAT  3) SEDANG")
    triage = {"1": "KRITIS", "2": "BERAT", "3": "SEDANG"}.get(ask("Pilih: "), "")
    try:
        patient = service.register_emergency(name, age, triage)
    except HospitalError as exc:
        print(f"  ! {exc}")
    else:
        print(f"  Terdaftar: {patient.patient_id} {patient.name}, "
              f"triase {patient.triage}, tarif {rp(patient.daily_rate)}/hari")


def admit_flow(service: HospitalService) -> None:
    show_patients(service)
    show_staff(service)
    show_wards(service)
    pid = ask("\nID pasien: ")
    did = ask("ID dokter penanggung jawab: ")
    wid = ask("ID bangsal: ")
    kind = ask("Alat khusus (kosong = tidak perlu): ").upper() or None
    result = service.admit_patient(pid, did, wid, kind)
    mark = "+" if result.success else "X"
    print(f"\n  {mark} {result.message}")


def discharge_flow(service: HospitalService) -> None:
    active = [a for a in service.admissions.values() if a.status == "AKTIF"]
    if not active:
        print("\nTidak ada pasien yang sedang dirawat.")
        return
    for a in active:
        print(f"  {a.admission_id}  {a.patient.name:<12}{a.ward.name}")
    aid = ask("\nID rawat inap: ")
    days = ask_int("Lama rawat (hari): ")
    if days is None:
        return
    result = service.discharge_patient(aid, days)
    if result.success:
        print(f"\n  + {result.message}. Total biaya: {rp(result.cost)}")
    else:
        print(f"\n  X {result.message}")


def record_flow(service: HospitalService) -> None:
    pid = ask("ID pasien: ")
    try:
        patient = service.get_patient(pid)
        print(f"Riwayat {patient.name}:")
        for note in patient.medical_history:
            print(f"  - {note}")
        sid = ask("ID tenaga medis penulis: ")
        service.add_medical_record(pid, sid, ask("Catatan baru: "))
    except HospitalError as exc:
        print(f"  ! {exc}")
    else:
        print("  + Catatan ditambahkan ke rekam medis")


def bmi_flow(service: HospitalService) -> None:
    weight = ask_number("Berat badan (kg): ")
    height = ask_number("Tinggi badan (cm): ")
    if weight is None or height is None:
        return
    try:
        value = Patient.calculate_bmi(weight, height)
    except HospitalError as exc:
        print(f"  ! {exc}")
    else:
        print(f"  BMI = {value} ({Patient.bmi_category(value)})")


def allowance_flow(service: HospitalService) -> None:
    hours = ask_number("Lama shift (jam): ")
    if hours is None:
        return
    night = ask("Shift malam? (y/n): ").lower() == "y"
    try:
        rows = service.allowance_report(hours, night)
    except HospitalError as exc:
        print(f"  ! {exc}")
        return
    print(f"\n{'Nama':<10}{'Peran':<22}{'Tunjangan':>14}")
    print("-" * 46)
    for staff, amount in rows:
        print(f"{staff.name:<10}{staff.role_title():<22}{rp(amount):>14}")


def report_flow(service: HospitalService) -> None:
    s = service.summary()
    print("\n--- Ringkasan Rumah Sakit ---")
    print(f"  Pasien sedang dirawat : {s['active']}")
    print(f"  Pasien sudah pulang   : {s['discharged']}")
    print(f"  Tempat tidur terpakai : {s['beds_used']}/{s['beds_total']}")
    print(f"  Pendapatan perawatan  : {rp(s['revenue'])}")
    print("--- Rawat Inap ---")
    for a in service.admissions.values():
        print(f"  {a.admission_id} {a.patient.name:<12}{a.ward.name:<20}{a.status}")
    print("--- 5 Log Terakhir ---")
    for line in service.audit_log[-5:]:
        print(f"  {line}")


def build_service() -> HospitalService:
    store = JsonStore()
    service = HospitalService(store)
    try:
        service.load()
    except StorageError as exc:
        print(f"Info: {exc}")
        backup = store.backup_corrupt()
        if backup:
            print(f"Berkas lama dicadangkan ke {backup.name}")
        print("Membuat data awal rumah sakit...")
        service.seed_defaults()
    return service


MENU = ("1.Pasien 2.Staf 3.Bangsal 4.Pasien IGD 5.Rawat Inap 6.Pulang\n"
        "7.Rekam Medis 8.BMI 9.Tunjangan 10.Laporan 11.Reset 0.Keluar")


def main() -> None:
    service = build_service()
    actions = {
        "1": show_patients, "2": show_staff, "3": show_wards,
        "4": emergency_flow, "5": admit_flow, "6": discharge_flow,
        "7": record_flow, "8": bmi_flow, "9": allowance_flow,
        "10": report_flow,
    }
    show_banner()
    while True:
        print(f"\n{MENU}")
        choice = ask("Pilih menu: ")
        if choice == "0":
            print("Terima kasih. Data tersimpan otomatis.")
            break
        if choice == "11":
            service.seed_defaults()
            print("Data dikembalikan ke kondisi awal.")
        elif choice in actions:
            actions[choice](service)
        else:
            print("  ! Menu tidak dikenal.")


if __name__ == "__main__":
    main()
