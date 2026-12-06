"""
Builds the printable PDF for each screen (properties, rentals, vault,
accounts, meters). Uses reportlab, and a bundled DejaVu Sans font so names
typed in any language (Bengali, Hindi, ...) print correctly instead of as
empty boxes.
"""

import base64
import io
import re
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, KeepTogether, PageTemplate, Paragraph,
    Spacer, Table, TableStyle,
)
from reportlab.platypus.flowables import HRFlowable

FONT_DIR = Path(__file__).parent / "static" / "fonts"
pdfmetrics.registerFont(TTFont("Body", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")

NAVY = colors.HexColor("#17365f")
GOLD = colors.HexColor("#b8892f")
GREY = colors.HexColor("#5b6b82")
LINE = colors.HexColor("#d5deea")
TINT = colors.HexColor("#eef4fb")
MASK = "••••••"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

SCREEN_TITLES = {
    "properties": "Properties and Portfolios",
    "rental": "Rental and Cashflow",
    "vault": "Personal Vault",
    "investments": "Investments",
    "accounts": "Depository Accounts",
    "meters": "Electricity Meters",
}

ST = {
    "label": ParagraphStyle("label", fontName="Body", fontSize=8, leading=10.5, textColor=GREY),
    "value": ParagraphStyle("value", fontName="Body", fontSize=9, leading=12, textColor=colors.black),
    "h1": ParagraphStyle("h1", fontName="Body-Bold", fontSize=16, leading=20, textColor=NAVY),
    "title": ParagraphStyle("title", fontName="Body-Bold", fontSize=12.5, leading=16, textColor=NAVY),
    "sub": ParagraphStyle("sub", fontName="Body", fontSize=8.5, leading=11, textColor=GREY),
    "cell": ParagraphStyle("cell", fontName="Body", fontSize=7.5, leading=10),
    "head": ParagraphStyle("head", fontName="Body-Bold", fontSize=7.5, leading=10, textColor=colors.white),
    "note": ParagraphStyle("note", fontName="Body", fontSize=8, leading=10.5, textColor=GREY),
    "empty": ParagraphStyle("empty", fontName="Body", fontSize=10, textColor=GREY, alignment=TA_CENTER),
}


def esc(text) -> str:
    """Escape text for reportlab's mini-HTML so user input can't break layout."""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if text not in (None, "") else "—")


def fdate(value) -> str:
    if not value:
        return "—"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(value))
    return f"{int(m[3])} {MONTHS[int(m[2]) - 1]} {m[1]}" if m else str(value)


def _indian(n: float) -> str:
    neg, n = n < 0, abs(n)
    whole, _, frac = f"{n:.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        whole = head + "," + tail
    frac = "" if frac == "00" else "." + frac
    return ("-" if neg else "") + whole + frac


def fmoney(value) -> str:
    if value in (None, ""):
        return "—"
    try:
        return "Rs " + _indian(float(str(value).replace(",", "").replace("Rs", "").strip()))
    except ValueError:
        return str(value)


def secret(value, show) -> str:
    if value in (None, ""):
        return "—"
    return value if show else MASK


def P(text, style="value"):
    return Paragraph(esc(text) if not str(text).startswith("<") else text, ST[style])


# ───────────── page furniture ─────────────

def _build(story, title, include_secrets, pagesize):
    buf = io.BytesIO()
    printed = datetime.now().strftime("%d %b %Y, %I:%M %p").lstrip("0")
    w, h = pagesize

    def furniture(canv, doc):
        canv.saveState()
        canv.setFillColor(NAVY)
        canv.setFont("Body-Bold", 15)
        canv.drawString(18 * mm, h - 15 * mm, "Diary of Chitragupta")
        canv.setFont("Body", 10)
        canv.setFillColor(GREY)
        canv.drawRightString(w - 18 * mm, h - 15 * mm, title)
        canv.setStrokeColor(GOLD)
        canv.setLineWidth(1.2)
        canv.line(18 * mm, h - 18.5 * mm, w - 18 * mm, h - 18.5 * mm)
        canv.setFont("Body", 7.5)
        canv.setFillColor(GREY)
        note = "CONFIDENTIAL — contains passwords and PINs in readable form. Keep safe." if include_secrets \
            else "CONFIDENTIAL — passwords, PINs and ID numbers are hidden in this copy."
        canv.drawString(18 * mm, 10 * mm, f"Printed {printed}   ·   {note}")
        canv.drawRightString(w - 18 * mm, 10 * mm, f"Page {doc.page}")
        canv.restoreState()

    doc = BaseDocTemplate(buf, pagesize=pagesize, title=f"Diary of Chitragupta — {title}",
                          author="Diary of Chitragupta",
                          leftMargin=18 * mm, rightMargin=18 * mm, topMargin=24 * mm, bottomMargin=16 * mm)
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")],
                                       onPage=furniture)])
    doc.build(story)
    return buf.getvalue()


