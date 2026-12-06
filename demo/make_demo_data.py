"""
Create a demo vault for Diary of Chitragupta, filled with made-up records.

Every name, number and address below is invented. None of it refers to a
real person, account or property.

Usage:
    python demo/make_demo_data.py              # writes to demo/data/
    python demo/make_demo_data.py --out data   # writes where the app looks (fresh clone only)

The script refuses to write into a folder that already contains files, so it
can never overwrite or mix with an existing vault.

Demo master password: Demo@Chitragupta2026
"""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app import store  # noqa: E402

DEMO_PASSWORD = "Demo@Chitragupta2026"


def point_store_at(folder: Path):
    """Redirect the storage layer to `folder` instead of the app's real data folder."""
    store.DATA_DIR = folder
    store.DB_PATH = folder / "diary.db"
    store.SALT_PATH = folder / "salt.bin"
    store.VERIFIER_PATH = folder / "verifier.bin"


def fill(vault: "store.VaultStore"):
    # --- Depository accounts ---
    acc_a = vault.add_account({
        "institution": "Sunrise Co-operative Bank", "branch": "Lakeview Road",
        "ifsc_code": "SUNR0001234", "account_holder": "Arjun Demo",
        "account_number": "100200300400", "customer_id": "CUST0001",
        "login_id": "arjun.demo", "login_password": "DemoLogin#1",
        "transaction_password": "DemoTxn#1", "m_pin": "1111", "t_pin": "2222",
        "atm_pin": "3333", "nominee": "Meera Demo",
    })
    acc_b = vault.add_account({
        "institution": "Riverside National Bank", "branch": "Old Market",
        "ifsc_code": "RIVN0005678", "account_holder": "Meera Demo",
        "account_number": "900800700600", "customer_id": "CUST0002",
        "login_id": "meera.demo", "login_password": "DemoLogin#2",
        "transaction_password": "DemoTxn#2", "m_pin": "4444", "t_pin": "5555",
        "atm_pin": "6666", "nominee": "Arjun Demo",
    })
    vault.add_account({
        "institution": "Example Post Office", "branch": "Central",
        "account_holder": "Kavya Demo", "account_number": "PO-000111222",
        "nominee": "Meera Demo",
    })

    # --- Properties ---
    vault.add_property({
        "name": "Green Leaf Villa", "owner": "Arjun Demo",
        "address": "12 Sample Lane, Demo Nagar", "road_name": "Sample Lane",
        "holding_no": "H-101", "ward_no": "7", "deed_no": "D-2020-0001",
        "registration_no": "R-0001", "registration_date": "2020-04-15",
        "mutation_date": "2020-09-01", "mouza": "Demopur", "jl_no": "42",
        "khatian": "K-15", "dag_no": "D-88",
    })
    vault.add_property({
        "name": "Blue Door Shop", "owner": "Meera Demo",
        "address": "5 Example Market, Testville", "road_name": "Example Market",
        "holding_no": "H-202", "ward_no": "3", "deed_no": "D-2018-0042",
        "registration_no": "R-0042", "registration_date": "2018-01-20",
        "mouza": "Testgram", "jl_no": "17", "khatian": "K-3", "dag_no": "D-12",
    })

    # --- Leases (rent split 60/40 between the two demo accounts) ---
    vault.add_rental({
        "property_name": "Imaginary Traders Pvt Ltd", "lessee_name": "Imaginary Traders Pvt Ltd",
        "start_date": "2024-04-01", "tenure": "5 years", "tenure_end": "2029-03-31",
        "monthly_rent": "25000", "escalation_percent": "5",
        "next_increment_date": "2027-04-01", "area": "800 sq ft", "advance_paid": "150000",
        "deposits": [
            {"holder_name": "Arjun Demo", "account_id": acc_a, "share_percent": 60},
            {"holder_name": "Meera Demo", "account_id": acc_b, "share_percent": 40},
        ],
    })
    vault.add_rental({
        "property_name": "Placeholder Pharmacy", "lessee_name": "Placeholder Pharmacy",
        "start_date": "2025-01-01", "tenure": "3 years", "tenure_end": "2027-12-31",
        "monthly_rent": "12000", "escalation_percent": "4",
        "next_increment_date": "2027-01-01", "area": "350 sq ft", "advance_paid": "50000",
        "deposits": [{"holder_name": "Meera Demo", "account_id": acc_b, "share_percent": 100}],
    })

    # --- Investments ---
    for inv in [
        {"investment_type": "LIC", "principal_amount": "50000", "in_name": "Arjun Demo",
         "branch": "Demo Nagar", "reg_account_no": "LIC-DEMO-0001",
         "issue_date": "2015-06-01", "maturity_date": "2035-06-01", "maturity_amount": "180000"},
        {"investment_type": "NSC", "principal_amount": "20000", "in_name": "Meera Demo",
         "branch": "Example Post Office", "reg_account_no": "NSC-DEMO-0002",
         "issue_date": "2022-03-10", "maturity_date": "2027-03-10", "maturity_amount": "29000"},
        {"investment_type": "FD", "principal_amount": "100000", "in_name": "Kavya Demo",
         "branch": "Sunrise Co-operative Bank", "reg_account_no": "FD-DEMO-0003",
         "issue_date": "2025-08-01", "maturity_date": "2028-08-01", "maturity_amount": "123000"},
    ]:
        vault.add_investment(inv)

    # --- Personal vault (member-wise documents) ---
    arjun = vault.add_vault_member({"name": "Arjun Demo", "relation": "Self"})
    meera = vault.add_vault_member({"name": "Meera Demo", "relation": "Spouse"})
    kavya = vault.add_vault_member({"name": "Kavya Demo", "relation": "Daughter"})
    for entry in [
        {"member_id": arjun, "category": "pan", "id_number": "ABCDE1234F", "date_of_birth": "1975-01-01"},
        {"member_id": arjun, "category": "aadhaar", "id_number": "0000 1111 2222"},
        {"member_id": meera, "category": "pan", "id_number": "FGHIJ5678K", "date_of_birth": "1978-02-02"},
        {"member_id": meera, "category": "passport", "id_number": "Z0000001",
         "issue_date": "2019-05-05", "expiry_date": "2029-05-04"},
        {"member_id": kavya, "category": "voter", "id_number": "VOT0000001"},
        {"member_id": kavya, "category": "other", "other_category_label": "Library card",
         "id_number": "LIB-0042", "username": "kavya.demo", "password": "DemoPass#3", "pin": "7777"},
    ]:
        vault.add_vault_entry(entry)

    # --- Electricity meters ---
    vault.add_meter({
        "property_name": "Arjun Demo", "installation_no": "INST-0001", "meter_no": "MTR-0001",
        "meter_provided_to": "Green Leaf Villa", "consumer_id": "CON-0001",
        "discom_office": "Demo Nagar Office", "deposit_amount": "3000",
    })
    vault.add_meter({
        "property_name": "Meera Demo", "installation_no": "INST-0002", "meter_no": "MTR-0002",
        "meter_provided_to": "Blue Door Shop", "consumer_id": "CON-0002",
        "discom_office": "Testville Office", "deposit_amount": "4500",
    })


def main():
    parser = argparse.ArgumentParser(description="Create a demo vault with made-up data.")
    parser.add_argument("--out", default=str(PROJECT_ROOT / "demo" / "data"),
                        help="Folder to create (must not exist or be empty). Default: demo/data")
    args = parser.parse_args()

    out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"Refusing to write: {out} already contains files. Choose an empty or new folder.")
    out.mkdir(parents=True, exist_ok=True)

    point_store_at(out)
    vault = store.VaultStore(DEMO_PASSWORD)
    try:
        fill(vault)
        counts = vault.record_counts()
    finally:
        vault.close()

    print(f"Demo vault created in: {out}")
    print("Records:", ", ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"Master password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
