# Diary of Chitragupta

A private, offline desktop app for keeping a household's records in one place:
properties, leases and rent, bank and post-office accounts, investments,
identity documents and electricity meters. Everything is stored on your own
computer. Sensitive fields are encrypted with a key derived from a master
password, and nothing is sent over the internet.

The app is a small Flask backend with a plain HTML/CSS/JavaScript interface,
shown in a native window by [pywebview](https://pywebview.flowrl.com/).

## Features

- **Master password lock.** You set the password on first run. The app
  enforces a strong one: at least 8 characters, with upper and lower case
  letters, a number and a special character, and nothing common or repetitive.
- **Home.** A summary of property count, active leases, total monthly rent,
  total advance paid, total invested principal, accounts and meters. A photo
  slider shows your property photos.
- **Properties & Portfolios.** Owner, address, road name, holding and ward
  numbers, deed and registration details, mouza, JL number, khatian, dag
  number, and an optional photo.
- **Rental & Cashflow.** Lessee, start date, tenure, termination date, monthly
  rent, escalation %, next increment date, area and advance paid. Rent can be
  split between several recipients, each linked to one of your bank accounts
  with a share %.
- **Depository Accounts.** Bank or post office, branch, IFSC, account holder,
  account number, customer ID, login ID, login and transaction passwords,
  MPIN, TPIN, ATM PIN and nominee.
- **Investments.** LIC, NSC, FD and any other type you name, with principal,
  holder, branch, registration number, issue and maturity dates and maturity
  amount. Shows totals for each type and a grand total.
- **Personal Vault.** Documents grouped by family member: PAN, Aadhaar, Voter
  ID, Ration Card, Passport (with issue and expiry dates) and custom documents.
- **Electricity Meters.** Meter holder, installation number, meter number,
  consumer ID, office and security deposit, with a total.
- **Click to reveal.** Sensitive fields are masked on screen and hide again
  after 8 seconds.
- **Print / PDF.** Each page can be exported as a printable PDF. Passwords,
  PINs and ID numbers print masked unless you choose to include them.
- **Encrypted backup & restore.** Saves the whole vault as a single
  `.chitragupta-backup` file, for moving data between computers.
- **Change master password.** Re-encrypts every protected field under a new
  key.

## Security and encryption

All encryption is done in [`app/store.py`](app/store.py) and
[`app/backup.py`](app/backup.py) using the
[`cryptography`](https://cryptography.io/) package.

**Key derivation**

- On first run the app generates a random 16-byte salt and saves it to
  `data/salt.bin`.
- On each unlock, the master password and the salt go through
  PBKDF2-HMAC-SHA256 with 390,000 iterations, giving a 32-byte key.
- The master password and the key are never written to disk.

**Password check**

- On first run the app encrypts a fixed known value with the key and saves it
  to `data/verifier.bin`.
- On unlock, the app tries to decrypt that value. If decryption fails, the
  password is rejected before any record is touched.

**Field-level encryption**

The data is stored in SQLite (`data/diary.db`). Before they are written, the
fields below are encrypted one by one with
[Fernet](https://cryptography.io/en/latest/fernet/) (AES-128-CBC with an
HMAC-SHA256 authentication tag):

| Table | Encrypted fields |
|---|---|
| Depository accounts | account number, customer ID, login ID, login password, transaction password, MPIN, TPIN, ATM PIN |
| Investments | registration / account number |
| Personal vault | ID number, date of birth, username, password, PIN |

The other fields (names, addresses, amounts, dates, notes and photos) are
stored in plaintext so they can be sorted and searched. Anyone with access to
`data/diary.db` can read them. Use full-disk encryption (such as BitLocker) if
that is a concern.

**Changing the master password**

The app generates a new salt and key, decrypts every protected field and
re-encrypts it in a single database transaction. Before it starts, it copies
the old database and key files to `data/backup_before_password_change_<time>/`.

**Backups**

A backup file holds the database, salt and verifier. The whole file is
encrypted with Fernet, using a key derived from the master password and a new
salt. This covers the fields stored in plaintext inside the database too, so
the file can be kept on cloud storage. A backup opens only with the master
password that was in use when the backup was made.

**No password recovery**

If you forget the master password, the encrypted fields cannot be read. If
`data/salt.bin` is lost, the encrypted fields cannot be read even with the
correct password. Always keep `diary.db`, `salt.bin` and `verifier.bin`
together, or use the built-in backup.

**Local only**

The backend listens only on `127.0.0.1:5847`. The app needs no internet
connection, and its fonts are bundled.

## Requirements

- Windows 10 or 11 (64-bit). The code is plain Python, so other systems that
  pywebview supports may work, but they are untested.
- Python 3.10 or newer.
- Microsoft Edge WebView2 Runtime. Windows 11 and up-to-date Windows 10
  already have it. If the window opens blank, install the WebView2 Evergreen
  Runtime from Microsoft.

## Install and run

```powershell
git clone <repository-url>
cd diary_of_chitragupta_py
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

The first time it runs, the app asks you to create a master password and
makes a `data/` folder next to `main.py`.

## Try it with demo data

[`demo/make_demo_data.py`](demo/make_demo_data.py) creates a sample vault with
made-up names and numbers, so you can explore the app without entering real
information.

To create the demo vault in the folder the app uses (only on a fresh clone
with no `data/` folder yet):

```powershell
python demo/make_demo_data.py --out data
python main.py
```

Unlock it with the demo master password:

```
Demo@Chitragupta2026
```

If you leave out `--out`, the script writes to `demo/data/`. The script will
not write into a folder that already contains files, so it cannot overwrite an
existing vault.

## Build a Windows executable

[`build_exe.bat`](build_exe.bat) uses [PyInstaller](https://pyinstaller.org/)
to build a standalone version that runs without Python installed.

1. On a computer with Python, double-click `build_exe.bat` (or run it from a
   terminal in the project folder). It installs the requirements and then
   runs:

   ```powershell
   py -m PyInstaller --noconfirm --clean --windowed --name DiaryOfChitragupta --add-data "app/static;app/static" --collect-data reportlab main.py
   ```

2. The result is the folder `dist\DiaryOfChitragupta\`. Copy the whole folder
   to the target computer, for example to `Documents` (not to
   `Program Files`, which is not writable).
3. Run `DiaryOfChitragupta.exe`. The built app keeps its vault in a `data`
   folder next to the `.exe`, so keep the two together.

To move existing records to another computer, use the app's backup and
restore feature rather than copying the `data` folder by hand.

## Where the app stores files

All under `data/` (next to `main.py`, or next to the `.exe`):

| Path | Contents |
|---|---|
| `diary.db` | SQLite database |
| `salt.bin` | Salt used to derive the key |
| `verifier.bin` | Value used to check the master password |
| `exports/` | PDFs from Print / PDF. These can contain plaintext secrets if you chose to include them, so delete them after printing. |
| `before_restore_*/`, `backup_before_password_change_*/` | Safety copies made before a restore or a password change |

Backups go to `Documents\Diary of Chitragupta Backups\`. If that folder cannot
be used, they go to `data/backups/`.

The `data/` folder is in `.gitignore` and must never be committed.

## Project layout

```
main.py              Starts the Flask server and opens the window
app/api.py           HTTP API used by the interface
app/store.py         SQLite storage and field encryption
app/backup.py        Encrypted backup and restore
app/export.py        PDF export (reportlab)
app/static/          Interface (HTML, CSS, JavaScript, fonts)
demo/                Demo data generator
build_exe.bat        Windows build script
```

## Licenses

Bundled fonts: Cinzel Decorative is under the SIL Open Font License
(`app/static/fonts/OFL-license.txt`). DejaVu Sans is under its own license
(`app/static/fonts/DejaVu-license.txt`).