def _heading(title, count, noun):
    return [Paragraph(esc(title), ST["h1"]),
            Paragraph(f"{count} " + (noun if count == 1 else (noun[:-1] + "ies" if noun.endswith("y") else noun + "s")), ST["sub"]),
            Spacer(1, 3 * mm)]


def _kv_card(title, subtitle, rows, width, extra=None, notes=None, photo=None, badge=None):
    """One record: title bar, then label/value pairs in two columns."""
    head = [[P(title, "title"), P(badge, "sub") if badge else ""]]
    ht = Table(head, colWidths=[width * 0.75, width * 0.25])
    ht.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TINT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("LINEABOVE", (0, 0), (-1, 0), 1.2, GOLD),
                            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    parts = [ht]
    if subtitle:
        parts.append(Spacer(1, 1.5 * mm)); parts.append(P(subtitle, "sub"))
    if photo:
        parts.append(Spacer(1, 2 * mm)); parts.append(photo)
    # pair rows into two label/value columns
    cells = []
    for i in range(0, len(rows), 2):
        pair = rows[i:i + 2]
        row = []
        for label, value in pair:
            row += [P(label, "label"), P(value)]
        while len(row) < 4:
            row += ["", ""]
        cells.append(row)
    if cells:
        t = Table(cells, colWidths=[width * 0.17, width * 0.33, width * 0.17, width * 0.33])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                               ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))
        parts.append(Spacer(1, 1.5 * mm)); parts.append(t)
    if extra:
        parts.append(Spacer(1, 2.5 * mm)); parts.extend(extra)
    if notes:
        parts.append(Spacer(1, 2 * mm)); parts.append(Paragraph(f"<b>Notes:</b> {esc(notes)}", ST["note"]))
    parts.append(Spacer(1, 7 * mm))
    return KeepTogether(parts)


def _photo(data_url, max_w=62 * mm, max_h=40 * mm):
    if not data_url or "," not in data_url:
        return None
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1])
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(io.BytesIO(raw)).getSize()
        scale = min(max_w / iw, max_h / ih)
        img = Image(io.BytesIO(raw), width=iw * scale, height=ih * scale)
        img.hAlign = "LEFT"
        return img
    except Exception:
        return None


def _grid(headers, rows, col_widths, notes_col=None):
    data = [[Paragraph(esc(hd), ST["head"]) for hd in headers]]
    styles = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
              ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 4),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 4),
              ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for i, r in enumerate(rows, start=1):
        cells, note = r if isinstance(r, tuple) else (r, None)
        data.append([Paragraph(esc(c), ST["cell"]) for c in cells])
        if i % 2 == 0:
            styles.append(("BACKGROUND", (0, len(data) - 1), (-1, len(data) - 1), TINT))
        if note:
            data.append([Paragraph(f"<b>Notes:</b> {esc(note)}", ST["note"])] + [""] * (len(headers) - 1))
            styles.append(("SPAN", (0, len(data) - 1), (-1, len(data) - 1)))
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(styles))
    return t


# ───────────── per-screen builders ─────────────

