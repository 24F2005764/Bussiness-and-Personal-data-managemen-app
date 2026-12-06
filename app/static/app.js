const NAV_ITEMS = [
  { key: "home", label: "Home" },
  { key: "properties", label: "Properties and Portfolios" },
  { key: "rental", label: "Rental and Cashflow" },
  { key: "investments", label: "Investments" },
  { key: "vault", label: "Personal Vault" },
  { key: "accounts", label: "Depository Accounts" },
  { key: "meters", label: "Electricity Meters" },
];

let activeScreen = "home";
let carouselTimer = null;

// ───────────────────────── small helpers ─────────────────────────

// Tiny DOM builder. Text always goes in as text (never parsed as HTML), so
// anything typed into a field can't break the page.
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(typeof c === "object" ? c : document.createTextNode(String(c)));
  }
  return el;
}

// Wrap fetch so a failed or non-JSON response becomes a clear, visible
// error instead of a screen stuck on "Loading…" with no explanation.
async function apiFetch(url, options) {
  let res;
  try {
    res = await fetch(url, options);
  } catch (err) {
    throw new Error("Could not reach the app's backend. Try restarting the app.");
  }
  let data = null;
  try {
    data = await res.json();
  } catch (err) {
    throw new Error(
      `Unexpected response from the server (status ${res.status}). This ` +
      `usually means something on the Python side raised an error — check ` +
      `the terminal window you launched the app from for the traceback.`
    );
  }
  if (!res.ok) {
    throw new Error(data.error || `Request failed (status ${res.status}).`);
  }
  return data;
}

function jsonRequest(method, body) {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

function errorBox(message) {
  return `<div class="empty-state" style="color:var(--danger);">${escapeHtml(message)}</div>`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// "2026-10-18" → "18 Oct 2026". Anything that isn't a proper date (for
// example text typed before date pickers existed) is shown as it was.
function formatDate(value) {
  if (!value) return "";
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return value;
  return `${parseInt(m[3], 10)} ${MONTHS[parseInt(m[2], 10) - 1]} ${m[1]}`;
}

// A date picker only understands YYYY-MM-DD. Older entries may hold text like
// "08.12.2017" (day first), so convert those instead of silently blanking them.
function toIsoDate(value) {
  if (!value) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const m = /^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/.exec(String(value).trim());
  if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
  return "";
}

function formatMoney(value) {
  if (value === null || value === undefined || value === "") return "";
  const n = Number(String(value).replace(/,/g, "").replace(/rs\.?/i, "").trim());
  if (Number.isFinite(n)) return "Rs " + n.toLocaleString("en-IN");
  return String(value);
}

function formatPercent(value) {
  if (!value) return "";
  return String(value).trim().endsWith("%") ? String(value).trim() : `${String(value).trim()}%`;
}

const ICON_EDIT = `<svg viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>`;
const ICON_TRASH = `<svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>`;
const ICON_WARN = `<svg viewBox="0 0 24 24"><path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`;
const ICON_X = `<svg viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`;
const ICON_BUILDING = `<svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M9 21v-4h6v4"/><path d="M8 7h2M14 7h2M8 11h2M14 11h2"/></svg>`;

// Edit + Delete buttons used on every screen. `compact` = icon-only (table rows).
function actionButtons({ onEdit, onDelete, compact = false }) {
  const edit = h("button", { class: "act-btn act-edit" + (compact ? " icon-only" : ""), type: "button", title: "Edit", "aria-label": "Edit", onclick: onEdit });
  edit.innerHTML = ICON_EDIT + (compact ? "" : "<span>Edit</span>");
  const del = h("button", { class: "act-btn act-delete" + (compact ? " icon-only" : ""), type: "button", title: "Delete", "aria-label": "Delete", onclick: onDelete });
  del.innerHTML = ICON_TRASH + (compact ? "" : "<span>Delete</span>");
  return h("div", { class: "act-group" }, edit, del);
}

// Deleting can't be undone, so always ask first.
function confirmDialog({ title, message, confirmLabel = "Delete" }) {
  return new Promise((resolve) => {
    const backdrop = h("div", { class: "modal-backdrop" });
    const modal = h("div", { class: "modal confirm-modal" });
    const icon = h("div", { class: "confirm-icon" });
    icon.innerHTML = ICON_WARN;
    const cancel = h("button", { class: "btn-text", type: "button", text: "Cancel" });
    const ok = h("button", { class: "btn-primary btn-danger", type: "button", text: confirmLabel });
    const onKey = (e) => { if (e.key === "Escape") done(false); };
    const done = (value) => {
      document.removeEventListener("keydown", onKey);
      backdrop.remove();
      resolve(value);
    };
    cancel.onclick = () => done(false);
    ok.onclick = () => done(true);
    modal.append(icon, h("h3", { text: title }), h("p", { text: message }),
      h("p", { text: "This can't be undone." }),
      h("div", { class: "modal-actions" }, cancel, ok));
    backdrop.append(modal);
    document.body.append(backdrop);
    document.addEventListener("keydown", onKey);
    cancel.focus(); // the safe choice is the default one
  });
}

async function confirmAndDelete({ title, message, url }) {
  const ok = await confirmDialog({ title, message });
  if (!ok) return;
  try {
    await apiFetch(url, { method: "DELETE" });
  } catch (err) {
    alert(err.message);
  }
  renderScreen();
}

// ───────────────────────── password rules ─────────────────────────

const PASSWORD_RULES = [
  ["At least 8 characters", (p) => p.length >= 8],
  ["An uppercase letter (A–Z)", (p) => /[A-Z]/.test(p)],
  ["A lowercase letter (a–z)", (p) => /[a-z]/.test(p)],
  ["A number (0–9)", (p) => /[0-9]/.test(p)],
  ["A special character (! @ # $ % …)", (p) => /[^A-Za-z0-9\s]/.test(p)],
];

function passwordIsStrong(p) {
  return PASSWORD_RULES.every(([, test]) => test(p));
}

// Live checklist: each rule ticks green as it is met, plus a strength label.
function attachPasswordChecklist(input, listEl) {
  listEl.classList.remove("hidden");
  const render = () => {
    const p = input.value;
    listEl.innerHTML = "";
    let met = 0;
    for (const [label, test] of PASSWORD_RULES) {
      const ok = test(p);
      if (ok) met++;
      listEl.append(h("li", { class: ok ? "ok" : "", text: (ok ? "✓ " : "○ ") + label }));
    }
    let strength = "Weak";
    if (met === PASSWORD_RULES.length) strength = p.length >= 14 ? "Excellent" : p.length >= 11 ? "Strong" : "Good — longer is stronger";
    listEl.append(h("li", { class: "strength" + (met === PASSWORD_RULES.length ? " ok" : ""), text: "Strength: " + strength }));
  };
  input.addEventListener("input", render);
  render();
}

function openChangePasswordForm() {
  const rulesList = h("ul", { class: "pw-rules" });
  const fields = [
    { key: "old", label: "Current password", type: "password", required: true },
    { key: "new", label: "New password", type: "password", required: true },
    { custom: true, el: rulesList, collect() {}, validate: () => null },
    { key: "again", label: "Confirm new password", type: "password", required: true },
  ];
  openGenericForm({
    title: "Change Master Password",
    fields,
    validate: (d) => {
      if (!passwordIsStrong(d.new)) return "The new password doesn't meet all the rules above.";
      if (d.new !== d.again) return "The two new passwords don't match.";
      return null;
    },
    onSubmit: async (d) => {
      await apiFetch("/api/vault/change-password", jsonRequest("POST", { old: d.old, new: d.new }));
      alert("Master password changed. Use the new password next time you open the app.\n\nA backup of the old data was saved in the data folder — you can delete it once you've confirmed the new password works.");
    },
  });
  const newInput = [...document.querySelectorAll(".modal input[type=password]")][1];
  if (newInput) attachPasswordChecklist(newInput, rulesList);
}

// ───────────────────────── lock screen ─────────────────────────

async function initLockScreen() {
  let status;
  try {
    status = await apiFetch("/api/vault/status");
  } catch (err) {
    document.getElementById("lock-error").textContent = err.message;
    return;
  }
  const isFirstRun = !status.exists;

  document.getElementById("lock-sub").textContent = isFirstRun
    ? "Set a master password"
    : "Enter your master password";
  document.getElementById("confirm-field").classList.toggle("hidden", !isFirstRun);
  document.getElementById("hint-text").classList.toggle("hidden", !isFirstRun);
  document.getElementById("unlock-btn").textContent = isFirstRun ? "Create vault" : "Unlock";
  if (isFirstRun) attachPasswordChecklist(document.getElementById("password-input"), document.getElementById("pw-rules"));

  document.getElementById("restore-link").onclick = () => openBackupModal({ locked: true, vaultExists: !isFirstRun });

  document.getElementById("unlock-form").onsubmit = async (e) => {
    e.preventDefault();
    const password = document.getElementById("password-input").value;
    const confirm = document.getElementById("confirm-input").value;
    const errorEl = document.getElementById("lock-error");
    errorEl.textContent = "";

    if (!password) {
      errorEl.textContent = "Enter a password.";
      return;
    }
    if (isFirstRun) {
      if (password !== confirm) {
        errorEl.textContent = "Passwords don't match.";
        return;
      }
      if (!passwordIsStrong(password)) {
        errorEl.textContent = "The password must meet every rule in the checklist.";
        return;
      }
    }

    try {
      await apiFetch("/api/vault/unlock", jsonRequest("POST", { password }));
    } catch (err) {
      errorEl.textContent = err.message;
      return;
    }

    document.getElementById("lock-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.add("active");
    initShell();
  };
}

// ───────────────────────── shell / navigation ─────────────────────────

function initShell() {
  const sidebar = document.getElementById("sidebar-nav");
  sidebar.innerHTML = "";
  for (const item of NAV_ITEMS) {
    const el = document.createElement("div");
    el.className = "nav-item" + (item.key === activeScreen ? " active" : "");
    el.textContent = item.label;
    el.dataset.key = item.key;
    el.onclick = () => {
      activeScreen = item.key;
      renderShellNav();
      renderScreen();
      closeSidebar();
    };
    sidebar.appendChild(el);
  }

  const bkItem = document.createElement("div");
  bkItem.className = "nav-item nav-secondary";
  bkItem.textContent = "Backup and Restore";
  bkItem.onclick = () => { closeSidebar(); openBackupModal({ locked: false }); };
  sidebar.appendChild(bkItem);

  const pw = document.createElement("div");
  pw.className = "nav-item nav-secondary nav-tight";
  pw.textContent = "Change Master Password";
  pw.onclick = () => { closeSidebar(); openChangePasswordForm(); };
  sidebar.appendChild(pw);

  document.getElementById("hamburger-btn").onclick = () => toggleSidebar();
  document.getElementById("sidebar-backdrop").onclick = () => closeSidebar();

  renderScreen();
}

function toggleSidebar() {
  document.getElementById("sidebar-nav").classList.toggle("open");
  document.getElementById("sidebar-backdrop").classList.toggle("open");
}

function closeSidebar() {
  document.getElementById("sidebar-nav").classList.remove("open");
  document.getElementById("sidebar-backdrop").classList.remove("open");
}

function renderShellNav() {
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.key === activeScreen);
  });
}

