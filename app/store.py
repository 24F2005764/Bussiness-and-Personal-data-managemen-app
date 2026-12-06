"""
Encrypted storage layer for Diary of Chitragupta.

Design:
- Plain SQLite for structure (sqlite3, stdlib — no extra native deps to
  install on Windows, unlike SQLCipher which needs a compiled library).
- Sensitive fields (account numbers, passwords, PINs) are individually
  encrypted with Fernet (AES-128-CBC + HMAC, from the `cryptography`
  package) before being written. Non-sensitive fields (institution name,
  property address) stay in plaintext so they remain searchable/sortable.
- The Fernet key is derived from the user's master password via PBKDF2
  with a random per-install salt, so the same password always derives the
  same key. Neither the password nor the raw key is ever stored — only
  the salt (needed to re-derive the key next time) and a verifier hash
  (to check the password is correct before attempting to decrypt).
- The SQLite connection is created with check_same_thread=False and every
  access goes through self._lock. This was NOT theoretical: real browser
  testing showed the frontend firing concurrent requests (e.g. the Home
  screen loads /api/summary and /api/properties at the same time via
  Promise.all), and Werkzeug's dev server can service those on different
  worker threads even when it isn't explicitly configured as multi-
  threaded. Without check_same_thread=False + a lock, that produced a
  real "SQLite objects created in a thread can only be used in that same
  thread" error under testing.
"""

import base64
import hashlib
import os
import sqlite3
import sys
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