def _properties(rows, secrets):
    ps = A4
    width = ps[0] - 36 * mm
    story = _heading("Properties and Portfolios", len(rows), "property")
    if not rows:
        story.append(P("No properties recorded.", "empty"))
    for p in rows:
        fields = [("Owner", p["owner"]), ("Address", p["address"]), ("Road name", p["road_name"]),
                  ("Holding no", p["holding_no"]), ("Ward no", p["ward_no"]), ("Deed no", p["deed_no"]),
                  ("Registration date", fdate(p["registration_date"])),
                  ("Mouza", p["mouza"]), ("JL no", p["jl_no"]),
                  ("Khatian", p["khatian"]), ("Dag no", p["dag_no"])]
        story.append(_kv_card(p["name"], None, fields, width, photo=_photo(p.get("photo"))))
    return story, ps


def _rentals(rows, secrets):
    ps = A4
    width = ps[0] - 36 * mm
    story = _heading("Rental and Cashflow", len(rows), "lease")
    if not rows:
        story.append(P("No leases recorded.", "empty"))
    total = 0.0
    for r in rows:
        try:
            total += float(str(r["monthly_rent"]).replace(",", ""))
        except (TypeError, ValueError):
            pass
        esc_pct = f"{r['escalation_percent']}%" if r["escalation_percent"] and not str(r["escalation_percent"]).endswith("%") else r["escalation_percent"]
        fields = [("Total monthly rent", fmoney(r["monthly_rent"])),
                  ("Lease start", fdate(r["start_date"])), ("Tenure", r["tenure"]),
                  ("Lease termination", fdate(r["tenure_end"])), ("Next increment", fdate(r["next_increment_date"])),
                  ("Escalation", esc_pct), ("Area", (str(r["area"]).strip() + " sq ft") if r["area"] and str(r["area"]).replace(",", "").replace(".", "").replace(" ", "").isdigit() else r["area"]),
                  ("Advance paid", fmoney(r["advance_paid"]))]
        deps = r.get("deposits") or []
        if deps:
            drows = []
            for d in deps:
                share = f"{d['share_percent']:g}%" if d.get("share_percent") is not None else "—"
                acct = f"{d['bank']} (…{d['account_last4']})" if d.get("bank") else "No account linked"
                amount = "—"
                try:
                    if d.get("share_percent") is not None:
                        amount = fmoney(round(float(str(r["monthly_rent"]).replace(",", "").replace("Rs", "").strip())
                                              * float(d["share_percent"]) / 100, 2))
                except (TypeError, ValueError):
                    pass
                drows.append([d.get("holder_name") or d.get("account_holder") or "—", acct, share, amount])
            extra = [P("Rent deposited to", "label"), Spacer(1, 1 * mm),
                     _grid(["Account holder", "Bank account", "Share", "Amount"], drows,
                           [width * 0.30, width * 0.34, width * 0.12, width * 0.24])]
        else:
            extra = [P("Rent deposited to: not recorded", "note")]
        story.append(_kv_card(r["property_name"], None, fields, width, extra=extra))
    if rows:
        story.append(Paragraph(f"<b>Total monthly rent across all leases: {esc(fmoney(total))}</b>", ST["value"]))
    return story, ps


def _vault_rows(store):
    """Entries with their member's name attached, ordered member by member."""
    names = {m["id"]: m["name"] for m in store.list_vault_members()}
    order = ["pan", "aadhaar", "voter", "ration", "passport", "other"]
    rows = []
    for e in store.list_vault_entries():
        e = dict(e)
        e["_member"] = names.get(e.get("member_id")) or "Unassigned"
        rows.append(e)
    rows.sort(key=lambda e: (e["_member"] == "Unassigned", e["_member"].lower(),
                             order.index(e.get("category")) if e.get("category") in order else 99))
    return rows


