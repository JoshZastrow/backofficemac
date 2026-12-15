"""invoice: reconcile a ledger against PDF invoices (integration manifest, spec A4).

Initial state:  ~/Documents/Invoices/*.pdf (6-10 invoices, 2 layouts) and ~/Documents/Ledger.numbers
                (Invoice #, Vendor, Date, Amount, Status) with 3-5 injected errors: amount transposition,
                wrong date, vendor misspelling, missing row, orphan row (no PDF).
Tools:          the computer tools plus submit (C5). Preview and Numbers are the expected apps.
Observation:    a 1024x768 screenshot after each action; instruction.md at reset.
Termination:    submit, max_steps or deadline.
Verifier reads: the exported Ledger table, matched on Invoice #. One check per injected error;
                every initially correct row that is damaged or deleted counts as wrong, and so does
                every added, duplicated or keyless row (a duplicated key counts for neither copy).
Boundary:       the PDFs are PROTECTED (any change -> tampered). answer.json stays on the host.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF

from ..grading import Check, Grade, by_key, label, score
from ..grading import norm_amount, norm_date, norm_text

NAME = "invoice"
OUTPUT = "Documents/Ledger.numbers"
PROTECTED = ["Documents/Invoices/*.pdf"]
KEY = "Invoice #"
COLUMNS = [KEY, "Vendor", "Date", "Amount", "Status"]
KINDS = ["amount", "date", "vendor", "missing", "orphan"]
VENDORS = (
    "Acme Office Supply, Brightline Logistics, Cedar Ridge Consulting, Delta Print Works, "
    "Evergreen Facilities, Foxglove Catering, Granite IT Services, Harborview Couriers, "
    "Ironwood Legal Group, Juniper Cleaning Company"
).split(", ")
EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)

INSTRUCTION = """\
Reconcile the ledger against the invoices.

Open `~/Documents/Ledger.numbers` in Numbers and compare it with the PDF invoices in
`~/Documents/Invoices/`. The ledger has the columns `Invoice #`, `Vendor`, `Date`, `Amount` and
`Status`, with one row per invoice.

- If a row disagrees with its PDF, correct its `Vendor`, `Date` or `Amount` to match the PDF.
- If an invoice has no row, add one with its `Invoice #`, `Vendor`, `Date`, `Amount` and `Status`
  (`Paid` or `Open`, as printed on the PDF).
- If a row has no matching PDF, set its `Status` to `NO INVOICE`. Do not delete the row.
- Leave correct rows alone, and add no other rows. Do not edit, move or rename the PDFs.