function stopCarousel() {
  if (carouselTimer) {
    clearInterval(carouselTimer);
    carouselTimer = null;
  }
}

function renderScreen() {
  stopCarousel(); // the slideshow only runs while Home is on screen
  const content = document.getElementById("main-content");
  const screens = {
    home: renderHomeScreen,
    properties: renderPropertiesScreen,
    rental: renderRentalScreen,
    investments: renderInvestmentsScreen,
    vault: renderVaultScreen,
    accounts: renderAccountsScreen,
    meters: renderMetersScreen,
  };
  screens[activeScreen](content);
  addPrintButton(content, activeScreen);
  refreshNavAlerts();
}

// ───────────────────────── Print / PDF ─────────────────────────

const ICON_PRINT = `<svg viewBox="0 0 24 24"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>`;

// Pages whose printout can contain passwords / PINs / ID numbers ask first.
const SECRET_SCREENS = {
  accounts: "passwords, PINs and account numbers",
  vault: "ID numbers, passwords and PINs",
  investments: "registered / account numbers",
};

function addPrintButton(content, screen) {
  const header = content.querySelector(".screen-header");
  if (!header) return; // Home has no printout
  const addBtn = header.querySelector(".btn-primary");
  const printBtn = h("button", { class: "btn-secondary", type: "button", title: "Make a PDF to print", onclick: () => startExport(screen) });
  printBtn.innerHTML = ICON_PRINT + "<span>Print / PDF</span>";
  const box = h("div", { class: "header-actions" }, printBtn);
  if (addBtn) box.append(addBtn);
  header.append(box);
}

function startExport(screen) {
  if (!SECRET_SCREENS[screen]) return runExport(screen, false);

  const check = h("input", { type: "checkbox", id: "export-secrets" });
  const label = h("label", { class: "check-row", for: "export-secrets" }, check,
    h("span", { text: `Show the actual ${SECRET_SCREENS[screen]} on the printout` }));
  const note = h("p", { class: "export-note", text: "Leave this unticked for a safer copy where those details print as ••••••. If you tick it, the paper copy and the PDF file contain everything in plain text — keep both safe and delete the PDF afterwards." });
  const backdrop = h("div", { class: "modal-backdrop" });
  const cancel = h("button", { class: "btn-text", type: "button", text: "Cancel", onclick: () => backdrop.remove() });
  const go = h("button", { class: "btn-primary", type: "button", text: "Create PDF", onclick: () => { backdrop.remove(); runExport(screen, check.checked); } });
  backdrop.append(h("div", { class: "modal" }, h("h3", { text: "Print this page" }), label, note,
    h("div", { class: "modal-actions" }, cancel, go)));
  document.body.append(backdrop);
  go.focus();
}

async function runExport(screen, secrets) {
  showToast("Preparing your PDF…");
  try {
    const res = await apiFetch(`/api/export/${screen}`, jsonRequest("POST", { secrets }));
    const warn = res.unsupported_text
      ? " Warning: some text (for example Bengali or Hindi script) can't be printed correctly in the PDF — it will show as empty boxes. English text and numbers are fine."
      : "";
    showToast((res.opened
      ? "PDF opened — use the Print button in the viewer. A copy is saved in the data/exports folder."
      : `PDF saved here: ${res.path}`) + warn, warn ? 16000 : 9000);
  } catch (err) {
    showToast("Could not create the PDF: " + err.message, 9000, true);
  }
}

function showToast(message, ms = 4000, isError = false) {
  document.querySelectorAll(".toast").forEach((t) => t.remove());
  const t = h("div", { class: "toast" + (isError ? " error" : ""), role: "status", text: message });
  document.body.append(t);
  setTimeout(() => t.remove(), ms);
}

// ───────────────────────── masked values ─────────────────────────

function maskedSpan(value) {
  const span = document.createElement("span");
  span.className = "masked";
  let revealed = false;
  const render = () => {
    span.innerHTML = "";
    const text = document.createElement("span");
    text.textContent = value ? (revealed ? value : "•".repeat(Math.min(Math.max(value.length, 4), 12))) : "—";
    span.appendChild(text);
    if (value) {
      const eye = document.createElement("span");
      eye.className = "eye";
      eye.textContent = revealed ? "🙈" : "👁";
      span.appendChild(eye);
    }
  };
  span.onclick = () => {
    if (!value) return;
    revealed = !revealed;
    render();
    if (revealed) {
      setTimeout(() => {
        revealed = false;
        render();
      }, 8000);
    }
  };
  render();
  return span;
}

// One "label ........ value" row inside a card. `value` can be text, a Node,
// or empty (empty rows are skipped by the caller).
function kvRow(label, value, { strong = false } = {}) {
  return h("div", { class: "kv-row" },
    h("span", { class: "k", text: label }),
    h("span", { class: "v" + (strong ? " strong" : "") }, value));
}

// ───────────────────────── form builder ─────────────────────────

// A field spec looks like:
//   { key, label, required, type, full, placeholder, pattern, title,
//     inputmode, maxlength, uppercase, hint }
function buildField(spec, existing) {
  const wrap = h("div", { class: "field" + (spec.full ? " full" : "") });
  wrap.append(h("label", { text: spec.label + (spec.required ? " *" : "") }));

  const input = h("input", { type: spec.type || "text" });
  if (spec.required) input.required = true;
  if (spec.placeholder) input.placeholder = spec.placeholder;
  if (spec.pattern) input.pattern = spec.pattern;
  if (spec.title) input.title = spec.title;
  if (spec.inputmode) input.setAttribute("inputmode", spec.inputmode);
  if (spec.maxlength) input.maxLength = spec.maxlength;
  if (spec.type === "number") {
    if (spec.min !== undefined) input.min = spec.min;
    if (spec.max !== undefined) input.max = spec.max;
    input.step = "any";
  }

  let value = existing ? existing[spec.key] : "";
  if (spec.type === "date") value = toIsoDate(value);
  input.value = value === null || value === undefined ? "" : value;

  if (spec.uppercase) {
    input.addEventListener("input", () => {
      const pos = input.selectionStart;
      input.value = input.value.toUpperCase();
      input.setSelectionRange(pos, pos);
    });
  }

  wrap.append(input);
  if (spec.hint) wrap.append(h("div", { class: "hint", text: spec.hint }));
  return { wrap, input };
}