def _vault(rows, secrets):
    ps = A4
    width = ps[0] - 36 * mm
    labels = {"pan": "PAN Card", "aadhaar": "Aadhaar Card", "voter": "Voter ID", "ration": "Ration Card",
              "passport": "Passport"}
    story = _heading("Personal Vault", len(rows), "document")
    if not rows:
        story.append(P("Nothing stored.", "empty"))
    current = None
    for v in rows:
        if v["_member"] != current:
            current = v["_member"]
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(f"<b>{esc(current)}</b>", ST["value"]))
            story.append(Spacer(1, 1 * mm))
        cat = v.get("category") or "other"
        title = (v.get("other_category_label") or "Other") if cat == "other" else labels.get(cat, cat)
        if cat == "other":
            fields = [("Document ID number", secret(v["id_number"], secrets)), ("Username / ID", secret(v["username"], secrets)), ("Password", secret(v["password"], secrets)),
                      ("PIN", secret(v["pin"], secrets))]
        else:
            fields = [("ID number", secret(v["id_number"], secrets)),
                      ("Head of family" if cat == "ration" else "Name on document", v["holder_name"])]
            if v.get("date_of_birth"):
                fields.append(("Date of birth", fdate(v["date_of_birth"])))
            if v.get("issue_date"):
                fields.append(("Issue date", fdate(v["issue_date"])))
            if v.get("expiry_date"):
                fields.append(("Expiry date", fdate(v["expiry_date"])))
        story.append(_kv_card(title, None, fields, width, notes=v["notes"]))
    return story, ps


def _accounts(rows, secrets):
    ps = landscape(A4)
    width = ps[0] - 36 * mm
    story = _heading("Depository Accounts", len(rows), "account")
    if not rows:
        story.append(P("No accounts recorded.", "empty"))
        return story, ps
    headers = ["Bank / Post Office", "Branch", "IFSC", "Account holder", "Account no", "Customer ID",
               "Login ID", "Login password", "Transaction password", "M-PIN", "T-PIN", "ATM PIN", "Nominee"]
    table_rows = []
    for a in rows:
        cells = [a["institution"], a["branch"], a["ifsc_code"], a["account_holder"],
                 secret(a["account_number"], secrets), secret(a["customer_id"], secrets),
                 secret(a["login_id"], secrets),
                 secret(a["login_password"], secrets), secret(a["transaction_password"], secrets),
                 secret(a["m_pin"], secrets), secret(a["t_pin"], secrets),
                 secret(a["atm_pin"], secrets), a["nominee"]]
        table_rows.append(cells)
    fr = [0.085, 0.06, 0.075, 0.09, 0.085, 0.075, 0.07, 0.075, 0.085, 0.055, 0.055, 0.055, 0.09]
    total_fr = sum(fr)
    fr = [f / total_fr for f in fr]
    story.append(_grid(headers, table_rows, [width * f for f in fr]))
    return story, ps


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("Rs", "").strip()) if v not in (None, "") else 0.0
    except ValueError:
        return 0.0


def _investments(rows, secrets):
    """One block per type (LIC, NSC, FD first, as on the paper chart) with a
    sub-total row, then a grand total."""
    ps = landscape(A4)
    width = ps[0] - 36 * mm
    story = _heading("Investments", len(rows), "investment")
    if not rows:
        story.append(P("No investments recorded.", "empty"))
        return story, ps
    groups = {}
    for r in rows:
        groups.setdefault((r["investment_type"] or "Other").strip(), []).append(r)
    order = ["LIC", "NSC", "FD"]
    types = sorted(groups, key=lambda t: (order.index(t) if t in order else 99, t.lower()))
    headers = ["No.", "Principal amount", "In whose name", "Branch", "Registered / account no",
               "Date of issue", "Date of maturity", "Maturity amount"]
    fr = [0.05, 0.13, 0.17, 0.12, 0.17, 0.11, 0.11, 0.14]
    cw = [width * f for f in fr]
    gp = gm = 0.0
    for t in types:
        items = groups[t]
        tp = sum(_num(i["principal_amount"]) for i in items)
        tm = sum(_num(i["maturity_amount"]) for i in items)
        gp += tp
        gm += tm
        data = [[Paragraph(esc(h_), ST["head"]) for h_ in headers]]
        styles = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                  ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 4),
                  ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        for n, i in enumerate(items, start=1):
            cells = [str(n), fmoney(i["principal_amount"]), i["in_name"], i["branch"],
                     secret(i["reg_account_no"], secrets), fdate(i["issue_date"]),
                     fdate(i["maturity_date"]), fmoney(i["maturity_amount"])]
            data.append([Paragraph(esc(c), ST["cell"]) for c in cells])
        bold = ParagraphStyle("b", parent=ST["cell"], fontName="Body-Bold", textColor=NAVY)
        data.append([Paragraph("", bold), Paragraph(esc(fmoney(tp)), bold),
                     Paragraph(f"Total — {esc(t)}", bold), "", "", "", "", Paragraph(esc(fmoney(tm)), bold)])
        last = len(data) - 1
        styles += [("BACKGROUND", (0, last), (-1, last), TINT), ("SPAN", (2, last), (6, last)),
                   ("LINEABOVE", (0, last), (-1, last), 1.2, GOLD)]
        tbl = Table(data, colWidths=cw, repeatRows=1)
        tbl.setStyle(TableStyle(styles))
        # keep a whole group (heading, rows, total) on one page when it fits
        story.append(KeepTogether([
            Paragraph(f"{esc(t)}  <font size='8' color='#5b6b82'>· {len(items)} investment{'' if len(items) == 1 else 's'}</font>", ST["title"]),
            Spacer(1, 1.5 * mm), tbl, Spacer(1, 6 * mm)]))
    story.append(KeepTogether([HRFlowable(width="100%", thickness=1.2, color=GOLD),
                               Spacer(1, 2 * mm),
                               Paragraph(f"<b>Grand total — principal: {esc(fmoney(gp))}</b>", ST["h1"]),
                               Paragraph(f"<b>Grand total — maturity amount: {esc(fmoney(gm))}</b>", ST["h1"])]))
    return story, ps