def _data_dir() -> Path:
    """Where the vault lives. When packaged as an .exe, the app's own code runs
    from a temporary folder that is deleted on exit, so the data folder must sit
    NEXT TO THE .EXE instead — otherwise every run would start with an empty vault."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    return Path(__file__).parent.parent / "data"


DATA_DIR = _data_dir()
DB_PATH = DATA_DIR / "diary.db"
SALT_PATH = DATA_DIR / "salt.bin"
VERIFIER_PATH = DATA_DIR / "verifier.bin"

SENSITIVE_FIELDS = {
    # "password" is the legacy single-password column: no longer shown or written, but kept
    # (and re-encrypted on a master-password change) so no old data is ever lost.
    "depository_accounts": ["account_number", "customer_id", "login_id", "password",
                            "login_password", "transaction_password", "m_pin", "t_pin", "atm_pin"],
    "investments": ["reg_account_no"],
    "vault_entries": ["username", "password", "pin", "id_number", "date_of_birth"],
}


def _derive_key(master_password: str, salt: bytes) -> bytes:
    raw = hashlib.pbkdf2_hmac("sha256", master_password.encode(), salt, 390_000)
    return base64.urlsafe_b64encode(raw)


class WrongPasswordError(Exception):
    pass


class WeakPasswordError(Exception):
    pass


_COMMON_PASSWORDS = {
    "password", "passw0rd", "p@ssw0rd", "p@ssword", "qwerty", "admin", "welcome",
    "letmein", "iloveyou", "12345678", "123456789", "abc12345",
}


def password_problems(pw: str) -> list:
    """Every rule the master password fails (empty list = strong enough)."""
    problems = []
    if len(pw) < 8:
        problems.append("at least 8 characters")
    if not any(c.isupper() for c in pw):
        problems.append("an uppercase letter")
    if not any(c.islower() for c in pw):
        problems.append("a lowercase letter")
    if not any(c.isdigit() for c in pw):
        problems.append("a number")
    if not any((not c.isalnum()) and not c.isspace() for c in pw):
        problems.append("a special character (such as ! @ # $ %)")
    if pw.lower() in _COMMON_PASSWORDS or len(set(pw)) < 5:
        problems.append("to not be a common or repetitive password")
    return problems


def require_strong_password(pw: str):
    problems = password_problems(pw)
    if problems:
        raise WeakPasswordError("Password needs " + ", ".join(problems) + ".")


class VaultStore:
    def __init__(self, master_password: str):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        first_run = not SALT_PATH.exists()

        if first_run:
            require_strong_password(master_password)  # before anything is written
            salt = os.urandom(16)
            SALT_PATH.write_bytes(salt)
        else:
            salt = SALT_PATH.read_bytes()

        key = _derive_key(master_password, salt)
        self._key = key
        self._fernet = Fernet(key)

        if first_run:
            verifier = self._fernet.encrypt(b"diary-of-chitragupta-ok")
            VERIFIER_PATH.write_bytes(verifier)
        else:
            stored = VERIFIER_PATH.read_bytes()
            try:
                if self._fernet.decrypt(stored) != b"diary-of-chitragupta-ok":
                    raise WrongPasswordError("Incorrect password.")
            except InvalidToken:
                raise WrongPasswordError("Incorrect password.")

        self._lock = threading.RLock()
        self._conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._init_schema()

    def _init_schema(self):
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS depository_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                institution TEXT NOT NULL,
                branch TEXT,
                account_holder TEXT NOT NULL,
                account_number TEXT NOT NULL,
                login_id TEXT,
                password TEXT,
                login_password TEXT,
                transaction_password TEXT,
                m_pin TEXT,
                t_pin TEXT,
                atm_pin TEXT,
                ifsc_code TEXT,
                customer_id TEXT,
                nominee TEXT,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS vault_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                relation TEXT
            );

            CREATE TABLE IF NOT EXISTS vault_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id INTEGER,
                service_name TEXT NOT NULL,
                category TEXT,
                other_category_label TEXT,
                id_number TEXT,
                holder_name TEXT,
                date_of_birth TEXT,
                issue_date TEXT,
                expiry_date TEXT,
                username TEXT,
                password TEXT,
                pin TEXT,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                owner TEXT,
                address TEXT,
                road_name TEXT,
                holding_no TEXT,
                ward_no TEXT,
                deed_no TEXT,
                registration_no TEXT,
                registration_date TEXT,
                mutation_date TEXT,
                mouza TEXT,
                jl_no TEXT,
                khatian TEXT,
                dag_no TEXT,
                area TEXT,
                purchase_value TEXT,
                current_value TEXT,
                photo TEXT,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS rental_agreements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_name TEXT NOT NULL,
                lessee_name TEXT NOT NULL,
                start_date TEXT,
                tenure TEXT,
                tenure_end TEXT,
                monthly_rent TEXT,
                escalation_percent TEXT,
                next_increment_date TEXT,
                security_deposit TEXT,
                area TEXT,
                advance_paid TEXT,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS rental_deposits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rental_id INTEGER NOT NULL,
                holder_name TEXT,
                account_id INTEGER,
                share_percent REAL
            );

            CREATE TABLE IF NOT EXISTS investments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investment_type TEXT NOT NULL,
                principal_amount TEXT,
                in_name TEXT,
                branch TEXT,
                reg_account_no TEXT,
                issue_date TEXT,
                maturity_date TEXT,
                maturity_amount TEXT,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS electricity_meters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_name TEXT NOT NULL,
                installation_no TEXT,
                meter_no TEXT,
                meter_provided_to TEXT,
                consumer_id TEXT,
                discom_office TEXT,
                deposit_amount TEXT,
                notes TEXT
            );
            """
        )
        self._conn.commit()
        self._migrate()

    def _migrate(self):
        """
        CREATE TABLE IF NOT EXISTS only helps brand-new tables — it does
        nothing for a table that already existed under an older schema.
        This adds any columns that later versions of the app introduced,
        so opening an existing database never errors with something like
        "table properties has no column named photo".
        """
        needed_columns = {
            "depository_accounts": [("atm_pin", "TEXT"), ("ifsc_code", "TEXT"), ("customer_id", "TEXT"),
                                    ("login_password", "TEXT"), ("transaction_password", "TEXT")],
            "properties": [
                ("photo", "TEXT"),
                ("road_name", "TEXT"),
                ("holding_no", "TEXT"),
                ("ward_no", "TEXT"),
            ],
            "vault_entries": [
                ("member_id", "INTEGER"),
                ("other_category_label", "TEXT"),
                ("id_number", "TEXT"),
                ("holder_name", "TEXT"),
                ("date_of_birth", "TEXT"),
                ("issue_date", "TEXT"),
                ("expiry_date", "TEXT"),
            ],
            "electricity_meters": [("installation_no", "TEXT"), ("meter_no", "TEXT"), ("meter_provided_to", "TEXT")],
            "rental_agreements": [
                ("area", "TEXT"),
                ("tenure", "TEXT"),
                ("next_increment_date", "TEXT"),
            ],
        }
        for table, columns in needed_columns.items():
            existing_cols = {
                row["name"] for row in self._conn.execute(f"PRAGMA table_info({table})")
            }
            for col_name, col_type in columns:
                if col_name not in existing_cols:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
                    if (table, col_name) == ("depository_accounts", "login_password"):
                        # one time only: an existing single password becomes the Login password
                        self._conn.execute(
                            "UPDATE depository_accounts SET login_password = password "
                            "WHERE password IS NOT NULL")
        self._conn.commit()

    def _enc(self, value):
        if value is None or value == "":
            return None
        return self._fernet.encrypt(value.encode()).decode()

    def _dec(self, value):
        if value is None:
            return ""
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken:
            return "[unreadable]"

    def _row_to_dict(self, table, row):
        d = dict(row)
        for field in SENSITIVE_FIELDS.get(table, []):
            d[field] = self._dec(d[field])
        return d

    # --- Depository accounts ---
    def list_accounts(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM depository_accounts ORDER BY institution"
            ).fetchall()
            return [self._row_to_dict("depository_accounts", r) for r in rows]

    def add_account(self, data: dict):
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO depository_accounts
                   (institution, branch, ifsc_code, account_holder, account_number,
                    customer_id, login_id, login_password, transaction_password,
                    m_pin, t_pin, atm_pin, nominee, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    data.get("institution", ""),
                    data.get("branch") or None,
                    (data.get("ifsc_code") or "").strip().upper() or None,
                    data.get("account_holder", ""),
                    self._enc(data.get("account_number", "")),
                    self._enc(data.get("customer_id")),
                    self._enc(data.get("login_id")),
                    self._enc(data.get("login_password")),
                    self._enc(data.get("transaction_password")),
                    self._enc(data.get("m_pin")),
                    self._enc(data.get("t_pin")),
                    self._enc(data.get("atm_pin")),
                    data.get("nominee") or None,
                    data.get("notes") or None,
                ),
            )
            self._conn.commit()
            return cur.lastrowid

    def _keep(self, table: str, row_id: int, data: dict, keys) -> dict:
        """Fields that were removed from the screens keep their old stored value on edit."""
        row = self._conn.execute(f"SELECT {','.join(keys)} FROM {table} WHERE id=?", (row_id,)).fetchone()
        data = dict(data)
        if row:
            for k in keys:
                if k not in data:
                    data[k] = row[k]
        return data

    def update_account(self, account_id: int, data: dict):
        with self._lock:
            data = self._keep('depository_accounts', account_id, data, ['notes'])
            self._conn.execute(
                """UPDATE depository_accounts SET
                   institution=?, branch=?, ifsc_code=?, account_holder=?, account_number=?,
                   customer_id=?, login_id=?, login_password=?, transaction_password=?, m_pin=?, t_pin=?, atm_pin=?, nominee=?, notes=?
                   WHERE id=?""",
                (
                    data.get("institution", ""),
                    data.get("branch") or None,
                    (data.get("ifsc_code") or "").strip().upper() or None,
                    data.get("account_holder", ""),
                    self._enc(data.get("account_number", "")),
                    self._enc(data.get("customer_id")),
                    self._enc(data.get("login_id")),
                    self._enc(data.get("login_password")),
                    self._enc(data.get("transaction_password")),
                    self._enc(data.get("m_pin")),
                    self._enc(data.get("t_pin")),
                    self._enc(data.get("atm_pin")),
                    data.get("nominee") or None,
                    data.get("notes") or None,
                    account_id,
                ),
            )
            self._conn.commit()

    def delete_account(self, account_id: int):
        with self._lock:
            # Leases that were paying into this account keep the holder's name
            # but lose the link, instead of pointing at an account that's gone.
            self._conn.execute(
                "UPDATE rental_deposits SET account_id=NULL WHERE account_id=?", (account_id,)
            )
            self._conn.execute("DELETE FROM depository_accounts WHERE id=?", (account_id,))
            self._conn.commit()

    # --- Vault entries ---
    _DOC_TITLES = {"pan": "PAN Card", "aadhaar": "Aadhaar Card", "voter": "Voter ID",
                   "ration": "Ration Card", "passport": "Passport"}

    @staticmethod
    def _member_id(data: dict):
        v = data.get("member_id")
        return int(v) if v not in (None, "") else None

    def _entry_title(self, data: dict) -> str:
        """Every entry needs a title in the database; derive it from the document type."""
        t = (data.get("service_name") or "").strip()
        if t:
            return t
        cat = data.get("category") or "other"
        if cat == "other":
            return (data.get("other_category_label") or "Other").strip() or "Other"
        return self._DOC_TITLES.get(cat, cat)

    # --- Vault members ---
    def list_vault_members(self):
        with self._lock:
            rows = self._conn.execute(
                """SELECT m.id, m.name, m.relation,
                          (SELECT COUNT(*) FROM vault_entries e WHERE e.member_id = m.id) AS doc_count
                   FROM vault_members m ORDER BY m.name COLLATE NOCASE"""
            ).fetchall()
            return [dict(r) for r in rows]

    def add_vault_member(self, data: dict):
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Enter the member's name.")
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO vault_members (name, relation) VALUES (?,?)",
                (name, (data.get("relation") or "").strip() or None))
            self._conn.commit()
            return cur.lastrowid

    def update_vault_member(self, member_id: int, data: dict):
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Enter the member's name.")
        with self._lock:
            self._conn.execute("UPDATE vault_members SET name=?, relation=? WHERE id=?",
                               (name, (data.get("relation") or "").strip() or None, member_id))
            self._conn.commit()

    def delete_vault_member(self, member_id: int):
        """Removes the member AND all of their documents (the screen asks first)."""
        with self._lock:
            try:
                self._conn.execute("DELETE FROM vault_entries WHERE member_id=?", (member_id,))
                self._conn.execute("DELETE FROM vault_members WHERE id=?", (member_id,))
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def list_vault_entries(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM vault_entries ORDER BY member_id, category, service_name"
            ).fetchall()
            return [self._row_to_dict("vault_entries", r) for r in rows]

    def add_vault_entry(self, data: dict):
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO vault_entries
                   (member_id, service_name, category, other_category_label, id_number,
                    holder_name, date_of_birth, issue_date, expiry_date,
                    username, password, pin, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    self._member_id(data),
                    self._entry_title(data),
                    data.get("category") or None,
                    data.get("other_category_label") or None,
                    self._enc(data.get("id_number")),
                    data.get("holder_name") or None,
                    self._enc(data.get("date_of_birth")),
                    data.get("issue_date") or None,
                    data.get("expiry_date") or None,
                    self._enc(data.get("username")),
                    self._enc(data.get("password")),
                    self._enc(data.get("pin")),
                    data.get("notes") or None,
                ),
            )
            self._conn.commit()
            return cur.lastrowid

    def update_vault_entry(self, entry_id: int, data: dict):
        with self._lock:
            self._conn.execute(
                """UPDATE vault_entries SET
                   member_id=?, service_name=?, category=?, other_category_label=?, id_number=?,
                   holder_name=?, date_of_birth=?, issue_date=?, expiry_date=?,
                   username=?, password=?, pin=?, notes=?
                   WHERE id=?""",
                (
                    self._member_id(data),
                    self._entry_title(data),
                    data.get("category") or None,
                    data.get("other_category_label") or None,
                    self._enc(data.get("id_number")),
                    data.get("holder_name") or None,
                    self._enc(data.get("date_of_birth")),
                    data.get("issue_date") or None,
                    data.get("expiry_date") or None,
                    self._enc(data.get("username")),
                    self._enc(data.get("password")),
                    self._enc(data.get("pin")),
                    data.get("notes") or None,
                    entry_id,
                ),
            )
            self._conn.commit()

    def delete_vault_entry(self, entry_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM vault_entries WHERE id=?", (entry_id,))
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.close()

    def snapshot_to(self, dest_path):
        """Consistent copy of the live database (safe while the app is in use)."""
        with self._lock:
            dst = sqlite3.connect(str(dest_path))
            try:
                self._conn.backup(dst)
            finally:
                dst.close()

    def record_counts(self) -> dict:
        with self._lock:
            def n(t):
                return self._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            return {"properties": n("properties"), "leases": n("rental_agreements"),
                    "vault_entries": n("vault_entries"), "members": n("vault_members"), "accounts": n("depository_accounts"),
                    "investments": n("investments"),
                    "meters": n("electricity_meters")}

    @property
    def key(self) -> bytes:
        return self._key

    @staticmethod
    def has_existing_vault() -> bool:
        return SALT_PATH.exists()

    # --- Properties & Portfolios ---
    def list_properties(self):
        with self._lock:
            rows = self._conn.execute("SELECT * FROM properties ORDER BY name").fetchall()
            return [dict(r) for r in rows]

    def add_property(self, data: dict):
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO properties
                   (name, owner, address, road_name, holding_no, ward_no,
                    deed_no, registration_no, registration_date,
                    mutation_date, mouza, jl_no, khatian, dag_no,
                    photo, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    data.get("name", ""), data.get("owner") or None, data.get("address") or None,
                    data.get("road_name") or None, data.get("holding_no") or None,
                    data.get("ward_no") or None,
                    data.get("deed_no") or None, data.get("registration_no") or None,
                    data.get("registration_date") or None, data.get("mutation_date") or None,
                    data.get("mouza") or None, data.get("jl_no") or None, data.get("khatian") or None,
                    data.get("dag_no") or None,
                    data.get("photo") or None, data.get("notes") or None,
                ),
            )
            self._conn.commit()
            return cur.lastrowid

    def update_property(self, property_id: int, data: dict):
        with self._lock:
            data = self._keep('properties', property_id, data, ['registration_no','mutation_date','notes'])
            self._conn.execute(
                """UPDATE properties SET
                   name=?, owner=?, address=?, road_name=?, holding_no=?, ward_no=?,
                   deed_no=?, registration_no=?, registration_date=?,
                   mutation_date=?, mouza=?, jl_no=?, khatian=?, dag_no=?,
                   photo=?, notes=? WHERE id=?""",
                (
                    data.get("name", ""), data.get("owner") or None, data.get("address") or None,
                    data.get("road_name") or None, data.get("holding_no") or None,
                    data.get("ward_no") or None,
                    data.get("deed_no") or None, data.get("registration_no") or None,
                    data.get("registration_date") or None, data.get("mutation_date") or None,
                    data.get("mouza") or None, data.get("jl_no") or None, data.get("khatian") or None,
                    data.get("dag_no") or None,
                    data.get("photo") or None, data.get("notes") or None, property_id,
                ),
            )
            self._conn.commit()

    def delete_property(self, property_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM properties WHERE id=?", (property_id,))
            self._conn.commit()

    # --- Rental & Cashflow ---
    @staticmethod
    def _to_share(value):
        """Share % arrives as text from the form; store a number or None."""
        if value is None or str(value).strip() == "":
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _write_deposits(self, rental_id: int, deposits):
        """Replace a lease's deposit rows. Caller holds the lock and commits."""
        self._conn.execute("DELETE FROM rental_deposits WHERE rental_id=?", (rental_id,))
        for d in deposits or []:
            holder = (d.get("holder_name") or "").strip()
            account_id = d.get("account_id") or None
            if account_id is not None:
                exists = self._conn.execute(
                    "SELECT 1 FROM depository_accounts WHERE id=?", (account_id,)
                ).fetchone()
                if not exists:
                    account_id = None
            share = self._to_share(d.get("share_percent"))
            if not holder and account_id is None and share is None:
                continue  # an empty row the user never filled in
            self._conn.execute(
                """INSERT INTO rental_deposits (rental_id, holder_name, account_id, share_percent)
                   VALUES (?,?,?,?)""",
                (rental_id, holder or None, account_id, share),
            )

    def list_rentals(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM rental_agreements ORDER BY property_name"
            ).fetchall()
            result = []
            for r in rows:
                rental = dict(r)
                dep_rows = self._conn.execute(
                    """SELECT d.id, d.holder_name, d.account_id, d.share_percent,
                              a.institution AS bank, a.account_holder AS account_holder,
                              a.account_number AS account_number
                       FROM rental_deposits d
                       LEFT JOIN depository_accounts a ON a.id = d.account_id
                       WHERE d.rental_id=? ORDER BY d.id""",
                    (rental["id"],),
                ).fetchall()
                deposits = []
                for dr in dep_rows:
                    dep = dict(dr)
                    number = self._dec(dep.pop("account_number")) if dep["account_id"] else ""
                    dep["account_last4"] = number[-4:] if number else ""
                    deposits.append(dep)
                rental["deposits"] = deposits
                result.append(rental)
            return result

    def add_rental(self, data: dict):
        with self._lock:
            try:
                cur = self._conn.execute(
                    """INSERT INTO rental_agreements
                       (property_name, lessee_name, start_date, tenure, tenure_end,
                        monthly_rent, escalation_percent, next_increment_date,
                        area, advance_paid, notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        data.get("property_name", ""), data.get("lessee_name", ""),
                        data.get("start_date") or None, data.get("tenure") or None,
                        data.get("tenure_end") or None,
                        data.get("monthly_rent") or None, data.get("escalation_percent") or None,
                        data.get("next_increment_date") or None,
                        data.get("area") or None, data.get("advance_paid") or None,
                        data.get("notes") or None,
                    ),
                )
                rental_id = cur.lastrowid
                self._write_deposits(rental_id, data.get("deposits"))
                self._conn.commit()
                return rental_id
            except Exception:
                self._conn.rollback()
                raise

    def update_rental(self, rental_id: int, data: dict):
        with self._lock:
            data = self._keep('rental_agreements', rental_id, data, ['lessee_name','notes'])
            try:
                self._conn.execute(
                    """UPDATE rental_agreements SET
                       property_name=?, lessee_name=?, start_date=?, tenure=?, tenure_end=?,
                       monthly_rent=?, escalation_percent=?, next_increment_date=?,
                       area=?, advance_paid=?, notes=? WHERE id=?""",
                    (
                        data.get("property_name", ""), data.get("lessee_name", ""),
                        data.get("start_date") or None, data.get("tenure") or None,
                        data.get("tenure_end") or None,
                        data.get("monthly_rent") or None, data.get("escalation_percent") or None,
                        data.get("next_increment_date") or None,
                        data.get("area") or None, data.get("advance_paid") or None,
                        data.get("notes") or None, rental_id,
                    ),
                )
                self._write_deposits(rental_id, data.get("deposits"))
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def delete_rental(self, rental_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM rental_deposits WHERE rental_id=?", (rental_id,))
            self._conn.execute("DELETE FROM rental_agreements WHERE id=?", (rental_id,))
            self._conn.commit()

    # --- Investments ---
    def list_investments(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM investments ORDER BY investment_type, maturity_date, id"
            ).fetchall()
            return [self._row_to_dict("investments", r) for r in rows]

    def _investment_values(self, data: dict):
        return (
            (data.get("investment_type") or "").strip(),
            data.get("principal_amount") or None,
            data.get("in_name") or None,
            data.get("branch") or None,
            self._enc(data.get("reg_account_no")),
            data.get("issue_date") or None,
            data.get("maturity_date") or None,
            data.get("maturity_amount") or None,
            data.get("notes") or None,
        )

    def add_investment(self, data: dict):
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO investments
                   (investment_type, principal_amount, in_name, branch, reg_account_no,
                    issue_date, maturity_date, maturity_amount, notes)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                self._investment_values(data),
            )
            self._conn.commit()
            return cur.lastrowid

    def update_investment(self, investment_id: int, data: dict):
        with self._lock:
            data = self._keep('investments', investment_id, data, ['notes'])
            self._conn.execute(
                """UPDATE investments SET
                   investment_type=?, principal_amount=?, in_name=?, branch=?, reg_account_no=?,
                   issue_date=?, maturity_date=?, maturity_amount=?, notes=? WHERE id=?""",
                (*self._investment_values(data), investment_id),
            )
            self._conn.commit()

    def delete_investment(self, investment_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM investments WHERE id=?", (investment_id,))
            self._conn.commit()

    # --- Master password change ---
    def change_password(self, old_password: str, new_password: str):
        """
        Re-encrypts every protected field under a new key (new random salt).
        A copy of the old database + key files is kept first, because this is
        the one operation that could lock the vault if it were interrupted.
        """
        import shutil
        import time

        old_key = _derive_key(old_password, SALT_PATH.read_bytes())
        try:
            if Fernet(old_key).decrypt(VERIFIER_PATH.read_bytes()) != b"diary-of-chitragupta-ok":
                raise WrongPasswordError("Current password is incorrect.")
        except InvalidToken:
            raise WrongPasswordError("Current password is incorrect.")
        require_strong_password(new_password)
        if new_password == old_password:
            raise WeakPasswordError("The new password must be different from the current one.")

        new_salt = os.urandom(16)
        new_key = _derive_key(new_password, new_salt)
        new_fernet = Fernet(new_key)
        old_fernet = self._fernet

        with self._lock:
            base = f"backup_before_password_change_{time.strftime('%Y%m%d_%H%M%S')}"
            backup, n = DB_PATH.parent / base, 2
            while backup.exists():
                backup, n = DB_PATH.parent / f"{base}_{n}", n + 1
            backup.mkdir()
            for f in (DB_PATH, SALT_PATH, VERIFIER_PATH):
                shutil.copy2(f, backup / f.name)

            try:
                for table, fields in SENSITIVE_FIELDS.items():
                    rows = self._conn.execute(f"SELECT id, {', '.join(fields)} FROM {table}").fetchall()
                    for row in rows:
                        values = []
                        for field in fields:
                            raw = row[field]
                            values.append(
                                None if raw is None
                                else new_fernet.encrypt(old_fernet.decrypt(raw.encode())).decode()
                            )
                        sets = ", ".join(f"{f}=?" for f in fields)
                        self._conn.execute(f"UPDATE {table} SET {sets} WHERE id=?", (*values, row["id"]))
                tmp_salt = SALT_PATH.with_suffix(".new")
                tmp_ver = VERIFIER_PATH.with_suffix(".new")
                tmp_salt.write_bytes(new_salt)
                tmp_ver.write_bytes(new_fernet.encrypt(b"diary-of-chitragupta-ok"))
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            os.replace(tmp_salt, SALT_PATH)
            os.replace(tmp_ver, VERIFIER_PATH)
            self._fernet = new_fernet
            self._key = new_key

    # --- Electricity Meters ---
    def list_meters(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM electricity_meters ORDER BY property_name"
            ).fetchall()
            return [dict(r) for r in rows]

    def add_meter(self, data: dict):
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO electricity_meters
                   (property_name, installation_no, meter_no, meter_provided_to, consumer_id,
                    discom_office, deposit_amount, notes)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    data.get("property_name", ""),
                    data.get("installation_no") or None, data.get("meter_no") or None,
                    data.get("meter_provided_to") or None,
                    data.get("consumer_id") or None,
                    data.get("discom_office") or None, data.get("deposit_amount") or None,
                    data.get("notes") or None,
                ),
            )
            self._conn.commit()
            return cur.lastrowid

    def update_meter(self, meter_id: int, data: dict):
        with self._lock:
            data = self._keep('electricity_meters', meter_id, data, ['notes'])
            self._conn.execute(
                """UPDATE electricity_meters SET
                   property_name=?, installation_no=?, meter_no=?, meter_provided_to=?, consumer_id=?,
                   discom_office=?, deposit_amount=?, notes=?
                   WHERE id=?""",
                (
                    data.get("property_name", ""),
                    data.get("installation_no") or None, data.get("meter_no") or None,
                    data.get("meter_provided_to") or None,
                    data.get("consumer_id") or None,
                    data.get("discom_office") or None, data.get("deposit_amount") or None,
                    data.get("notes") or None, meter_id,
                ),
            )
            self._conn.commit()

    def delete_meter(self, meter_id: int):
        with self._lock:
            self._conn.execute("DELETE FROM electricity_meters WHERE id=?", (meter_id,))
            self._conn.commit()

    # --- Home summary ---
    def summary(self):
        with self._lock:
            property_count = self._conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]
            rentals = self._conn.execute(
                "SELECT monthly_rent, advance_paid FROM rental_agreements"
            ).fetchall()

            def to_num(v):
                if not v:
                    return 0
                try:
                    return float(str(v).replace(",", "").replace("Rs", "").strip())
                except ValueError:
                    return 0

            total_rent = sum(to_num(r["monthly_rent"]) for r in rentals)
            total_advance = sum(to_num(r["advance_paid"]) for r in rentals)
            active_leases = len(rentals)
            invs = self._conn.execute("SELECT principal_amount FROM investments").fetchall()
            investment_count = len(invs)
            total_invested = sum(to_num(r["principal_amount"]) for r in invs)
            account_count = self._conn.execute(
                "SELECT COUNT(*) FROM depository_accounts"
            ).fetchone()[0]
            meter_count = self._conn.execute(
                "SELECT COUNT(*) FROM electricity_meters"
            ).fetchone()[0]

            return {
                "property_count": property_count,
                "active_leases": active_leases,
                "total_monthly_rent": total_rent,
                "total_advance_paid": total_advance,
                "investment_count": investment_count,
                "total_invested": total_invested,
                "account_count": account_count,
                "meter_count": meter_count,
            }
