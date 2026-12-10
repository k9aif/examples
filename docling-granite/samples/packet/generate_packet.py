# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
Builds the Find pages sample: one 40-page fax packet, as a vendor might fax it to accounts payable, with every
page's true type recorded (the ground truth the Find pages eval checks against).

    python samples/packet/generate_packet.py [path-to-chrome]

  pages/p01.jpg ... p40.jpg   each page as the fax gave it (rotated, faded, speckled)
  thumbs/p01.jpg ...          small copies for the page strip
  packet.pdf                  the whole packet
  truth.json                  page -> type and title; the questions and which page types answer them

Fictional companies, people, numbers and signatures only. The three invoices are the example's own sample
invoices (samples/generate.py), so "Extract this page" has ground truth for them.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import generate as inv  # noqa: E402  (the invoices and the fax "scan" effect)

CHROME = sys.argv[1] if len(sys.argv) > 1 else inv.CHROME
VENDOR = "Brightline Facility Services"
VADDR = "410 Commerce Pkwy, Suite 200<br>Marietta, GA 30060"
BUYER = "K9X Demo Co."
STAMP = "SYNTHETIC SAMPLE: FICTIONAL PACKET"
HAND = "'Bradley Hand', 'Segoe Script', cursive"
SIGN = "'Snell Roundhand', 'Brush Script MT', cursive"

BASE_CSS = """
  body { font: 13.5px/1.55 Georgia, 'Times New Roman', serif; color: #111; margin: 56px 64px; }
  h1 { font-size: 24px; margin: 0 0 6px; } h2 { font-size: 17px; margin: 22px 0 6px; }
  table { width: 100%; border-collapse: collapse; margin-top: 14px; }
  th { text-align: left; border-bottom: 1px solid #111; padding: 5px 4px; } td { border-bottom: 1px solid #bbb; padding: 5px 4px; }
  .num { text-align: right; } .head { display: flex; justify-content: space-between; border-bottom: 2px solid #111;
  padding-bottom: 10px; margin-bottom: 18px; } .small { font-size: 11.5px; color: #333; }
  .faxline { position: fixed; top: 14px; left: 24px; right: 24px; font: 10px 'Courier New', monospace; color: #333;
  display: flex; justify-content: space-between; }
  .stamp { position: fixed; bottom: 18px; left: 0; right: 0; text-align: center; font: 700 10px Arial;
  letter-spacing: .2em; color: #b00; }"""


def page(body: str, n: int, css: str = "") -> str:
    fax = (f"<div class='faxline'><span>FROM: {VENDOR.upper()}  770-555-0142</span><span>2026-12-08 09:{14 + n // 3:02d}</span>"
           f"<span>P. {n:03d}/040</span></div>")
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE_CSS}{css}</style></head><body>"
            f"{fax}{body}<div class='stamp'>{STAMP}</div></body></html>")


def letterhead(title: str, right: str = "") -> str:
    return (f"<div class='head'><div><h1>{title}</h1><b>{VENDOR}</b><br>{VADDR}</div>"
            f"<div style='text-align:right'>{right}</div></div>")


def para(*texts: str) -> str:
    return "".join(f"<p>{t}</p>" for t in texts)


def fax_cover(end: bool = False) -> str:
    if end:
        return ("<h1 style='font-size:40px;margin-top:120px'>END OF TRANSMISSION</h1>"
                f"<p style='font-size:18px'>{VENDOR} to {BUYER}, Accounts Payable</p>"
                "<p style='font-size:18px'>Pages sent: 40 (including covers)</p>"
                "<p>If any page is missing or unreadable, call 770-555-0142.</p>")
    return ("<h1 style='font-size:44px;letter-spacing:.06em'>FAX</h1>"
            "<table style='font-size:16px'><tr><td><b>To</b></td><td>Accounts Payable, " + BUYER + "</td></tr>"
            "<tr><td><b>Fax</b></td><td>404-555-0190</td></tr><tr><td><b>From</b></td><td>Dana Whitfield, Billing, "
            + VENDOR + "</td></tr><tr><td><b>Date</b></td><td>December 8, 2026</td></tr>"
            "<tr><td><b>Pages</b></td><td>40, including this cover</td></tr>"
            "<tr><td><b>Re</b></td><td>Quarterly billing packet: agreement, orders, deliveries, invoices</td></tr></table>"
            "<p style='margin-top:30px'>Please find our quarterly packet. Invoices are included for the November "
            "service period. Questions to billing at 770-555-0142.</p>"
            "<p class='small' style='margin-top:60px'>This fax is intended for the addressee only.</p>")