// Shrinks big phone/camera photos before they are stored, so the database
// stays small and the Home slideshow stays quick.
function processPhoto(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read that file."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("That file doesn't look like a picture."));
      img.onload = () => {
        const MAX = 1920;
        const scale = Math.min(1, MAX / Math.max(img.width, img.height));
        const w = Math.max(1, Math.round(img.width * scale));
        const hgt = Math.max(1, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = hgt;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, w, hgt);
        ctx.drawImage(img, 0, 0, w, hgt);
        resolve(canvas.toDataURL("image/jpeg", 0.88));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

/**
 * Generic add/edit dialog.
 *  fields:  array of field specs, or { custom: true, el, collect(data), validate() }
 *  wide:    two-column layout (used for forms with many fields)
 *  validate(data): optional extra check, return an error string or null
 */
function openGenericForm({ title, fields, existing, onSubmit, includePhoto, wide, validate }) {
  const backdrop = h("div", { class: "modal-backdrop" });
  const modal = h("div", { class: "modal" + (wide ? " wide" : "") });
  modal.append(h("h3", { text: title }));

  const form = h("form");
  const grid = h("div", { class: "fields-grid" });
  const inputs = {};
  const customs = [];
  let photoDataUrl = existing ? existing.photo || null : null;
  let photoPending = false;

  const saveBtn = h("button", { type: "submit", class: "btn-primary", text: "Save" });

  if (includePhoto) {
    const field = h("div", { class: "field full" });
    field.append(h("label", { text: "Photo (optional)" }));
    const fileInput = h("input", { type: "file", accept: "image/*" });
    const preview = h("img", { class: "photo-preview", alt: "" });
    const photoError = h("div", { class: "error-text" });
    if (photoDataUrl) preview.src = photoDataUrl; else preview.style.display = "none";
    fileInput.onchange = async () => {
      const file = fileInput.files[0];
      if (!file) return;
      photoError.textContent = "";
      photoPending = true;
      saveBtn.disabled = true;
      try {
        photoDataUrl = await processPhoto(file);
        preview.src = photoDataUrl;
        preview.style.display = "";
      } catch (err) {
        photoError.textContent = err.message;
      }
      photoPending = false;
      saveBtn.disabled = false;
    };
    field.append(fileInput, preview, photoError);
    grid.append(field);
  }

  for (const spec of fields) {
    if (spec.custom) {
      grid.append(spec.el);
      customs.push(spec);
      continue;
    }
    const { wrap, input } = buildField(spec, existing);
    grid.append(wrap);
    inputs[spec.key] = input;
  }
  form.append(grid);

  const formError = h("div", { class: "error-text" });
  const cancelBtn = h("button", { type: "button", class: "btn-text", text: "Cancel", onclick: () => backdrop.remove() });
  form.append(formError, h("div", { class: "modal-actions" }, cancelBtn, saveBtn));

  form.onsubmit = async (e) => {
    e.preventDefault();
    formError.textContent = "";
    if (photoPending) return;

    const data = {};
    for (const key in inputs) data[key] = inputs[key].value.trim();
    if (includePhoto) data.photo = photoDataUrl;

    for (const c of customs) {
      const problem = c.validate ? c.validate() : null;
      if (problem) { formError.textContent = problem; return; }
      c.collect(data);
    }
    const problem = validate ? validate(data) : null;
    if (problem) { formError.textContent = problem; return; }

    saveBtn.disabled = true;
    saveBtn.textContent = "Saving…";
    try {
      await onSubmit(data);
      backdrop.remove();
    } catch (err) {
      formError.textContent = err.message || "Could not save — please try again.";
      saveBtn.disabled = false;
      saveBtn.textContent = "Save";
    }
  };

  modal.append(form);
  backdrop.append(modal);
  document.body.append(backdrop);
  const first = form.querySelector("input:not([type=file]), select");
  if (first) first.focus();
}

// ───────────────────────── Renewal / maturity alerts ─────────────────────────
// A lease whose termination date, or an FD whose maturity date, falls within the
// next ALERT_DAYS days is flagged. Anything that passed in the last ALERT_DAYS
// days stays flagged as "overdue" until its date is edited or it is deleted.
const ALERT_DAYS = 30;
const ALERT_INVESTMENT_TYPES = ["FD"]; // add "RD", "NSC", "LIC" ... here to alert on those too

function daysUntil(value) {
  const iso = toIsoDate(value);
  if (!iso) return null;
  const [y, m, d] = iso.split("-").map(Number);
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((new Date(y, m - 1, d) - today) / 86400000);
}

// -> null when nothing to flag, else { days, level, when }
function alertFor(value) {
  const days = daysUntil(value);
  if (days === null || days > ALERT_DAYS || days < -ALERT_DAYS) return null;
  let when;
  if (days < 0) when = `${-days} day${days === -1 ? "" : "s"} ago`;
  else if (days === 0) when = "today";
  else if (days === 1) when = "tomorrow";
  else when = `in ${days} days`;
  return { days, level: days <= 7 ? "urgent" : "soon", when };
}

function alertBadge(text, a) {
  return h("span", { class: "alert-badge " + a.level, text });
}

async function loadAlerts() {
  const [rentals, investments] = await Promise.all([
    apiFetch("/api/rentals").catch(() => []),
    apiFetch("/api/investments").catch(() => []),
  ]);
  const out = [];
  for (const r of rentals) {
    const a = alertFor(r.tenure_end);
    if (a) out.push({ kind: "rental", screen: "rental", a, title: r.property_name || "Lease",
      what: a.days < 0 ? "Lease ended" : "Lease renewal due", date: r.tenure_end });
  }
  for (const i of investments) {
    if (!ALERT_INVESTMENT_TYPES.includes((i.investment_type || "").trim())) continue;
    const a = alertFor(i.maturity_date);
    if (a) out.push({ kind: "investment", screen: "investments", a,
      title: `${i.investment_type}${i.in_name ? " — " + i.in_name : ""}${i.principal_amount ? " (" + formatMoney(i.principal_amount) + ")" : ""}`,
      what: a.days < 0 ? "Matured" : "Matures", date: i.maturity_date });
  }
  out.sort((x, y) => x.a.days - y.a.days);
  return out;
}

// Red/amber count on the sidebar entries, so the signal is visible on every screen.
async function refreshNavAlerts() {
  let list;
  try { list = await loadAlerts(); } catch (err) { return; }
  document.querySelectorAll(".nav-item .nav-badge").forEach((b) => b.remove());
  for (const screen of ["rental", "investments"]) {
    const mine = list.filter((x) => x.screen === screen);
    if (!mine.length) continue;
    const el = document.querySelector(`.nav-item[data-key="${screen}"]`);
    if (!el) continue;
    const urgent = mine.some((x) => x.a.level === "urgent");
    el.append(h("span", { class: "nav-badge" + (urgent ? " urgent" : ""), text: String(mine.length),
      title: screen === "rental" ? "Leases ending within a month" : "FDs maturing within a month" }));
  }
}

function buildAlertPanel(list) {
  if (!list.length) return null;
  return h("div", { class: "card alert-panel" },
    h("div", { class: "alert-panel-title", text: `Needs attention — next ${ALERT_DAYS} days` }),
    list.map((x) => h("div", { class: "alert-row", onclick: () => {
        activeScreen = x.screen; renderShellNav(); renderScreen();
      } },
      h("div", { class: "alert-main" },
        h("div", { class: "alert-title", text: x.title }),
        h("div", { class: "alert-sub", text: `${x.what} · ${formatDate(toIsoDate(x.date))}` })),
      alertBadge(x.a.days < 0 ? `Overdue — ${x.a.when}` : x.a.when.charAt(0).toUpperCase() + x.a.when.slice(1), x.a))));
}

// ───────────────────────── Home ─────────────────────────

async function renderHomeScreen(content) {
  content.innerHTML = `<div class="empty-state">Loading…</div>`;
  let s, properties, alerts;
  try {
    [s, properties, alerts] = await Promise.all([
      apiFetch("/api/summary"),
      apiFetch("/api/properties"),
      loadAlerts().catch(() => []),
    ]);
  } catch (err) {
    content.innerHTML = errorBox(err.message);
    return;
  }

  const cards = [
    ["Properties", s.property_count],
    ["Active leases", s.active_leases],
    ["Total Monthly Rent", "Rs " + s.total_monthly_rent.toLocaleString("en-IN")],
    ["Advance paid (total)", "Rs " + s.total_advance_paid.toLocaleString("en-IN")],
    ["Invested (principal)", "Rs " + s.total_invested.toLocaleString("en-IN")],
    ["Depository Accounts", s.account_count],
    ["Electricity Meters", s.meter_count],
  ];

  content.innerHTML = "";
  const carouselHost = h("div");
  const alertPanel = buildAlertPanel(alerts);
  if (alertPanel) content.append(alertPanel);
  content.append(
    carouselHost,
    h("div", { class: "section-title", text: "Overview" }),
    h("div", { class: "stat-grid" },
      cards.map(([label, value]) =>
        h("div", { class: "card stat-card" },
          h("div", { class: "label", text: label }),
          h("div", { class: "value", text: String(value) })))),
  );
  buildCarousel(carouselHost, properties);
}

// ───────────────────────── Backup and Restore ─────────────────────────

function fmtSize(bytes) {
  if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
  return (bytes / 1024 / 1024).toFixed(1) + " MB";
}

function describeCounts(c) {
  if (!c) return "";
  const parts = [];
  const add = (n, one, many) => { if (n) parts.push(`${n} ${n === 1 ? one : many}`); };
  add(c.properties, "property", "properties");
  add(c.leases, "lease", "leases");
  add(c.accounts, "bank account", "bank accounts");
  add(c.investments, "investment", "investments");
  add(c.members, "family member", "family members");
  add(c.vault_entries, "vault document", "vault documents");
  add(c.meters, "meter", "meters");
  return parts.length ? parts.join(", ") : "no records";
}

function openBackupModal({ locked, vaultExists = true }) {
  const backdrop = h("div", { class: "modal-backdrop" });
  const modal = h("div", { class: "modal wide backup-modal" });
  const close = () => backdrop.remove();
  modal.append(h("h3", { text: "Backup and Restore" }));

  // ---- create ----
  if (!locked) {
    const result = h("div", { class: "backup-result" });
    const createBtn = h("button", { class: "btn-primary", type: "button", text: "Create backup now" });
    createBtn.onclick = async () => {
      createBtn.disabled = true;
      createBtn.textContent = "Creating…";
      result.className = "backup-result";
      result.textContent = "";
      try {
        const r = await apiFetch("/api/backup/create", jsonRequest("POST", {}));
        result.className = "backup-result ok";
        result.innerHTML = "";
        result.append(
          h("strong", { text: "Backup created ✓" }),
          h("div", { text: `${fmtSize(r.size)} · ${describeCounts(r.counts)}` }),
          h("div", { class: "path", text: r.path }),
          h("div", { text: r.revealed ? "Its folder has opened. Now attach this one file to an email (Gmail) or upload it to Google Drive." : "Attach this one file to an email (Gmail) or upload it to Google Drive." }));
      } catch (err) {
        result.className = "backup-result bad";
        result.textContent = err.message;
      }
      createBtn.disabled = false;
      createBtn.textContent = "Create another backup";
    };
    modal.append(
      h("div", { class: "backup-section" },
        h("h4", { text: "1 · Create a backup" }),
        h("p", { text: "Makes a single file containing everything — properties, rentals, vault, accounts and meters, with photos. The whole file is locked with your master password, so it is safe to e-mail to yourself or keep on Drive." }),
        createBtn, result));
  }

  // ---- restore ----
  const fileInput = h("input", { type: "file", accept: ".chitragupta-backup,application/octet-stream" });
  const pwInput = h("input", { type: "password", placeholder: "Master password used when the backup was made" });
  const restoreError = h("div", { class: "error-text" });
  const restoreBtn = h("button", { class: "btn-primary btn-danger", type: "button", text: "Restore this backup" });
  restoreBtn.onclick = async () => {
    restoreError.textContent = "";
    if (!fileInput.files[0]) { restoreError.textContent = "Choose the backup file first."; return; }
    if (!pwInput.value) { restoreError.textContent = "Enter the master password for that backup."; return; }
    const hasData = locked ? vaultExists : true;
    if (hasData) {
      const sure = await confirmDialog({
        title: "Replace the data on this laptop?",
        message: "Everything currently in the app will be replaced by the backup. (A safety copy of the current data is kept in the data folder.)",
        confirmLabel: "Yes, restore",
      });
      if (!sure) return;
    }
    restoreBtn.disabled = true;
    restoreBtn.textContent = "Restoring… this can take a few seconds";
    const form = new FormData();
    form.append("file", fileInput.files[0]);
    form.append("password", pwInput.value);
    try {
      const r = await apiFetch("/api/backup/restore", { method: "POST", body: form });
      alert(`Backup restored ✓\n\n${describeCounts(r.counts)}` +
        (r.created ? `\nBackup was made on ${r.created.replace("T", " at ")}.` : "") +
        `\n\nThe app will now ask for the master password again — use the password you just entered.`);
      location.reload();
    } catch (err) {
      restoreError.textContent = err.message;
      restoreBtn.disabled = false;
      restoreBtn.textContent = "Restore this backup";
    }
  };
  modal.append(
    h("div", { class: "backup-section" },
      h("h4", { text: locked ? "Restore from a backup file" : "2 · Restore from a backup file" }),
      h("p", { text: locked && !vaultExists
        ? "Setting up a new laptop? Choose your backup file and enter the master password that was in use when it was made."
        : "Choose a backup file made by this app and enter the master password that was in use when it was made. That password becomes this laptop's master password." }),
      h("div", { class: "field" }, h("label", { text: "Backup file" }), fileInput),
      h("div", { class: "field" }, h("label", { text: "Master password of that backup" }), pwInput),
      restoreError, restoreBtn));

  modal.append(h("div", { class: "modal-actions" }, h("button", { class: "btn-text", type: "button", text: "Close", onclick: close })));
  backdrop.append(modal);
  document.body.append(backdrop);
}

function buildCarousel(host, properties) {
  stopCarousel();
  const slides = properties.length > 0
    ? properties.map((p) => ({ title: p.name, sub: p.owner || "", photo: p.photo || null }))
    : [{ title: "No properties yet", sub: "Add a property with a photo and it will appear here.", photo: null }];

  const root = h("div", { class: "carousel" });
  const slideEls = slides.map((s, i) => {
    const slide = h("div", { class: "slide" + (i === 0 ? " active" : "") });
    if (s.photo) {
      const bg = h("div", { class: "slide-bg" });
      bg.style.backgroundImage = `url("${s.photo}")`;
      const img = h("img", { alt: s.title });
      img.src = s.photo;
      slide.append(bg, img);
    } else {
      const fallback = h("div", { class: "slide-fallback" });
      fallback.innerHTML = ICON_BUILDING;
      slide.append(fallback);
    }
    slide.append(h("div", { class: "slide-caption" },
      h("div", { class: "t", text: s.title }),
      h("div", { class: "s", text: s.sub })));
    root.append(slide);
    return slide;
  });

  let index = 0;
  const dots = [];

  function show(n) {
    index = (n + slides.length) % slides.length;
    slideEls.forEach((el, i) => el.classList.toggle("active", i === index));
    dots.forEach((d, i) => d.classList.toggle("active", i === index));
  }

  function restartTimer() {
    stopCarousel();
    if (slides.length > 1) carouselTimer = setInterval(() => show(index + 1), 4000);
  }

  if (slides.length > 1) {
    const prev = h("button", { class: "carousel-btn prev", type: "button", "aria-label": "Previous", text: "‹", onclick: () => { show(index - 1); restartTimer(); } });
    const next = h("button", { class: "carousel-btn next", type: "button", "aria-label": "Next", text: "›", onclick: () => { show(index + 1); restartTimer(); } });
    const dotBox = h("div", { class: "carousel-dots" });
    slides.forEach((_, i) => {
      const d = h("button", { type: "button", class: i === 0 ? "active" : "", "aria-label": `Slide ${i + 1}`, onclick: () => { show(i); restartTimer(); } });
      dots.push(d);
      dotBox.append(d);
    });
    root.append(prev, next, dotBox);
  }

  host.append(root);
  restartTimer();
}

// ───────────────────────── Depository Accounts ─────────────────────────

async function renderAccountsScreen(content) {
  content.innerHTML = "";
  content.append(
    h("div", { class: "screen-header" },
      h("h2", { text: "Depository Accounts" }),
      h("button", { class: "btn-primary", type: "button", text: "+ Add account", onclick: () => openAccountForm() })),
    h("div", { id: "accounts-wrap" }, h("div", { class: "empty-state", text: "Loading…" })));
  const wrap = document.getElementById("accounts-wrap");

  let accounts;
  try {
    accounts = await apiFetch("/api/accounts");
  } catch (err) {
    wrap.innerHTML = errorBox(err.message);
    return;
  }
  if (accounts.length === 0) {
    wrap.innerHTML = `<div class="empty-state">No accounts yet. Add the first one.</div>`;
    return;
  }

  const tbody = h("tbody");
  for (const a of accounts) {
    const plain = (text) => h("td", { text: text || "—" });
    const secret = (value) => h("td", {}, maskedSpan(value));
    tbody.append(h("tr", {},
      h("td", {}, h("strong", { text: a.institution })),
      plain(a.account_holder),
      plain(a.ifsc_code),
      secret(a.account_number),
      secret(a.customer_id),
      secret(a.login_id),
      secret(a.login_password),
      secret(a.transaction_password),
      secret(a.m_pin),
      secret(a.t_pin),
      secret(a.atm_pin),
      h("td", {}, actionButtons({
        compact: true,
        onEdit: () => openAccountForm(a),
        onDelete: () => confirmAndDelete({
          title: "Delete this account?",
          message: `${a.institution} — ${a.account_holder} will be removed.`,
          url: `/api/accounts/${a.id}`,
        }),
      }))));
  }

  const heads = ["Bank / Post Office", "Holder", "IFSC code", "Account no", "Customer ID", "Login ID", "Login password", "Transaction password", "M-PIN", "T-PIN", "ATM PIN", ""];
  wrap.innerHTML = "";
  wrap.append(h("div", { class: "card" },
    h("div", { class: "table-scroll" },
      h("table", {},
        h("thead", {}, h("tr", {}, heads.map((t) => h("th", { text: t })))),
        tbody))));
}

function openAccountForm(existing) {
  const fields = [
    { key: "institution", label: "Bank / Post Office", required: true },
    { key: "branch", label: "Branch" },
    {
      key: "ifsc_code", label: "IFSC code", uppercase: true, maxlength: 11,
      placeholder: "e.g. SBIN0001234", pattern: "[A-Za-z]{4}0[A-Za-z0-9]{6}",
      title: "11 characters: 4 letters, then 0, then 6 letters or digits (e.g. SBIN0001234)",
    },
    { key: "account_holder", label: "Account holder", required: true },
    { key: "account_number", label: "Account number", required: true },
    { key: "customer_id", label: "Customer ID" },
    { key: "login_id", label: "Login ID" },
    { key: "login_password", label: "Login password" },
    { key: "transaction_password", label: "Transaction password" },
    { key: "m_pin", label: "M-PIN" },
    { key: "t_pin", label: "T-PIN" },
    {
      key: "atm_pin", label: "ATM PIN", inputmode: "numeric", maxlength: 6,
      pattern: "[0-9]{4,6}", title: "4 to 6 digits",
    },
    { key: "nominee", label: "Nominee" },
  ];
  openGenericForm({
    title: existing ? "Edit account" : "Add account",
    fields,
    existing,
    wide: true,
    onSubmit: async (data) => {
      if (existing) await apiFetch(`/api/accounts/${existing.id}`, jsonRequest("PUT", data));
      else await apiFetch("/api/accounts", jsonRequest("POST", data));
      renderScreen();
    },
  });
}

// ───────────────────────── Personal Vault ─────────────────────────

const VAULT_CATEGORIES = [
  ["pan", "PAN Card"],
  ["aadhaar", "Aadhaar Card"],
  ["voter", "Voter ID"],
  ["ration", "Ration Card"],
  ["passport", "Passport"],
  ["other", "Other"],
];
const VAULT_CATEGORY_LABELS = Object.fromEntries(VAULT_CATEGORIES);
const VAULT_STANDARD_TYPES = VAULT_CATEGORIES.filter(([k]) => k !== "other");

// Each document type asks only for the details that belong to it.
// (The member already says whose it is, so PAN has no name field.)
const VAULT_FIELDS = {
  pan: [
    {
      key: "id_number", label: "PAN Number", required: true, uppercase: true, maxlength: 10,
      placeholder: "ABCDE1234F", pattern: "[A-Za-z]{5}[0-9]{4}[A-Za-z]",
      title: "10 characters: 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F)",
    },
  ],
  aadhaar: [
    {
      key: "id_number", label: "Aadhaar Number", required: true, inputmode: "numeric", maxlength: 14,
      placeholder: "1234 5678 9012", pattern: "[0-9]{4} ?[0-9]{4} ?[0-9]{4}",
      title: "12 digits (e.g. 1234 5678 9012)",
    },
    { key: "holder_name", label: "Name on Aadhaar (only if different)" },
    { key: "date_of_birth", label: "Date of Birth", type: "date" },
  ],
  voter: [
    { key: "id_number", label: "EPIC / Voter ID Number", required: true, uppercase: true },
    { key: "holder_name", label: "Name on Voter ID (only if different)" },
  ],
  ration: [
    { key: "id_number", label: "Ration Card Number", required: true },
    { key: "holder_name", label: "Head of family (name on card)" },
  ],
  passport: [
    {
      key: "id_number", label: "Passport Number", required: true, uppercase: true, maxlength: 8,
      placeholder: "K1234567", pattern: "[A-Za-z][0-9]{7}",
      title: "1 letter followed by 7 digits (e.g. K1234567)",
    },
    { key: "holder_name", label: "Name on passport (only if different)" },
    { key: "issue_date", label: "Issue date", type: "date" },
    { key: "expiry_date", label: "Expiry date", type: "date" },
  ],
  other: [
    { key: "id_number", label: "Document ID Number" },
    { key: "username", label: "Username / ID" },
    { key: "password", label: "Password" },
    { key: "pin", label: "PIN" },
  ],
};

let vaultSelectedMember = null; // member id, "unassigned", or null (= first member)

function vaultCategoryLabel(entry) {
  if (entry.category === "other") return entry.other_category_label || "Other";
  return VAULT_CATEGORY_LABELS[entry.category] || entry.category || "—";
}

function openMemberForm(existing) {
  openGenericForm({
    title: existing ? "Edit member" : "Add member",
    existing,
    fields: [
      { key: "name", label: "Member name", required: true, placeholder: "e.g. Dad" },
      { key: "relation", label: "Relation (optional)", placeholder: "e.g. Father, Mother, Self" },
    ],
    onSubmit: async (data) => {
      if (existing) {
        await apiFetch(`/api/vault-members/${existing.id}`, jsonRequest("PUT", data));
      } else {
        const res = await apiFetch("/api/vault-members", jsonRequest("POST", data));
        vaultSelectedMember = res.id;
      }
      renderScreen();
    },
  });
}

function vaultEntryCard(v, members) {
  const rows = [];
  if (v.category === "other") {
    if (v.id_number) rows.push(kvRow("Document ID number", maskedSpan(v.id_number)));
    if (v.username) rows.push(kvRow("Username / ID", maskedSpan(v.username)));
    if (v.password) rows.push(kvRow("Password", maskedSpan(v.password)));
    if (v.pin) rows.push(kvRow("PIN", maskedSpan(v.pin)));
  } else {
    if (v.id_number) rows.push(kvRow("ID number", maskedSpan(v.id_number)));
    if (v.holder_name) rows.push(kvRow(v.category === "ration" ? "Head of family" : "Name on document", v.holder_name));
    if (v.date_of_birth) rows.push(kvRow("Date of birth", formatDate(v.date_of_birth)));
    if (v.issue_date) rows.push(kvRow("Issue date", formatDate(v.issue_date)));
    if (v.expiry_date) rows.push(kvRow("Expiry date", formatDate(v.expiry_date)));
  }
  return h("div", { class: "card item-card vault-card" },
    h("div", { class: "item-head" },
      h("div", { class: "item-title", text: vaultCategoryLabel(v) }),
      v.service_name && v.service_name !== vaultCategoryLabel(v)
        ? h("span", { class: "chip", text: v.service_name }) : null),
    h("div", { class: "kv" }, rows),
    v.notes ? h("div", { class: "item-note", text: v.notes }) : null,
    h("div", { class: "item-actions" }, actionButtons({
      onEdit: () => openVaultForm(v, members),
      onDelete: () => confirmAndDelete({
        title: "Delete this document?",
        message: `${vaultCategoryLabel(v)} will be removed from the vault.`,
        url: `/api/vault-entries/${v.id}`,
      }),
    })));
}

async function renderVaultScreen(content) {
  content.innerHTML = "";
  content.append(
    h("div", { class: "screen-header" },
      h("h2", { text: "Personal Vault" }),
      h("button", { class: "btn-primary", type: "button", text: "+ Add member", onclick: () => openMemberForm() })),
    h("div", { id: "vault-wrap" }, h("div", { class: "empty-state", text: "Loading…" })));
  const wrap = document.getElementById("vault-wrap");

  let members, entries;
  try {
    [members, entries] = await Promise.all([apiFetch("/api/vault-members"), apiFetch("/api/vault-entries")]);
  } catch (err) {
    wrap.innerHTML = errorBox(err.message);
    return;
  }
  const memberIds = new Set(members.map((m) => m.id));
  const orphans = entries.filter((e) => !e.member_id || !memberIds.has(e.member_id));

  if (members.length === 0 && orphans.length === 0) {
    wrap.innerHTML = `<div class="empty-state">No members yet. Click <b>+ Add member</b>, then fill in their documents.</div>`;
    return;
  }

  // Tabs: one per member, plus "Unassigned" for older entries saved before members existed.
  const tabs = members.map((m) => ({ id: m.id, name: m.name, count: m.doc_count }));
  if (orphans.length) tabs.push({ id: "unassigned", name: "Unassigned", count: orphans.length });
  if (!tabs.some((t) => t.id === vaultSelectedMember)) vaultSelectedMember = tabs[0].id;

  const bar = h("div", { class: "member-tabs" });
  for (const t of tabs) {
    bar.append(h("button", {
      type: "button",
      class: "member-tab" + (t.id === vaultSelectedMember ? " active" : ""),
      text: `${t.name} (${t.count})`,
      onclick: () => { vaultSelectedMember = t.id; renderVaultScreen(content); },
    }));
  }
  wrap.innerHTML = "";
  wrap.append(bar);

  if (vaultSelectedMember === "unassigned") {
    wrap.append(h("p", { class: "muted", text: "These were saved before members existed. Click Edit on each and choose a member." }));
    const grid = h("div", { class: "cards-grid" });
    for (const v of orphans) grid.append(vaultEntryCard(v, members));
    wrap.append(grid);
    return;
  }

  const member = members.find((m) => m.id === vaultSelectedMember);
  const mine = entries.filter((e) => e.member_id === member.id);

  wrap.append(h("div", { class: "member-head" },
    h("div", {},
      h("div", { class: "item-title", text: member.name }),
      member.relation ? h("div", { class: "muted", text: member.relation }) : null),
    h("div", { class: "item-actions" }, actionButtons({
      onEdit: () => openMemberForm(member),
      onDelete: async () => {
        const n = mine.length;
        const ok = await confirmDialog({
          title: `Delete ${member.name}?`,
          message: n ? `${member.name} and their ${n} saved document${n === 1 ? "" : "s"} will be removed from the vault.`
                     : `${member.name} will be removed from the vault.`,
        });
        if (!ok) return;
        try {
          await apiFetch(`/api/vault-members/${member.id}`, { method: "DELETE" });
          vaultSelectedMember = null;
          renderScreen();
        } catch (err) { showToast(err.message); }
      },
    }))));

  const sections = [...VAULT_STANDARD_TYPES, ["other", "Other documents"]];
  for (const [cat, label] of sections) {
    const list = mine.filter((e) => (e.category || "other") === cat);
    const sec = h("div", { class: "vault-section" },
      h("div", { class: "vault-section-head" },
        h("h3", { text: label }),
        h("button", {
          type: "button", class: "btn-text",
          text: list.length ? "+ Add another" : (cat === "other" ? "+ Add other document" : "+ Add"),
          onclick: () => openVaultForm(null, members, { memberId: member.id, category: cat }),
        })));
    if (list.length) {
      const grid = h("div", { class: "cards-grid" });
      for (const v of list) grid.append(vaultEntryCard(v, members));
      sec.append(grid);
    } else {
      sec.append(h("div", { class: "muted vault-empty", text: "Not added yet." }));
    }
    wrap.append(sec);
  }
}

function openVaultForm(existing, members, preset) {
  const category = existing ? existing.category || "other" : preset.category;
  const label = VAULT_CATEGORY_LABELS[category];
  const backdrop = h("div", { class: "modal-backdrop" });
  const modal = h("div", { class: "modal" });
  modal.append(h("h3", { text: `${existing ? "Edit" : "Add"} ${label}` }));
  const form = h("form");

  const memberSelect = h("select");
  if (!(existing && existing.member_id)) memberSelect.append(h("option", { value: "", text: "— choose member —" }));
  for (const m of members) memberSelect.append(h("option", { value: String(m.id), text: m.name }));
  memberSelect.value = String(existing ? existing.member_id || "" : preset.memberId);
  memberSelect.required = true;
  form.append(h("div", { class: "field" }, h("label", { text: "Member *" }), memberSelect));

  const otherInput = h("input", { type: "text", placeholder: "e.g. Gas connection, Insurance portal" });
  otherInput.value = existing ? existing.other_category_label || "" : "";
  if (category === "other") {
    otherInput.required = true;
    form.append(h("div", { class: "field" }, h("label", { text: "Document name *" }), otherInput));
  }

  const inputs = {};
  for (const spec of VAULT_FIELDS[category]) {
    const { wrap, input } = buildField(spec, existing);
    form.append(wrap);
    inputs[spec.key] = input;
  }

  const notesInput = h("input", { type: "text" });
  notesInput.value = existing ? existing.notes || "" : "";
  form.append(h("div", { class: "field" }, h("label", { text: "Notes" }), notesInput));

  const formError = h("div", { class: "error-text" });
  const saveBtn = h("button", { type: "submit", class: "btn-primary", text: "Save" });
  const cancelBtn = h("button", { type: "button", class: "btn-text", text: "Cancel", onclick: () => backdrop.remove() });
  form.append(formError, h("div", { class: "modal-actions" }, cancelBtn, saveBtn));

  form.onsubmit = async (e) => {
    e.preventDefault();
    formError.textContent = "";
    const data = {
      member_id: memberSelect.value,
      service_name: "",
      category,
      other_category_label: category === "other" ? otherInput.value.trim() : "",
      notes: notesInput.value.trim(),
    };
    for (const key of ["id_number", "holder_name", "date_of_birth", "issue_date", "expiry_date", "username", "password", "pin"]) {
      data[key] = "";
    }
    for (const key in inputs) data[key] = inputs[key].value.trim();

    if (data.issue_date && data.expiry_date && data.expiry_date <= data.issue_date) {
      formError.textContent = "The expiry date must be after the issue date.";
      return;
    }
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving…";
    try {
      if (existing) await apiFetch(`/api/vault-entries/${existing.id}`, jsonRequest("PUT", data));
      else await apiFetch("/api/vault-entries", jsonRequest("POST", data));
      vaultSelectedMember = Number(data.member_id);
      backdrop.remove();
      renderScreen();
    } catch (err) {
      formError.textContent = err.message || "Could not save — please try again.";
      saveBtn.disabled = false;
      saveBtn.textContent = "Save";
    }
  };

  modal.append(form);
  backdrop.append(modal);
  document.body.append(backdrop);
  (category === "other" ? otherInput : Object.values(inputs)[0]).focus();
}

// ───────────────────────── Properties & Portfolios ─────────────────────────

async function renderPropertiesScreen(content) {
  content.innerHTML = "";
  content.append(
    h("div", { class: "screen-header" },
      h("h2", { text: "Properties and Portfolios" }),
      h("button", { class: "btn-primary", type: "button", text: "+ Add property", onclick: () => openPropertyForm() })),
    h("div", { id: "properties-wrap" }, h("div", { class: "empty-state", text: "Loading…" })));
  const wrap = document.getElementById("properties-wrap");

  let properties;
  try {
    properties = await apiFetch("/api/properties");
  } catch (err) {
    wrap.innerHTML = errorBox(err.message);
    return;
  }
  if (properties.length === 0) {
    wrap.innerHTML = `<div class="empty-state">No properties yet. Add the first one.</div>`;
    return;
  }

  const rowSpecs = [
    ["address", "Address"], ["road_name", "Road"], ["holding_no", "Holding no"], ["ward_no", "Ward no"],
    ["deed_no", "Deed no"],
    ["registration_date", "Registration date", formatDate],
    ["mouza", "Mouza"], ["jl_no", "JL no"], ["khatian", "Khatian"], ["dag_no", "Dag no"],
  ];

  const grid = h("div", { class: "cards-grid" });
  for (const p of properties) {
    const rows = [];
    for (const [key, label, fmt] of rowSpecs) {
      if (p[key]) rows.push(kvRow(label, fmt ? fmt(p[key]) : p[key]));
    }
    const card = h("div", { class: "card item-card" });
    if (p.photo) {
      const cover = h("img", { class: "card-cover", alt: p.name });
      cover.src = p.photo;
      card.append(cover);
    }
    card.append(
      h("div", { class: "item-head" },
        h("div", {},
          h("div", { class: "item-title", text: p.name }),
          h("div", { class: "item-sub", text: p.owner || "Owner not set" }))),
      h("div", { class: "kv" }, rows),
      h("div", { class: "item-actions" }, actionButtons({
        onEdit: () => openPropertyForm(p),
        onDelete: () => confirmAndDelete({
          title: "Delete this property?",
          message: `"${p.name}" will be removed.`,
          url: `/api/properties/${p.id}`,
        }),
      })));
    grid.append(card);
  }
  wrap.innerHTML = "";
  wrap.append(grid);
}

function openPropertyForm(existing) {
  const fields = [
    { key: "name", label: "Property name", required: true },
    { key: "owner", label: "Owner" },
    { key: "address", label: "Address", full: true },
    { key: "road_name", label: "Road name" },
    { key: "holding_no", label: "Holding number" },
    { key: "ward_no", label: "Ward number" },
    { key: "deed_no", label: "Deed no" },
    { key: "registration_date", label: "Registration date", type: "date" },
    { key: "mouza", label: "Mouza" },
    { key: "jl_no", label: "JL no" },
    { key: "khatian", label: "Khatian" },
    { key: "dag_no", label: "Dag no" },
  ];
  openGenericForm({
    title: existing ? "Edit property" : "Add property",
    fields,
    existing,
    includePhoto: true,
    wide: true,
    onSubmit: async (data) => {
      if (existing) await apiFetch(`/api/properties/${existing.id}`, jsonRequest("PUT", data));
      else await apiFetch("/api/properties", jsonRequest("POST", data));
      renderScreen();
    },
  });
}

// ───────────────────────── Rental & Cashflow ─────────────────────────

async function renderRentalScreen(content) {
  content.innerHTML = "";
  content.append(
    h("div", { class: "screen-header" },
      h("h2", { text: "Rental and Cashflow" }),
      h("button", { class: "btn-primary", type: "button", text: "+ Add lease", onclick: () => openRentalForm() })),
    h("div", { id: "rental-wrap" }, h("div", { class: "empty-state", text: "Loading…" })));
  const wrap = document.getElementById("rental-wrap");

  let rentals;
  try {
    rentals = await apiFetch("/api/rentals");
  } catch (err) {
    wrap.innerHTML = errorBox(err.message);
    return;
  }
  if (rentals.length === 0) {
    wrap.innerHTML = `<div class="empty-state">No leases yet. Add the first one.</div>`;
    return;
  }

  const grid = h("div", { class: "cards-grid" });
  for (const r of rentals) {
    const rows = [];
    if (r.monthly_rent) rows.push(kvRow("Total Monthly Rent", formatMoney(r.monthly_rent), { strong: true }));
    if (r.start_date) rows.push(kvRow("Lease start", formatDate(r.start_date)));
    if (r.tenure) rows.push(kvRow("Tenure", r.tenure));
    if (r.tenure_end) rows.push(kvRow("Lease termination", formatDate(r.tenure_end)));
    if (r.next_increment_date || r.escalation_percent) {
      const bits = [];
      if (r.next_increment_date) bits.push(formatDate(r.next_increment_date));
      if (r.escalation_percent) bits.push(`(${formatPercent(r.escalation_percent)})`);
      rows.push(kvRow("Next increment", bits.join(" ")));
    }
    if (r.area) rows.push(kvRow("Area", /^[\d,.\s]+$/.test(String(r.area)) ? `${String(r.area).trim()} sq ft` : r.area));
    if (r.advance_paid) rows.push(kvRow("Advance paid", formatMoney(r.advance_paid)));

    const payout = h("div", { class: "payout-box" }, h("div", { class: "payout-title", text: "Rent deposited to" }));
    if (r.deposits.length === 0) {
      payout.append(h("div", { class: "payout-line" },
        h("span", { class: "where", text: "Not set — use Edit to add who receives the rent." })));
    }
    for (const d of r.deposits) {
      const who = (d.holder_name || d.account_holder || "—") + (d.share_percent !== null && d.share_percent !== undefined ? ` · ${d.share_percent}%` : "");
      const linked = d.account_id && d.bank;
      const share = (d.share_percent !== null && d.share_percent !== undefined && r.monthly_rent)
        ? toNumber(r.monthly_rent) * Number(d.share_percent) / 100 : null;
      payout.append(h("div", { class: "payout-line" },
        h("span", { class: "who", text: who + (share !== null ? ` — ${rupees(share)}` : "") }),
        h("span", {
          class: "where" + (linked ? "" : " unlinked"),
          text: linked ? `${d.bank}${d.account_last4 ? " · …" + d.account_last4 : ""}` : "No account linked",
        })));
    }

    if (r.deposits.length && r.monthly_rent) {
      payout.append(h("div", { class: "payout-line payout-total" },
        h("span", { class: "who", text: "Total Rent" }),
        h("span", { class: "where", text: rupees(toNumber(r.monthly_rent)) })));
    }

    const leaseAlert = alertFor(r.tenure_end);
    grid.append(h("div", { class: "card item-card" + (leaseAlert ? " has-alert " + leaseAlert.level : "") },
      h("div", { class: "item-head" },
        h("div", {},
          h("div", { class: "item-title", text: r.property_name })),
        leaseAlert ? alertBadge(leaseAlert.days < 0 ? `Lease ended ${leaseAlert.when}` : `Renewal due ${leaseAlert.when}`, leaseAlert) : null),
      h("div", { class: "kv" }, rows),
      payout,
      h("div", { class: "item-actions" }, actionButtons({
        onEdit: () => openRentalForm(r),
        onDelete: () => confirmAndDelete({
          title: "Delete this lease?",
          message: `The lease for "${r.property_name}" will be removed.`,
          url: `/api/rentals/${r.id}`,
        }),
      }))));
  }
  wrap.innerHTML = "";
  wrap.append(grid);
}

// The "who receives the rent, into which bank account" block of the lease form.
function buildDepositsEditor(existingDeposits, accounts) {
  const section = h("div", { class: "dep-section" });
  section.append(
    h("h4", { text: "Rent deposited to" }),
    h("div", {
      class: "hint",
      text: accounts.length
        ? "Add one line for each person who receives rent. For a 50-50 split, add two lines and enter 50 in each Share box. Bank accounts come from the Depository Accounts page."
        : "No bank accounts are saved yet. Add them under Depository Accounts first, then you can pick them here. You can still type the holder names now.",
    }));

  section.append(h("div", { class: "dep-row" },
    h("div", { class: "dep-head", text: "Account holder" }),
    h("div", { class: "dep-head", text: "Bank account" }),
    h("div", { class: "dep-head", text: "Share %" }),
    h("div")));

  const rowsBox = h("div");
  section.append(rowsBox);
  const rows = [];

  function addRow(dep) {
    const holder = h("input", { type: "text", placeholder: "Name" });
    holder.value = (dep && dep.holder_name) || "";
    const select = h("select");
    select.append(h("option", { value: "", text: "Select bank account" }));
    for (const a of accounts) {
      const last4 = a.account_number ? ` (…${a.account_number.slice(-4)})` : "";
      select.append(h("option", { value: String(a.id), text: `${a.institution} — ${a.account_holder}${last4}` }));
    }
    select.value = dep && dep.account_id ? String(dep.account_id) : "";
    const share = h("input", { type: "number", min: "0", max: "100", step: "any", placeholder: "%" });
    share.value = dep && dep.share_percent !== null && dep.share_percent !== undefined ? dep.share_percent : "";

    // Picking an account fills in the holder's name if it's still empty.
    select.onchange = () => {
      if (!holder.value.trim() && select.value) {
        const acc = accounts.find((a) => String(a.id) === select.value);
        if (acc) holder.value = acc.account_holder;
      }
    };

    const rowEl = h("div", { class: "dep-row" });
    const remove = h("button", { class: "act-btn act-delete icon-only dep-remove", type: "button", title: "Remove this line", "aria-label": "Remove this line" });
    remove.innerHTML = ICON_X;
    const entry = { rowEl, holder, select, share };
    remove.onclick = () => {
      rows.splice(rows.indexOf(entry), 1);
      rowEl.remove();
      if (rows.length === 0) addRow(null); // always keep one line on screen
    };
    rowEl.append(holder, select, share, remove);
    rowsBox.append(rowEl);
    rows.push(entry);
  }

  (existingDeposits && existingDeposits.length ? existingDeposits : [null]).forEach(addRow);
  section.append(h("button", { class: "link-btn", type: "button", text: "+ Add another recipient", onclick: () => addRow(null) }));

  function collectRows() {
    return rows
      .map((r) => ({
        holder_name: r.holder.value.trim(),
        account_id: r.select.value ? Number(r.select.value) : null,
        share_percent: r.share.value === "" ? null : Number(r.share.value),
      }))
      .filter((d) => d.holder_name || d.account_id !== null || d.share_percent !== null);
  }

  return {
    custom: true,
    el: section,
    validate() {
      const filled = collectRows();
      const withShare = filled.filter((d) => d.share_percent !== null);
      if (withShare.length === 0) return null;
      if (withShare.length !== filled.length) {
        return "Enter a Share % for every recipient, or leave all the Share boxes blank.";
      }
      const total = withShare.reduce((sum, d) => sum + d.share_percent, 0);
      if (Math.abs(total - 100) > 0.01) {
        return `The shares must add up to 100% (they add up to ${Math.round(total * 100) / 100}% now).`;
      }
      return null;
    },
    collect(data) {
      data.deposits = collectRows();
    },
  };
}

async function openRentalForm(existing) {
  let accounts = [];
  try {
    accounts = await apiFetch("/api/accounts");
  } catch (err) {
    alert(err.message);
    return;
  }

  const fields = [
    { key: "property_name", label: "Company name", required: true },
    { key: "area", label: "Area (sq ft)", inputmode: "decimal", placeholder: "e.g. 1200" },
    { key: "start_date", label: "Lease start date", type: "date" },
    { key: "tenure", label: "Tenure", placeholder: "e.g. 5 years" },
    { key: "tenure_end", label: "Lease termination date", type: "date" },
    { key: "next_increment_date", label: "Next increment date", type: "date" },
    { key: "monthly_rent", label: "Monthly rent", inputmode: "decimal" },
    { key: "escalation_percent", label: "Escalation %", inputmode: "decimal" },
    { key: "advance_paid", label: "Advance paid", inputmode: "decimal" },
    buildDepositsEditor(existing ? existing.deposits : [], accounts),
  ];
  openGenericForm({
    title: existing ? "Edit lease" : "Add lease",
    fields,
    existing,
    wide: true,
    onSubmit: async (data) => {
      if (existing) await apiFetch(`/api/rentals/${existing.id}`, jsonRequest("PUT", data));
      else await apiFetch("/api/rentals", jsonRequest("POST", data));
      renderScreen();
    },
  });
}

// ───────────────────────── Investments ─────────────────────────

const INVESTMENT_TYPES = ["LIC", "NSC", "FD", "RD", "PPF", "Mutual Fund", "Other"];
const INVESTMENT_ORDER = ["LIC", "NSC", "FD"]; // shown first, in the order of the paper chart

function toNumber(v) {
  if (v === null || v === undefined || v === "") return 0;
  const n = Number(String(v).replace(/,/g, "").replace(/rs\.?/i, "").trim());
  return Number.isFinite(n) ? n : 0;
}

function rupees(n) {
  return "Rs " + n.toLocaleString("en-IN", { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 });
}

async function renderInvestmentsScreen(content) {
  content.innerHTML = "";
  content.append(
    h("div", { class: "screen-header" },
      h("h2", { text: "Investments" }),
      h("button", { class: "btn-primary", type: "button", text: "+ Add investment", onclick: () => openInvestmentForm() })),
    h("div", { id: "investments-wrap" }, h("div", { class: "empty-state", text: "Loading…" })));
  const wrap = document.getElementById("investments-wrap");

  let items;
  try {
    items = await apiFetch("/api/investments");
  } catch (err) {
    wrap.innerHTML = errorBox(err.message);
    return;
  }
  if (items.length === 0) {
    wrap.innerHTML = `<div class="empty-state">No investments yet. Add the first one.</div>`;
    return;
  }

  // group by type: LIC, NSC, FD first (as on the chart), then any others A–Z
  const groups = new Map();
  for (const it of items) {
    const key = (it.investment_type || "Other").trim();
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(it);
  }
  const rank = (t) => { const i = INVESTMENT_ORDER.indexOf(t); return i === -1 ? 99 : i; };
  const types = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));

  const th = (t, cls) => h("th", { class: cls || null, text: t });
  const heads = ["No.", "Principal Amount", "In whose name", "Branch", "Registered / account no", "Date of issue", "Date of maturity", "Maturity Amount", ""];
  let grandPrincipal = 0, grandMaturity = 0;
  wrap.innerHTML = "";

  for (const type of types) {
    const list = groups.get(type);
    const principal = list.reduce((sum, i) => sum + toNumber(i.principal_amount), 0);
    const maturity = list.reduce((sum, i) => sum + toNumber(i.maturity_amount), 0);
    grandPrincipal += principal;
    grandMaturity += maturity;

    const tbody = h("tbody");
    list.forEach((i, n) => {
      const matAlert = ALERT_INVESTMENT_TYPES.includes(type) ? alertFor(i.maturity_date) : null;
      tbody.append(h("tr", { class: matAlert ? "has-alert " + matAlert.level : null },
        h("td", { text: String(n + 1) }),
        h("td", { class: "num", text: i.principal_amount ? formatMoney(i.principal_amount) : "—" }),
        h("td", { text: i.in_name || "—" }),
        h("td", { text: i.branch || "—" }),
        h("td", {}, maskedSpan(i.reg_account_no)),
        h("td", { text: formatDate(i.issue_date) || "—" }),
        h("td", {}, formatDate(i.maturity_date) || "—",
          matAlert ? h("div", {}, alertBadge(matAlert.days < 0 ? `Matured ${matAlert.when}` : `Matures ${matAlert.when}`, matAlert)) : null),
        h("td", { class: "num", text: i.maturity_amount ? formatMoney(i.maturity_amount) : "—" }),
        h("td", {}, actionButtons({
          compact: true,
          onEdit: () => openInvestmentForm(i),
          onDelete: () => confirmAndDelete({
            title: "Delete this investment?",
            message: `${type}${i.in_name ? " — " + i.in_name : ""}${i.principal_amount ? " (" + formatMoney(i.principal_amount) + ")" : ""} will be removed.`,
            url: `/api/investments/${i.id}`,
          }),
        }))));
    });
    const tfoot = h("tfoot", {}, h("tr", { class: "subtotal" },
      h("td", { text: "" }),
      h("td", { class: "num", text: rupees(principal) }),
      h("td", { colspan: "5", text: `Total — ${type}` }),
      h("td", { class: "num", text: rupees(maturity) }),
      h("td", { text: "" })));

    wrap.append(h("div", { class: "card invest-group" },
      h("div", { class: "invest-head" },
        h("span", { class: "chip big", text: type }),
        h("span", { class: "invest-count", text: `${list.length} Investment${list.length === 1 ? "" : "s"}` })),
      h("div", { class: "table-scroll" },
        h("table", {}, h("thead", {}, h("tr", {}, heads.map((t, i) => th(t, i === 1 || i === 7 ? "num" : null)))), tbody, tfoot))));
  }

  wrap.append(h("div", { class: "card grand-total" },
    h("div", {}, h("div", { class: "label", text: "Grand total — Principal Amount" }), h("div", { class: "gt-value", text: rupees(grandPrincipal) })),
    h("div", {}, h("div", { class: "label", text: "Grand total — Maturity Amount" }), h("div", { class: "gt-value", text: rupees(grandMaturity) })),
    h("div", {}, h("div", { class: "label", text: "All types" }), h("div", { class: "gt-value", text: `${items.length} Investment${items.length === 1 ? "" : "s"}` }))));
}

