"""
Local-only Flask API. This never listens on anything but localhost, and
pywebview runs it as a background thread inside the same desktop process —
there is no network exposure by default. Do not change host="0.0.0.0"
without adding real authentication first.
"""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

from . import backup as bk
from .export import SCREEN_TITLES, build_pdf
from .store import DB_PATH, VaultStore, WeakPasswordError, WrongPasswordError

app = Flask(__name__)


@app.after_request
def _no_cache(response):
    # pywebview's underlying WebView2 engine keeps a persistent cache across
    # app restarts (unlike a normal browser tab) — without this, updating
    # app.js or index.html on disk can silently keep serving a stale
    # version after the next launch.
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@app.errorhandler(Exception)
def handle_any_error(e):
    # Without this, an unhandled exception returns Flask's default HTML
    # error page. The frontend expects JSON everywhere, so that HTML page
    # would fail to parse and leave whatever screen made the request
    # stuck on "Loading…" forever with no visible explanation. This turns
    # any such failure into a real, readable message inside the app.
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        # Ordinary 404 / 405 etc. keep their real status code.
        return jsonify({"error": e.description}), e.code
    import traceback
    traceback.print_exc()  # still goes to the terminal for full detail
    return jsonify({"error": f"{type(e).__name__}: {e}"}), 500


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

_store: VaultStore | None = None


def get_store() -> VaultStore:
    if _store is None:
        raise RuntimeError("Vault is locked.")
    return _store


@app.route("/api/vault/status")
def vault_status():
    return jsonify({"exists": VaultStore.has_existing_vault(), "unlocked": _store is not None})


@app.route("/api/vault/unlock", methods=["POST"])
def unlock():
    global _store
    password = request.json.get("password", "")
    if not password:
        return jsonify({"error": "Password required."}), 400
    try:
        _store = VaultStore(password)
        return jsonify({"ok": True})
    except WrongPasswordError:
        return jsonify({"error": "Incorrect password."}), 401
    except WeakPasswordError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/vault/change-password", methods=["POST"])
def change_password():
    data = request.json or {}
    try:
        get_store().change_password(data.get("old", ""), data.get("new", ""))
        return jsonify({"ok": True})
    except WrongPasswordError as e:
        return jsonify({"error": str(e)}), 401
    except WeakPasswordError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/accounts", methods=["GET"])
def list_accounts():
    return jsonify(get_store().list_accounts())


@app.route("/api/accounts", methods=["POST"])
def add_account():
    new_id = get_store().add_account(request.json)
    return jsonify({"id": new_id}), 201


@app.route("/api/accounts/<int:account_id>", methods=["PUT"])
def update_account(account_id):
    get_store().update_account(account_id, request.json)
    return jsonify({"ok": True})


@app.route("/api/accounts/<int:account_id>", methods=["DELETE"])
def delete_account(account_id):
    get_store().delete_account(account_id)
    return jsonify({"ok": True})


@app.route("/api/vault-members", methods=["GET"])
def list_vault_members():
    return jsonify(get_store().list_vault_members())


@app.route("/api/vault-members", methods=["POST"])
def add_vault_member():
    try:
        new_id = get_store().add_vault_member(request.json or {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"id": new_id}), 201


@app.route("/api/vault-members/<int:member_id>", methods=["PUT"])
def update_vault_member(member_id):
    try:
        get_store().update_vault_member(member_id, request.json or {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True})


@app.route("/api/vault-members/<int:member_id>", methods=["DELETE"])
def delete_vault_member(member_id):
    get_store().delete_vault_member(member_id)
    return jsonify({"ok": True})


@app.route("/api/vault-entries", methods=["GET"])
def list_vault_entries():
    return jsonify(get_store().list_vault_entries())


@app.route("/api/vault-entries", methods=["POST"])
def add_vault_entry():
    new_id = get_store().add_vault_entry(request.json)
    return jsonify({"id": new_id}), 201


@app.route("/api/vault-entries/<int:entry_id>", methods=["PUT"])
def update_vault_entry(entry_id):
    get_store().update_vault_entry(entry_id, request.json)
    return jsonify({"ok": True})


@app.route("/api/vault-entries/<int:entry_id>", methods=["DELETE"])
def delete_vault_entry(entry_id):
    get_store().delete_vault_entry(entry_id)
    return jsonify({"ok": True})


@app.route("/api/properties", methods=["GET"])
def list_properties():
    return jsonify(get_store().list_properties())


@app.route("/api/properties", methods=["POST"])
def add_property():
    new_id = get_store().add_property(request.json)
    return jsonify({"id": new_id}), 201


@app.route("/api/properties/<int:property_id>", methods=["PUT"])
def update_property(property_id):
    get_store().update_property(property_id, request.json)
    return jsonify({"ok": True})


@app.route("/api/properties/<int:property_id>", methods=["DELETE"])
def delete_property(property_id):
    get_store().delete_property(property_id)
    return jsonify({"ok": True})


@app.route("/api/rentals", methods=["GET"])
def list_rentals():
    return jsonify(get_store().list_rentals())


@app.route("/api/rentals", methods=["POST"])
def add_rental():
    new_id = get_store().add_rental(request.json)
    return jsonify({"id": new_id}), 201


@app.route("/api/rentals/<int:rental_id>", methods=["PUT"])
def update_rental(rental_id):
    get_store().update_rental(rental_id, request.json)
    return jsonify({"ok": True})


@app.route("/api/rentals/<int:rental_id>", methods=["DELETE"])
def delete_rental(rental_id):
    get_store().delete_rental(rental_id)
    return jsonify({"ok": True})