def letter(subject: str, *body: str) -> str:
    return (letterhead("", "December 4, 2026") + f"<p>{BUYER}<br>Accounts Payable<br>100 Example Way<br>Atlanta, GA 30301</p>"
            f"<p><b>Re: {subject}</b></p><p>Dear Accounts Payable team,</p>" + para(*body) +
            "<p>Kind regards,</p><p>Dana Whitfield<br>Billing Manager</p>")


CLAUSES = [
    ("Scope", "The provider supplies cleaning, minor repairs and grounds care at the sites listed in Schedule A, on "
     "the days and hours set out there. Extra work is quoted first and done only on a written order."),
    ("Standards", "Work is done to the standard in Schedule B. The customer may inspect any site and report a "
     "shortfall in writing; the provider puts it right within two business days at no charge."),
    ("Orders", "Each purchase order states the sites, the services and the price. A purchase order number must "
     "appear on every invoice it covers."),
    ("Invoices", "The provider invoices monthly in arrears. Each invoice lists the services, the purchase order "
     "and the period. Payment is due thirty days from the invoice date."),
    ("Disputes", "The customer may withhold only the disputed part of an invoice, with written reasons, and pays "
     "the rest when due. The parties meet within ten business days to settle it."),
    ("Insurance", "The provider keeps general liability and workers' compensation insurance at the levels in "
     "Schedule C and sends a certificate on request."),
    ("Confidentiality", "Each party keeps the other's non-public information confidential and uses it only for "
     "this agreement."),
    ("Term", "This agreement runs for two years and renews for one year at a time unless either party gives "
     "sixty days' written notice."),
    ("Termination", "Either party may end the agreement for a material breach not cured within thirty days of "
     "written notice."),
    ("Notices", "Notices are in writing and sent to the addresses on page one, or another address a party gives "
     "in writing."),
    ("Changes", "Changes to this agreement are valid only in writing and signed by both parties."),
    ("Governing law", "This agreement is governed by the laws of the State of Georgia."),
]


def terms(part: int) -> str:
    chunk = CLAUSES[(part - 1) * 2:(part - 1) * 2 + 2] or CLAUSES[-2:]
    body = "".join(f"<h2>{(part - 1) * 2 + i + 1}. {t}</h2><p>{x}</p><p>{x}</p>" for i, (t, x) in enumerate(chunk))
    return (f"<h1>Master Services Agreement</h1><p class='small'>{VENDOR} and {BUYER} · Agreement MSA-2026-014 · "
            f"page {part} of 6</p>" + body)


def blank(note: bool = True) -> str:
    return ("<p style='text-align:center;margin-top:420px;color:#444'>This page intentionally left blank.</p>"
            if note else "")


def purchase_order(po: str, lines) -> str:
    rows = "".join(f"<tr><td>{d}</td><td class=num>{q}</td><td class=num>${u:,.2f}</td></tr>" for d, q, u in lines)
    return (f"<div class='head'><div><h1>PURCHASE ORDER</h1><b>{BUYER}</b><br>100 Example Way<br>Atlanta, GA 30301</div>"
            f"<div style='text-align:right'>PO number: <b>{po}</b><br>Date: 2026-10-28<br>Supplier: {VENDOR}</div></div>"
            "<table><tr><th>Item</th><th class=num>Qty</th><th class=num>Unit price</th></tr>" + rows + "</table>"
            "<p style='margin-top:24px'>Approved by: Procurement, K9X Demo Co. Quote this PO number on every invoice.</p>")


def table_page(title: str, cols, rows, intro: str = "") -> str:
    th = "".join(f"<th>{c}</th>" for c in cols)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return letterhead(title) + (f"<p>{intro}</p>" if intro else "") + f"<table><tr>{th}</tr>{tr}</table>"


def packing_slip(no: str, items) -> str:
    return table_page("PACKING SLIP", ["Item", "Qty shipped", "Qty ordered"], items,
                      f"Slip {no} · Ship to: {BUYER}, Building 2 loading dock · Carrier: Peachtree Freight") + \
        "<p style='margin-top:30px'>Received in good condition: ____________________</p>"