def _meters(rows, secrets):
    ps = landscape(A4)
    width = ps[0] - 36 * mm
    story = _heading("Electricity Meters", len(rows), "meter")
    if not rows:
        story.append(P("No meters recorded.", "empty"))
        return story, ps
    headers = ["Name of meter holder", "Installation no", "Meter no", "Meter provided to", "Consumer ID", "Discom / office", "Security deposit"]
    table_rows = []
    for m in rows:
        cells = [m["property_name"], m["installation_no"], m["meter_no"], m["meter_provided_to"], m["consumer_id"],
                 m["discom_office"], fmoney(m["deposit_amount"])]
        table_rows.append(cells)
    fr = [0.20, 0.12, 0.12, 0.16, 0.12, 0.17, 0.11]
    story.append(_grid(headers, table_rows, [width * f for f in fr]))
    total = 0.0
    for m in rows:  # meters whose deposit was adjusted are blank and simply skipped
        try:
            total += float(str(m["deposit_amount"]).replace(",", "").replace("Rs", "").strip())
        except (TypeError, ValueError):
            pass
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(f"<b>Total security deposit: {esc(fmoney(total))}</b>", ST["value"]))
    return story, ps


def unsupported_text(rows) -> bool:
    """True if any stored text has characters the PDF font can't draw
    (e.g. Bengali or Devanagari script) — those would print as empty boxes."""
    cmap = pdfmetrics.getFont("Body").face.charToGlyph
    def walk(v):
        if isinstance(v, str):
            return (not v.startswith("data:image")) and any(ord(c) > 127 and ord(c) not in cmap for c in v)
        if isinstance(v, dict):
            return any(walk(x) for x in v.values())
        if isinstance(v, list):
            return any(walk(x) for x in v)
        return False
    return walk(rows)


def build_pdf(screen: str, store, include_secrets: bool):
    """Returns (pdf_bytes, has_unsupported_characters)."""
    sources = {
        "properties": (store.list_properties, _properties),
        "rental": (store.list_rentals, _rentals),
        "vault": (lambda: _vault_rows(store), _vault),
        "accounts": (store.list_accounts, _accounts),
        "investments": (store.list_investments, _investments),
        "meters": (store.list_meters, _meters),
    }
    if screen not in sources:
        raise KeyError(screen)
    fetch, builder = sources[screen]
    rows = fetch()
    story, pagesize = builder(rows, include_secrets)
    return _build(story, SCREEN_TITLES[screen], include_secrets, pagesize), unsupported_text(rows)