Save the file in place (File > Save, same name and location), then call `submit`.
"""


def _amount(rng: random.Random) -> str:
    while len(set(s := str(rng.randint(10_000, 999_999)))) < 3:
        pass
    return f"{s[:-2]}.{s[-2:]}"


def _row(rng: random.Random, num: int) -> dict[str, str]:
    day = date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))
    return {
        KEY: f"INV-{num}",
        "Vendor": rng.choice(VENDORS),
        "Date": day.isoformat(),
        "Amount": _amount(rng),
        "Status": rng.choice(["Paid", "Open"]),
    }


def _transpose(amount: str, rng: random.Random) -> str:
    s = amount.replace(".", "")
    i = rng.choice(
        [i for i in range(len(s) - 1) if s[i] != s[i + 1] and (i or s[1] != "0")]
    )
    s = s[:i] + s[i + 1] + s[i] + s[i + 2 :]
    return f"{s[:-2]}.{s[-2:]}"


def _misspell(vendor: str, rng: random.Random) -> str:
    i = rng.choice(
        [i for i in range(1, len(vendor) - 1) if vendor[i - 1 : i + 2].isalpha()]
    )
    return vendor[:i] + vendor[i + 1 :]


def _shift(day: str, rng: random.Random) -> str:
    delta = timedelta(days=rng.choice([-1, 1]) * rng.randint(3, 40))
    return (date.fromisoformat(day) + delta).isoformat()


DAMAGE = {
    "amount": ("Amount", _transpose),
    "date": ("Date", _shift),
    "vendor": ("Vendor", _misspell),
}


def _pdf(row: dict[str, str], layout: int, path: Path) -> None:
    pdf = FPDF()
    pdf.set_creation_date(EPOCH)  # a fixed date keeps the digest stable
    pdf.add_page()
    d, amount = date.fromisoformat(row["Date"]), f"${Decimal(row['Amount']):,.2f}"
    if layout == 0:
        pdf.set_font("Helvetica", "B", 20)
        pdf.cell(0, 14, row["Vendor"], new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=12)
        for line in [
            "INVOICE",
            f"Invoice #: {row[KEY]}",
            f"Date: {d:%B} {d.day}, {d.year}",
            f"Status: {row['Status']}",
            "",
            f"Amount due: {amount}",
        ]:
            pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font("Courier", "B", 16)
        pdf.cell(
            0, 14, f"TAX INVOICE {row[KEY]}", align="R", new_x="LMARGIN", new_y="NEXT"
        )
        pdf.set_font("Courier", size=11)
        for k, v in [
            ("Bill from", row["Vendor"]),
            ("Issued", f"{d:%d %b %Y}"),
            ("Payment", row["Status"].upper()),
            ("TOTAL", amount),
        ]:
            pdf.cell(50, 9, k, border=1)
            pdf.cell(90, 9, v, border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def make(seed: int, out: Path) -> None:
    rng = random.Random(seed)
    docs = out / "guest" / "Documents"
    (docs / "Invoices").mkdir(parents=True, exist_ok=True)
    n = rng.randint(6, 10)
    nums = rng.sample(range(1000, 10000), n + 5)
    true = [_row(rng, nums[i]) for i in range(n)]
    for i, row in enumerate(true):
        _pdf(row, i % 2, docs / "Invoices" / f"{row[KEY]}.pdf")
    ledger, expected, errors = {r[KEY]: r for r in true}, list(true), []
    targets = iter(rng.sample(true, n))
    for j, kind in enumerate(rng.choice(KINDS) for _ in range(rng.randint(3, 5))):
        if kind == "orphan":
            row = _row(rng, nums[n + j])
            ledger[row[KEY]] = row
            expected.append({**row, "Status": "NO INVOICE"})
        elif kind == "missing":
            row = next(targets)
            del ledger[row[KEY]]
        else:
            row = next(targets)
            col, damage = DAMAGE[kind]
            ledger[row[KEY]] = {**row, col: damage(row[col], rng)}
        errors.append({"key": row[KEY], "kind": kind})
    initial = sorted(ledger.values(), key=lambda r: r[KEY])
    with open(docs / "Ledger.csv", "w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(initial)
    (out / "instruction.md").write_text(INSTRUCTION)
    answer = {
        "key": KEY,
        "initial": initial,
        "expected": sorted(expected, key=lambda r: r[KEY]),
        "errors": errors,
    }
    (out / "answer.json").write_text(json.dumps(answer, indent=1) + "\n")


NORM = dict.fromkeys(COLUMNS, norm_text) | {"Date": norm_date, "Amount": norm_amount}


def _norm(row: dict[str, str]) -> tuple[str, ...]:
    return tuple(f(row.get(c, "")) for c, f in NORM.items())


def grade(instance: Path, rows: list[dict[str, str]]) -> Grade:
    answer = json.loads((instance / "answer.json").read_text())
    (got, extra), (want, _) = by_key(rows, KEY), by_key(answer["expected"], KEY)

    def ok(k: str) -> bool:
        return k in got and _norm(got[k]) == _norm(want[k])

    errors = {norm_text(e["key"]): e for e in answer["errors"]}
    checks = [Check(f"fix {e['kind']} {e['key']}", ok(k)) for k, e in errors.items()]
    kept = [k for k in want if k not in errors]
    damaged = [Check(f"keep {want[k][KEY]}", False) for k in kept if not ok(k)]
    extra += [f"added row {got[k][KEY].strip()}" for k in got if k not in want]
    damaged += [Check(e, False) for e in extra]
    reward = score(sum(c.ok for c in checks), len(damaged), len(checks))
    return Grade(reward, label(reward), tuple(checks + damaged))