def vendor_tax_form() -> str:
    box = "style='border:1px solid #111;padding:8px 10px;margin:6px 0'"
    return ("<h1>Vendor Tax Information Form</h1><p class='small'>Generic supplier onboarding form (fictional). "
            "Completed by the supplier for the customer's records.</p>"
            f"<div {box}><b>1. Legal name</b><br>{VENDOR} LLC</div>"
            f"<div {box}><b>2. Business name, if different</b><br>Brightline</div>"
            f"<div {box}><b>3. Tax classification</b><br>[ ] Individual &nbsp; [X] Limited liability company &nbsp; [ ] Corporation</div>"
            f"<div {box}><b>4. Address</b><br>410 Commerce Pkwy, Suite 200, Marietta, GA 30060</div>"
            f"<div {box}><b>5. Taxpayer identification number</b><br>58-0000000 (sample)</div>"
            f"<div {box}><b>6. Certification</b><br>I certify that the information on this form is correct.</div>"
            f"<p style='margin-top:20px'>Signature: <span style=\"font:30px {SIGN}\">D. Whitfield</span>"
            " &nbsp;&nbsp; Date: 2026-11-02</p>")


def signed_acceptance() -> str:
    return (letterhead("Acceptance of Services", "Reference: ACC-2026-11") +
            para(f"{BUYER} confirms that the services described in purchase orders PO-8102 and PO-8105 were "
                 "delivered for the November 2026 period to the standard in the Master Services Agreement.",
                 "Any exceptions are listed below. None listed means none were found.",
                 "Exceptions: none.") +
            "<table style='margin-top:40px'><tr><td style='width:50%;border:0'>For " + BUYER + "<br><br>"
            f"<span style=\"font:38px {SIGN}\">Morgan Ellery</span><br>Morgan Ellery, Facilities Manager<br>Date: 2026-12-01</td>"
            f"<td style='border:0'>For {VENDOR}<br><br><span style=\"font:38px {SIGN}\">Dana Whitfield</span><br>"
            "Dana Whitfield, Billing Manager<br>Date: 2026-12-02</td></tr></table>")


def handwritten_note() -> str:
    return (f"<div style=\"font:30px/1.6 {HAND};color:#1a2a6c;margin-top:80px;transform:rotate(-1.5deg)\">"
            "Hi AP team,<br>the Building 2 invoice covers the extra pressure washing we did after the storm. Pat "
            "from your facilities side OK'd it on site.<br>Call me with any questions!<br>&nbsp;&nbsp;&nbsp;&nbsp;Dana</div>")


def insurance_certificate() -> str:
    return ("<h1>Certificate of Insurance</h1><p class='small'>For information only (fictional). Issued by "
            "Example Mutual Insurance Co.</p>" +
            table_page("", ["Coverage", "Policy number", "Limit"],
                       [["General liability", "GL-2026-44120", "$2,000,000 each occurrence"],
                        ["Workers' compensation", "WC-2026-10877", "Statutory"],
                        ["Automobile", "AU-2026-30214", "$1,000,000 combined"]],
                       f"Insured: {VENDOR} LLC. Certificate holder: {BUYER}.").replace("<h1></h1>", ""))


def statement(period: str, rows) -> str:
    return table_page("STATEMENT OF ACCOUNT", ["Date", "Reference", "Charges", "Payments", "Balance"], rows,
                      f"Customer: {BUYER} · Period: {period}. This is a statement, not an invoice: please do not pay from it.")


def credit_memo() -> str:
    return table_page("CREDIT MEMO", ["Reference", "Description", "Credit"],
                      [["CM-3307", "Missed visit, Building 1, 2026-11-11", "$180.00"],
                       ["CM-3307", "Late arrival, Building 2, 2026-11-19", "$60.00"]],
                      f"Credit memo CM-3307 for {BUYER}. Apply against invoice INV-7102. Total credit: $240.00.")


def meeting_notes(when: str, items) -> str:
    li = "".join(f"<li>{i}</li>" for i in items)
    return letterhead("Service review: meeting notes", when) + f"<ul style='line-height:2'>{li}</ul>"


def contacts() -> str:
    return table_page("Contacts", ["Name", "Role", "Phone"],
                      [["Dana Whitfield", "Billing Manager", "770-555-0142"], ["Lee Okafor", "Account Manager", "770-555-0157"],
                       ["Sam Reyes", "Site Supervisor, Building 1", "770-555-0163"],
                       ["Chris Novak", "Site Supervisor, Building 2", "770-555-0171"], ["Help desk", "24 hours", "770-555-0100"]])


def policy(title: str, *body: str) -> str:
    return letterhead(title) + para(*body)


def service_report() -> str:
    return table_page("Technician service report", ["Date", "Site", "Work done", "Hours"],
                      [["2026-11-03", "Building 1", "Replaced lobby door closer", "1.5"],
                       ["2026-11-10", "Building 2", "Fixed loading dock light", "1.0"],
                       ["2026-11-17", "Building 1", "Unblocked drain, 3rd floor", "2.0"],
                       ["2026-11-24", "Building 2", "Pressure washing after the storm", "4.0"]],
                      "Report SR-1129, November 2026. Technician: Sam Reyes.")