function openInvestmentForm(existing) {
  // type picker: presets, or "Other" with a typed name
  const stored = existing ? (existing.investment_type || "") : "";
  const isPreset = INVESTMENT_TYPES.includes(stored) && stored !== "Other";
  const select = h("select");
  for (const t of INVESTMENT_TYPES) select.append(h("option", { value: t, text: t === "Other" ? "Other (specify)" : t }));
  select.value = !existing ? "FD" : isPreset ? stored : "Other";
  const otherInput = h("input", { type: "text", placeholder: "e.g. Post Office MIS, Kisan Vikas Patra" });
  otherInput.value = existing && !isPreset && stored !== "Other" ? stored : "";
  const otherField = h("div", { class: "field" }, h("label", { text: "Specify type of investment *" }), otherInput);
  const syncOther = () => { otherField.classList.toggle("hidden", select.value !== "Other"); otherInput.required = select.value === "Other"; };
  select.onchange = syncOther;
  syncOther();
  const typeBlock = h("div", { class: "field full type-block" },
    h("label", { text: "Type of investment *" }), select, otherField);

  const fields = [
    { custom: true, el: typeBlock,
      validate: () => (select.value === "Other" && !otherInput.value.trim() ? "Please specify the type of investment." : null),
      collect: (data) => { data.investment_type = select.value === "Other" ? otherInput.value.trim() : select.value; } },
    { key: "principal_amount", label: "Principal Amount", required: true, inputmode: "decimal", pattern: "[0-9,]+(\\.[0-9]+)?", title: "Numbers only, e.g. 300000 or 3,00,000" },
    { key: "in_name", label: "In whose name" },
    { key: "branch", label: "Branch" },
    { key: "reg_account_no", label: "Registered / account number" },
    { key: "issue_date", label: "Date of issue", type: "date" },
    { key: "maturity_date", label: "Date of maturity", type: "date" },
    { key: "maturity_amount", label: "Maturity Amount", inputmode: "decimal", pattern: "[0-9,]+(\\.[0-9]+)?", title: "Numbers only, e.g. 450000 or 4,50,000" },
  ];
  openGenericForm({
    title: existing ? "Edit investment" : "Add investment",
    fields,
    existing,
    wide: true,
    validate: (d) => (d.issue_date && d.maturity_date && d.maturity_date < d.issue_date
      ? "The date of maturity can't be before the date of issue." : null),
    onSubmit: async (data) => {
      if (existing) await apiFetch(`/api/investments/${existing.id}`, jsonRequest("PUT", data));
      else await apiFetch("/api/investments", jsonRequest("POST", data));
      renderScreen();
    },
  });
}

