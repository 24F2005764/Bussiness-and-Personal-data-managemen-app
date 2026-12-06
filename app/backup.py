"""
Backup & restore.

A backup is ONE file holding the whole vault (database, salt, password
verifier). The entire file is encrypted with a key made from the master
password, so it is safe to e-mail to yourself or keep on Drive: without the
master password it is unreadable — including the names, addresses, rent
figures and photos, which are not individually encrypted inside the database.

File layout:  MAGIC | 16-byte salt | Fernet( zip{ diary.db, salt.bin,
              verifier.bin, manifest.json } )
"""

import base64
import hashlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .store import DB_PATH, SALT_PATH, VERIFIER_PATH, WrongPasswordError, _derive_key

MAGIC = b"CHITRAGUPTA-BACKUP\x01"
EXTENSION = ".chitragupta-backup"
DATA_DIR = DB_PATH.parent
LAST_BACKUP_PATH = DATA_DIR / "last_backup.json"
EXPECTED = {"diary.db", "salt.bin", "verifier.bin", "manifest.json"}
REQUIRED_TABLES = {"depository_accounts", "vault_entries", "properties",
                   "rental_agreements", "electricity_meters"}
MAX_UNPACKED = 2 * 1024 ** 3  # refuse absurdly large archives


class BackupError(Exception):
    """A problem the user should read (bad file, wrong password, ...)."""


def backup_folder() -> Path:
    """Documents/Diary of Chitragupta Backups, or data/backups as a fallback.
    Backups are fully encrypted, so a cloud-synced Documents folder is fine."""
    for base in (Path.home() / "Documents", DATA_DIR):
        try:
            folder = base / ("Diary of Chitragupta Backups" if base.name == "Documents" else "backups")
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        except OSError:
            continue
    raise BackupError("Could not create a folder to keep the backup in.")


def create_backup(store) -> bytes:
    with tempfile.TemporaryDirectory(dir=DATA_DIR) as tmp:
        tmp = Path(tmp)
        store.snapshot_to(tmp / "diary.db")
        manifest = {
            "app": "Diary of Chitragupta", "format": 1,
            "created": datetime.now().isoformat(timespec="seconds"),
            "counts": store.record_counts(),
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tmp / "diary.db", "diary.db")
            z.write(SALT_PATH, "salt.bin")
            z.write(VERIFIER_PATH, "verifier.bin")
            z.writestr("manifest.json", json.dumps(manifest))
    salt = SALT_PATH.read_bytes()
    token = Fernet(store.key).encrypt(buf.getvalue())
    return MAGIC + salt + token


def record_backup(path: Path, counts: dict):
    LAST_BACKUP_PATH.write_text(json.dumps(
        {"at": datetime.now().isoformat(timespec="seconds"), "file": str(path), "counts": counts}))


def last_backup_info():
    try:
        return json.loads(LAST_BACKUP_PATH.read_text())
    except (OSError, ValueError):
        return None


def open_backup(blob: bytes, password: str) -> dict:
    """
    Decrypts and checks a backup WITHOUT touching the current vault.
    Returns {"dir": TemporaryDirectory, "manifest": {...}}; the caller must
    keep the TemporaryDirectory alive until it has copied the files.
    """
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + 16 + 20:
        raise BackupError("This doesn't look like a Diary of Chitragupta backup file.")
    salt = blob[len(MAGIC):len(MAGIC) + 16]
    token = blob[len(MAGIC) + 16:]
    key = _derive_key(password, salt)
    try:
        packed = Fernet(key).decrypt(token)
    except InvalidToken:
        raise BackupError(
            "Could not open the backup. Either the password is not the master password "
            "that was in use when this backup was made, or the file is damaged "
            "(for example cut short during an upload or download).")

    DATA_DIR.mkdir(parents=True, exist_ok=True)  # brand-new laptop: no data folder yet
    tmp = tempfile.TemporaryDirectory(dir=DATA_DIR)
    try:
        try:
            z = zipfile.ZipFile(io.BytesIO(packed))
        except zipfile.BadZipFile:
            raise BackupError("The backup file is damaged.")
        names = {i.filename for i in z.infolist()}
        if names != EXPECTED:
            raise BackupError("The backup file has unexpected contents, so it was not used.")
        if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
            raise BackupError("The backup file is unreasonably large, so it was not used.")
        for name in EXPECTED:
            (Path(tmp.name) / name).write_bytes(z.read(name))
        d = Path(tmp.name)

        # the password must really unlock what's inside
        try:
            inner_key = _derive_key(password, (d / "salt.bin").read_bytes())
            if Fernet(inner_key).decrypt((d / "verifier.bin").read_bytes()) != b"diary-of-chitragupta-ok":
                raise InvalidToken
        except InvalidToken:
            raise BackupError("The backup's contents could not be verified.")

        # the database must be intact and have the expected tables
        con = sqlite3.connect(str(d / "diary.db"))
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("The database inside the backup is damaged.")
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not REQUIRED_TABLES <= tables:
                raise BackupError("The database inside the backup is incomplete.")
        except sqlite3.DatabaseError:
            raise BackupError("The database inside the backup is damaged.")
        finally:
            con.close()
        manifest = json.loads((d / "manifest.json").read_text())
        return {"dir": tmp, "manifest": manifest}
    except Exception:
        tmp.cleanup()
        raise


def install_backup(opened: dict) -> str | None:
    """
    Replaces the current vault with the opened backup. Whatever was there is
    first copied to data/before_restore_<time>/ so nothing is ever lost.
    Returns the safety-copy folder name (or None if there was no vault).
    The caller must close any open database connection first.
    """
    src = Path(opened["dir"].name)
    safety = None
    if DB_PATH.exists() or SALT_PATH.exists():
        base = f"before_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        safety, n = DATA_DIR / base, 2
        while safety.exists():  # two restores in the same second
            safety, n = DATA_DIR / f"{base}_{n}", n + 1
        safety.mkdir()
        for f in (DB_PATH, SALT_PATH, VERIFIER_PATH):
            if f.exists():
                shutil.copy2(f, safety / f.name)
    targets = {"diary.db": DB_PATH, "salt.bin": SALT_PATH, "verifier.bin": VERIFIER_PATH}
    # copy next to the target first, then swap each into place
    for name, target in targets.items():
        staged = target.with_suffix(target.suffix + ".restoring")
        shutil.copyfile(src / name, staged)
    for name, target in targets.items():
        os.replace(target.with_suffix(target.suffix + ".restoring"), target)
    opened["dir"].cleanup()
    return safety.name if safety else None