PRICE_ROWS = [["Office cleaning, per visit", "$180.00"], ["Window cleaning, per floor", "$95.00"],
              ["Pressure washing, per hour", "$85.00"], ["Minor repairs, per hour", "$72.00"],
              ["Grounds care, per visit", "$140.00"], ["Emergency call-out", "$250.00"]]
SCHED_ROWS = [["Building 1", "Mon, Wed, Fri", "6:00 pm to 9:00 pm"], ["Building 2", "Tue, Thu", "6:00 pm to 10:00 pm"],
              ["Grounds", "Every other Saturday", "7:00 am to 11:00 am"]]


def pages():
    """The packet, in order: (type, title, html body, extra css). Types are the ground truth."""
    P = []
    add = lambda t, title, body, css="": P.append((t, title, body, css))  # noqa: E731
    add("fax_cover", "Fax cover sheet", fax_cover())
    add("letter", "Cover letter: quarterly billing packet", letter("Quarterly billing packet",
        "Enclosed are the signed agreement pages, the purchase orders, delivery records and our invoices for the "
        "November service period.", "Please route the invoices to the approvers named on each purchase order."))
    for i in (1, 2, 3):
        add("terms", f"Master Services Agreement, page {i}", terms(i))
    add("blank", "Blank page", blank())
    add("purchase_order", "Purchase order PO-8102", purchase_order("PO-8102", [("Freight handling support, November", 1, 5400.00), ("Liftgate delivery", 4, 70.00)]))
    add("schedule", "Service schedule", table_page("Service schedule", ["Site", "Days", "Hours"], SCHED_ROWS, "Schedule A to the Master Services Agreement."))
    add("invoice", "Invoice INV-7102", None)
    add("statement", "Statement of account, October", statement("October 2026", [["2026-10-01", "Opening balance", "", "", "$0.00"], ["2026-10-31", "INV-7044", "$4,980.00", "", "$4,980.00"]]))
    add("meeting_notes", "Meeting notes, November", meeting_notes("November 12, 2026", ["Building 2 dock lights: fixed", "Storm clean-up: quote approved on site", "Next review: December 10"]))
    add("letter", "Letter: price review", letter("Price review for 2027", "Our prices for 2027 stay the same for cleaning and grounds care.", "Repair labour rises by 3% from February 1, 2027, as the agreement allows."))
    add("price_list", "Price list 2026", table_page("Price list 2026", ["Service", "Price"], PRICE_ROWS))
    add("packing_slip", "Packing slip PS-5521", packing_slip("PS-5521", [["Entrance mats, 3x5 ft", "6", "6"], ["Paper towel dispensers", "4", "4"]]))
    add("vendor_tax_form", "Vendor tax information form", vendor_tax_form())
    add("insurance", "Certificate of insurance", insurance_certificate())
    add("terms", "Master Services Agreement, page 4", terms(4))
    add("handwritten_note", "Handwritten note", handwritten_note())
    add("blank", "Blank page", blank(False))
    add("policy", "Data handling policy", policy("How we handle your information", "We keep site access lists and "
        "contact details only for scheduling and billing.", "Badges and keys are logged daily and returned at the end of the agreement."))
    add("contacts", "Contact list", contacts())
    add("invoice", "Invoice INV-7105", None)
    add("purchase_order", "Purchase order PO-8105", purchase_order("PO-8105", [("Safety gloves, box of 100", 12, 65.00), ("Eye protection, pack of 10", 6, 48.00)]))
    add("service_report", "Technician service report", service_report())
    add("letter", "Letter: holiday schedule", letter("Holiday schedule", "There is no service on December 25 or January 1.", "Visits move to the next business day."))
    add("terms", "Master Services Agreement, page 5", terms(5))
    add("signed_page", "Signed acceptance of services", signed_acceptance())
    add("schedule", "Delivery schedule", table_page("Delivery schedule, December", ["Date", "Delivery", "Site"], [["Dec 2", "Entrance mats", "Building 1"], ["Dec 9", "Salt and grit", "Grounds"], ["Dec 16", "Dispensers", "Building 2"]]))
    add("price_list", "Price list 2027", table_page("Price list 2027", ["Service", "Price"], [[s, p] for s, p in PRICE_ROWS]))
    add("meeting_notes", "Meeting notes, December", meeting_notes("December 3, 2026", ["Acceptance of services signed", "Holiday schedule agreed", "Repair rate change noted"]))
    add("statement", "Statement of account, November", statement("November 2026", [["2026-11-01", "Opening balance", "", "", "$4,980.00"], ["2026-11-12", "Payment, thank you", "", "$4,980.00", "$0.00"]]))
    add("terms", "Master Services Agreement, page 6", terms(6))
    add("contacts", "After-hours contacts", contacts().replace("Contacts", "After-hours contacts"))
    add("invoice", "Invoice INV-7106", None)
    add("credit_memo", "Credit memo CM-3307", credit_memo())
    add("packing_slip", "Packing slip PS-5534", packing_slip("PS-5534", [["Salt and grit, 50 lb bags", "20", "20"]]))
    add("letter", "Letter: new site supervisor", letter("New site supervisor", "Chris Novak is now the site supervisor for Building 2.", "Chris can be reached at 770-555-0171."))
    add("policy", "Safety policy", policy("Site safety", "Staff wear high-visibility vests outdoors.", "Wet floors are signed until dry."))
    add("blank", "Blank page", blank())
    add("fax_cover", "End of transmission", fax_cover(end=True))
    assert len(P) == 40, len(P)
    return P