// ───────────────────────── Electricity Meters ─────────────────────────

async function renderMetersScreen(content) {
  content.innerHTML = "";
  content.append(
    h("div", { class: "screen-header" },
      h("h2", { text: "Electricity Meters" }),
      h("button", { class: "btn-primary", type: "button", text: "+ Add meter", onclick: () => openMeterForm() })),
    h("div", { id: "meters-wrap" }, h("div", { class: "empty-state", text: "Loading…" })));
  const wrap = document.getElementById("meters-wrap");

  let meters;
  try {
    meters = await apiFetch("/api/meters");
  } catch (err) {
    wrap.innerHTML = errorBox(err.message);
    return;
  }
  if (meters.length === 0) {
    wrap.innerHTML = `<div class="empty-state">No meters yet. Add the first one.</div>`;
    return;
  }

  const tbody = h("tbody");
  // Some meters have their deposit adjusted and are left blank; the total simply skips them.
  const totalDeposit = meters.reduce((sum, m) => sum + toNumber(m.deposit_amount), 0);
  for (const m of meters) {
    tbody.append(h("tr", {},
      h("td", {}, h("strong", { text: m.property_name })),
      h("td", { text: m.installation_no || "—" }),
      h("td", { text: m.meter_no || "—" }),
      h("td", { text: m.meter_provided_to || "—" }),
      h("td", { text: m.consumer_id || "—" }),
      h("td", { text: m.discom_office || "—" }),
      h("td", { text: m.deposit_amount ? formatMoney(m.deposit_amount) : "—" }),
      h("td", {}, actionButtons({
        compact: true,
        onEdit: () => openMeterForm(m),
        onDelete: () => confirmAndDelete({
          title: "Delete this meter?",
          message: `The meter held by "${m.property_name}" will be removed.`,
          url: `/api/meters/${m.id}`,
        }),
      }))));
  }
  wrap.innerHTML = "";
  wrap.append(h("div", { class: "card" },
    h("div", { class: "table-scroll" },
      h("table", {},
        h("thead", {}, h("tr", {}, ["Name of meter holder", "Installation no", "Meter no", "Meter provided to", "Consumer ID", "Discom / office", "Security deposit", ""].map((t) => h("th", { text: t })))),
        tbody,
        h("tfoot", {}, h("tr", { class: "total-row" },
          h("td", { colspan: "6", text: "Total security deposit" }),
          h("td", {}, h("strong", { text: rupees(totalDeposit) })),
          h("td")))))));
}

function openMeterForm(existing) {
  const fields = [
    { key: "property_name", label: "Name of meter holder", required: true },
    { key: "installation_no", label: "Installation number" },
    { key: "meter_no", label: "Meter number" },
    { key: "meter_provided_to", label: "Meter provided to" },
    { key: "consumer_id", label: "Consumer ID" },
    { key: "discom_office", label: "Discom / office" },
    { key: "deposit_amount", label: "Security deposit (leave blank if adjusted)", inputmode: "decimal" },
  ];
  openGenericForm({
    title: existing ? "Edit meter" : "Add meter",
    fields,
    existing,
    onSubmit: async (data) => {
      if (existing) await apiFetch(`/api/meters/${existing.id}`, jsonRequest("PUT", data));
      else await apiFetch("/api/meters", jsonRequest("POST", data));
      renderScreen();
    },
  });
}

// ───────────────────────── boot ─────────────────────────

initLockScreen();