@app.route("/api/investments", methods=["GET"])
def list_investments():
    return jsonify(get_store().list_investments())


@app.route("/api/investments", methods=["POST"])
def add_investment():
    new_id = get_store().add_investment(request.json)
    return jsonify({"id": new_id}), 201


@app.route("/api/investments/<int:investment_id>", methods=["PUT"])
def update_investment(investment_id):
    get_store().update_investment(investment_id, request.json)
    return jsonify({"ok": True})


@app.route("/api/investments/<int:investment_id>", methods=["DELETE"])
def delete_investment(investment_id):
    get_store().delete_investment(investment_id)
    return jsonify({"ok": True})


@app.route("/api/meters", methods=["GET"])
def list_meters():
    return jsonify(get_store().list_meters())


@app.route("/api/meters", methods=["POST"])
def add_meter():
    new_id = get_store().add_meter(request.json)
    return jsonify({"id": new_id}), 201


@app.route("/api/meters/<int:meter_id>", methods=["PUT"])
def update_meter(meter_id):
    get_store().update_meter(meter_id, request.json)
    return jsonify({"ok": True})


@app.route("/api/meters/<int:meter_id>", methods=["DELETE"])
def delete_meter(meter_id):
    get_store().delete_meter(meter_id)
    return jsonify({"ok": True})


@app.route("/api/summary", methods=["GET"])
def summary():
    return jsonify(get_store().summary())


# --- Printable PDFs -------------------------------------------------------

def _wants_secrets(value) -> bool:
    return str(value).lower() in ("1", "true", "yes")


@app.route("/api/export/<screen>.pdf", methods=["GET"])
def export_pdf_view(screen):
    """Streams the PDF itself (useful for opening in a normal browser)."""
    if screen not in SCREEN_TITLES:
        return jsonify({"error": "Unknown page."}), 404
    pdf, _ = build_pdf(screen, get_store(), _wants_secrets(request.args.get("secrets", "0")))
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{screen}.pdf"'})


@app.route("/api/export/<screen>", methods=["POST"])
def export_pdf_save(screen):
    """Saves the PDF into data/exports and opens it in the default PDF viewer
    (where the Print button lives)."""
    if screen not in SCREEN_TITLES:
        return jsonify({"error": "Unknown page."}), 404
    secrets = _wants_secrets((request.json or {}).get("secrets", False))
    pdf, unsupported = build_pdf(screen, get_store(), secrets)

    folder = DB_PATH.parent / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    suffix = " (with passwords)" if secrets else ""
    path = folder / f"{SCREEN_TITLES[screen].replace(' & ', ' and ')} - {stamp}{suffix}.pdf"
    path.write_bytes(pdf)

    opened = False
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # noqa: S606 - opens the user's own PDF viewer
            opened = True
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
            opened = True
    except OSError:
        pass
    return jsonify({"ok": True, "path": str(path), "folder": str(folder), "opened": opened,
                    "unsupported_text": unsupported})


# --- Backup & restore -----------------------------------------------------

def _reveal_in_file_manager(path: Path):
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{path}"])
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
            return True
    except OSError:
        pass
    return False


@app.route("/api/backup/status", methods=["GET"])
def backup_status():
    info = bk.last_backup_info()
    return jsonify({"last_backup": info["at"] if info else None,
                    "file": info["file"] if info else None})


@app.route("/api/backup/create", methods=["POST"])
def backup_create():
    store = get_store()
    try:
        blob = bk.create_backup(store)
        folder = bk.backup_folder()
    except bk.BackupError as e:
        return jsonify({"error": str(e)}), 500
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    path = folder / f"Chitragupta-Backup-{stamp}{bk.EXTENSION}"
    n = 2
    while path.exists():  # two backups in the same minute
        path = folder / f"Chitragupta-Backup-{stamp}-{n}{bk.EXTENSION}"
        n += 1
    path.write_bytes(blob)
    if path.read_bytes() != blob:  # confirm it really reached the disk intact
        return jsonify({"error": "The backup file could not be written correctly."}), 500
    counts = store.record_counts()
    bk.record_backup(path, counts)
    revealed = _reveal_in_file_manager(path)
    return jsonify({"ok": True, "path": str(path), "folder": str(folder), "size": len(blob),
                    "counts": counts, "revealed": revealed})


@app.route("/api/backup/download", methods=["GET"])
def backup_download():
    blob = bk.create_backup(get_store())
    name = f"Chitragupta-Backup-{datetime.now().strftime('%Y-%m-%d_%H-%M')}{bk.EXTENSION}"
    return Response(blob, mimetype="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.route("/api/backup/restore", methods=["POST"])
def backup_restore():
    """Works whether or not a vault exists here, so a brand-new laptop can
    restore straight from the lock screen."""
    global _store
    upload = request.files.get("file")
    password = request.form.get("password", "")
    if upload is None:
        return jsonify({"error": "Choose a backup file first."}), 400
    if not password:
        return jsonify({"error": "Enter the master password that was used when the backup was made."}), 400
    try:
        opened = bk.open_backup(upload.read(), password)
    except bk.BackupError as e:
        return jsonify({"error": str(e)}), 400

    if _store is not None:  # release the database file before replacing it
        try:
            _store.close()
        except Exception:
            pass
        _store = None
    safety = bk.install_backup(opened)
    return jsonify({"ok": True, "counts": opened["manifest"].get("counts", {}),
                    "created": opened["manifest"].get("created"), "safety_copy": safety})