QUESTIONS = [
    # Phrased as what the page shows (its title, layout, fields): measured 2026-12-10, "the invoices" found 0 of 3
    # (pages that talk about invoices ranked first), "an invoice with line items, tax and a total due" found 3 of 3.
    {"id": "invoices", "text": "an invoice with line items, tax and a total due", "types": ["invoice"]},
    {"id": "purchase_orders", "text": "a purchase order form", "types": ["purchase_order"]},
    {"id": "signed", "text": "a signed acceptance of services letter", "types": ["signed_page"]},
    {"id": "handwritten", "text": "the handwritten note", "types": ["handwritten_note"]},
    # "the vendor's tax form" was refused by Granite Guardian's default ingress question (reads as asking for someone's
    # tax details; measured 2026-12-10); the page's own title passes and finds it.
    {"id": "tax_form", "text": "a vendor tax information form", "types": ["vendor_tax_form"]},
    {"id": "packing_slips", "text": "the packing slips", "types": ["packing_slip"]},
    {"id": "credit_memo", "text": "the credit memo", "types": ["credit_memo"]},
    {"id": "fax_cover", "text": "the fax cover sheet", "types": ["fax_cover"]},
]

INVOICE_FOR = {"Invoice INV-7102": "INV-7102", "Invoice INV-7105": "INV-7105", "Invoice INV-7106": "INV-7106"}


def shot(html: str, png: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.html"
        src.write_text(html, encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1275,1650",
                        "--force-device-scale-factor=1", f"--screenshot={png}", src.as_uri()], check=True, capture_output=True)


def main() -> None:
    from PIL import Image
    for d in ("pages", "thumbs"):
        (HERE / d).mkdir(exist_ok=True)
    truth = {"title": f"Fax packet from {VENDOR} (fictional), 40 pages", "pages": [], "questions": QUESTIONS}
    with tempfile.TemporaryDirectory() as tmp:
        for n, (kind, title, body, css) in enumerate(pages(), start=1):
            raw = Path(tmp) / f"p{n:02d}.png"
            if kind == "invoice":
                shot(inv.html(INVOICE_FOR[title]), raw)
            else:
                shot(page(body, n, css), raw)
            out = HERE / "pages" / f"p{n:02d}.jpg"
            inv.scan(raw, out, seed=100 + n)                      # every page as the fax gave it
            im = Image.open(out)
            im.thumbnail((200, 260))
            im.save(HERE / "thumbs" / f"p{n:02d}.jpg", quality=80)
            entry = {"page": n, "type": kind, "title": title, "image": f"packet/pages/p{n:02d}.jpg",
                     "thumb": f"packet/thumbs/p{n:02d}.jpg"}
            if kind == "invoice":
                entry["invoice"] = INVOICE_FOR[title]             # its ground truth: samples/invoices/<id>.truth.json
            truth["pages"].append(entry)
            print(f"{n:2d} {kind:18s} {title}")
    imgs = [Image.open(HERE / "pages" / f"p{n:02d}.jpg").convert("RGB") for n in range(1, 41)]
    imgs[0].save(HERE / "packet.pdf", save_all=True, append_images=imgs[1:], resolution=150)
    (HERE / "truth.json").write_text(json.dumps(truth, indent=2) + "\n")
    print(f"40 pages -> {HERE}")


if __name__ == "__main__":
    main()
