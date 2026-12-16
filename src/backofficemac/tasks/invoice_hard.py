"""invoice_hard: invoice's harder variant. The same ledger and about the same number of documents, but
the documents no longer state the ledger's values in the ledger's terms (the semantic gap of FinQA and
TAT-QA: each ledger cell is a small program over the document's facts).

Initial state:  ~/Documents/Invoices/: 6-9 invoices and 1-3 credit notes (CN-*.pdf), some of them
                scans (a rotated, noisy image with no text layer), some two pages long. An invoice may:
                print its lines and tax rate but no total; bill in EUR, GBP or CAD with the exchange rate
                printed; print only its due date and terms ("Net 30"). ~/Documents/Ledger.numbers has
                3-5 injected errors, each a plausible misreading: pretax (the subtotal), fx (the
                foreign-currency total), credit (a credit note not applied), due_date, missing, orphan.
                Correct rows include traps: converted amounts and credits already applied.
Verifier reads: the exported Ledger table, matched on Invoice #. One check per injected error; Amount
                matches within $0.01. A failed check names the misreading it matches (pretax, not converted,
                credit not applied, credit applied twice, due date, unchanged), so a run's failures say what
                the agent misread. Wrong changes subtract, as in invoice. answer.json keeps how each
                document shows its facts ("shown"), so failures can be split by presentation.
Boundary:       every PDF is PROTECTED. answer.json stays on the host.
"""

from __future__ import annotations

import csv
import io
import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..grading import Check, Grade, by_key, label, norm_date, norm_text, score
from .invoice import COLUMNS, EPOCH, KEY, OUTPUT, VENDORS

NAME = "invoice_hard"
PROTECTED = ["Documents/Invoices/*.pdf"]
KINDS = ["pretax", "fx", "credit", "due_date", "missing", "orphan"]
RATES = {"EUR": 1.08, "GBP": 1.27, "CAD": 0.73}  # the rate printed varies around these
TAXES = ["0", "5", "8.25", "20"]
ITEMS = "Consulting hours, Printer toner, Courier runs, Cleaning visits, Catering trays, Licence seats".split(
    ", "
)
CENT = Decimal("0.01")

INSTRUCTION = """\
Reconcile the ledger against the invoices and credit notes.

Open `~/Documents/Ledger.numbers` in Numbers. It has the columns `Invoice #`, `Vendor`, `Date`, `Amount`
and `Status`, with one row per invoice. The documents are in `~/Documents/Invoices/`: invoices
(`INV-...`) and credit notes (`CN-...`). Some are scans, and some have two pages. The ledger records:

- `Date`: the invoice date. Some invoices print only the due date and the terms: "Net 30" means due 30
  days after the invoice date.
- `Amount`: what we owe in US dollars, rounded to cents. That is the invoice total including tax, minus
  every credit note against that invoice, converted at the exchange rate printed on the invoice. If an
  invoice prints no total, add up its lines and the tax (tax rounded to cents).
- `Vendor` as printed, and `Status` (`Paid` or `Open`) as printed on the invoice.

- If a row disagrees with its documents, correct its `Vendor`, `Date` or `Amount`.
- If an invoice has no row, add one. Credit notes get no row of their own.
- If a row has no matching invoice, set its `Status` to `NO INVOICE`. Do not delete the row.
- Leave correct rows alone, and add no other rows. Do not edit, move or rename the documents.

Save the file in place (File > Save, same name and location), then call `submit`.
"""


def cents(x: Decimal) -> Decimal:
    return x.quantize(CENT, ROUND_HALF_UP)


def _invoice(rng: random.Random, num: int) -> dict:
    lines = [
        (
            rng.choice(ITEMS),
            rng.randint(1, 12),
            cents(Decimal(rng.randint(1500, 90000)) / 100),
        )
        for _ in range(rng.randint(2, 4))
    ]
    cur = rng.choice(["USD", "USD", *RATES])
    return {
        KEY: f"INV-{num}",
        "Vendor": rng.choice(VENDORS),
        "day": date(2026, 1, 5) + timedelta(days=rng.randint(0, 270)),
        "terms": rng.choice([15, 30, 45, 60]),
        "lines": lines,
        "tax": Decimal(rng.choice(TAXES)),
        "cur": cur,
        "fx": Decimal("1")
        if cur == "USD"
        else Decimal(f"{RATES[cur] + rng.uniform(-0.04, 0.04):.4f}"),
        "Status": rng.choice(["Paid", "Open"]),
        "credit": Decimal("0"),
        "shown": {
            "total": rng.random() < 0.5,
            "date": rng.choice(["issued", "due"]),
            "scan": rng.random() < 0.5,
            "pages": rng.choice([1, 2]),
        },
    }


def money(inv: dict) -> dict[str, Decimal]:
    """The document's facts and the ledger's derived values, in the order the instruction gives them."""
    sub = sum((q * p for _, q, p in inv["lines"]), Decimal("0"))
    tax = cents(sub * inv["tax"] / 100)
    total = sub + tax
    return {
        "sub": sub,
        "tax": tax,
        "total": total,
        "usd": cents((total - inv["credit"]) * inv["fx"]),
        "usd_full": cents(total * inv["fx"]),
        "usd_pretax": cents((sub - inv["credit"]) * inv["fx"]),
        "local": total - inv["credit"],
        "usd_twice": cents((total - 2 * inv["credit"]) * inv["fx"]),
    }


def row(inv: dict) -> dict[str, str]:
    return {
        KEY: inv[KEY],
        "Vendor": inv["Vendor"],
        "Date": inv["day"].isoformat(),
        "Amount": str(money(inv)["usd"]),
        "Status": inv["Status"],
    }


def _lines(inv: dict, credit_of: str | None = None) -> list[list[str]]:
    """The document as pages of text lines. A credit note is short and states its invoice."""
    c, m = inv["cur"], money(inv)
    fx = [f"For USD reporting: 1 {c} = {inv['fx']} USD"] if c != "USD" else []
    if credit_of:
        return [
            [
                inv["Vendor"],
                "CREDIT NOTE",
                f"Credit note #: {credit_of}",
                f"Against invoice: {inv[KEY]}",
                f"Issued: {inv['day'] + timedelta(days=9):%d %B %Y}",
                "",
                f"Credit: {c} {inv['credit']:,.2f}",
                *fx,
            ]
        ]
    d = inv["day"]
    when = (
        f"Invoice date: {d:%d %B %Y}"
        if inv["shown"]["date"] == "issued"
        else f"Payment due: {d + timedelta(days=inv['terms']):%d %B %Y} (terms Net {inv['terms']})"
    )
    head = [
        inv["Vendor"],
        "INVOICE",
        f"Invoice #: {inv[KEY]}",
        when,
        f"Status: {inv['Status']}",
        "",
    ]
    body = [
        f"{n} x {item} @ {c} {p:,.2f} = {c} {n * p:,.2f}" for item, n, p in inv["lines"]
    ]
    tax = (
        f"Sales tax {inv['tax']}% on the subtotal"
        if inv["tax"]
        else "No sales tax applies"
    )
    tail = (
        [
            f"Subtotal: {c} {m['sub']:,.2f}",
            f"Tax: {c} {m['tax']:,.2f}",
            f"TOTAL: {c} {m['total']:,.2f}",
        ]
        if inv["shown"]["total"]
        else [tax, "Total: see lines above"]
    ) + fx
    pages = (
        [head + body + [""] + tail]
        if inv["shown"]["pages"] == 1
        else [head + body + ["(continued)"], ["Totals and payment", ""] + tail]
    )
    return pages


def _pdf(pages: list[list[str]], scan: bool, rng: random.Random, path: Path) -> None:
    pdf = FPDF()
    pdf.set_creation_date(EPOCH)  # a fixed date keeps the digest stable
    for lines in pages:
        pdf.add_page()
        if not scan:
            pdf.set_font("Helvetica", size=12)
            for t in lines:
                pdf.cell(0, 8, t, new_x="LMARGIN", new_y="NEXT")
            continue
        page = Image.new("L", (850, 1100), 245)
        draw, font = ImageDraw.Draw(page), ImageFont.load_default(size=21)
        for i, t in enumerate(lines):
            draw.text((70, 80 + 34 * i), t, fill=rng.randint(30, 80), font=font)
        page = page.rotate(rng.uniform(-2.5, 2.5), fillcolor=235).filter(
            ImageFilter.GaussianBlur(0.7)
        )
        grain = Image.frombytes("L", (425, 550), rng.randbytes(425 * 550)).resize(
            page.size
        )
        page = Image.blend(page, grain, 0.12)
        buf = io.BytesIO()
        page.save(buf, "JPEG", quality=55)
        pdf.image(buf, x=0, y=0, w=210)
    pdf.output(str(path))


def make(seed: int, out: Path) -> None:
    rng = random.Random(seed)
    docs = out / "guest" / "Documents"
    (docs / "Invoices").mkdir(parents=True, exist_ok=True)
    n = rng.randint(6, 9)
    nums = rng.sample(range(1000, 10000), n + 5)
    invs = [_invoice(rng, nums[i]) for i in range(n)]
    kinds = [rng.choice(KINDS) for _ in range(rng.randint(3, 5))]
    targets = iter(rng.sample(range(n), n))
    errors, wrong, orphans, missing = [], {}, [], set()
    for j, kind in enumerate(kinds):
        if kind == "orphan":
            o = _invoice(rng, nums[n + j])
            orphans.append(o)
            errors.append({"key": o[KEY], "kind": kind})
            continue
        i = next(targets)
        inv = invs[i]
        if kind == "pretax" and not inv["tax"]:
            inv["tax"] = Decimal("8.25")
        if kind == "fx" and inv["cur"] == "USD":
            inv["cur"], inv["fx"] = (
                "EUR",
                Decimal(f"{RATES['EUR'] + rng.uniform(-0.04, 0.04):.4f}"),
            )
        if kind == "due_date":
            inv["shown"]["date"] = "due"  # the invoice date must be worked out from the terms
        if kind == "credit":
            inv["credit"] = cents(
                money(inv)["total"] * Decimal(rng.choice([10, 15, 25])) / 100
            )
        m, good = money(inv), row(inv)
        bad = {
            "pretax": {"Amount": str(m["usd_pretax"])},
            "fx": {"Amount": str(cents(m["local"]))},
            "credit": {"Amount": str(m["usd_full"])},
            "due_date": {
                "Date": (inv["day"] + timedelta(days=inv["terms"])).isoformat()
            },
        }.get(kind)
        if kind == "missing":
            missing.add(inv[KEY])
        else:
            wrong[inv[KEY]] = good | bad
        errors.append({"key": inv[KEY], "kind": kind})
    for i in list(targets)[:1]:  # a trap among the rows left correct: a credit note already applied
        invs[i]["credit"] = cents(money(invs[i])["total"] * Decimal("0.10"))
    credits = [inv for inv in invs if inv["credit"]]
    for inv in invs:
        _pdf(
            _lines(inv),
            inv["shown"]["scan"],
            rng,
            docs / "Invoices" / f"{inv[KEY]}.pdf",
        )
    for inv, c in zip(credits, rng.sample(range(100, 1000), len(credits))):
        cn = f"CN-{c:04d}"
        _pdf(_lines(inv, cn), rng.random() < 0.5, rng, docs / "Invoices" / f"{cn}.pdf")
    expected = [row(inv) for inv in invs] + [
        {**row(o), "Status": "NO INVOICE"} for o in orphans
    ]
    initial = [
        wrong.get(r[KEY], r) for r in map(row, invs) if r[KEY] not in missing
    ] + [row(o) for o in orphans]
    with open(docs / "Ledger.csv", "w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(initial, key=lambda r: r[KEY]))
    (out / "instruction.md").write_text(INSTRUCTION)
    answer = {
        "key": KEY,
        "initial": sorted(initial, key=lambda r: r[KEY]),
        "expected": sorted(expected, key=lambda r: r[KEY]),
        "errors": errors,
        "shown": {
            inv[KEY]: {
                **inv["shown"],
                "currency": inv["cur"],
                "credit": bool(inv["credit"]),
                "misreadings": {
                    k: str(v) for k, v in money(inv).items() if k.startswith("usd_")
                }
                | {
                    "local": str(cents(money(inv)["local"])),
                    "due_date": (inv["day"] + timedelta(days=inv["terms"])).isoformat(),
                },
            }
            for inv in invs
        },
    }
    (out / "answer.json").write_text(json.dumps(answer, indent=1) + "\n")


def amount(s: str) -> Decimal | None:
    try:
        return Decimal(
            (s or "").replace("$", "").replace(",", "").replace("USD", "").strip()
        )
    except ArithmeticError:
        return None


def same(got: dict[str, str], want: dict[str, str]) -> bool:
    a, b = amount(got.get("Amount", "")), Decimal(want["Amount"])
    return (
        a is not None
        and abs(a - b) <= CENT
        and norm_date(got.get("Date", "")) == want["Date"]
        and all(
            norm_text(got.get(c, "")) == norm_text(want[c])
            for c in (KEY, "Vendor", "Status")
        )
    )


def misread(got: dict[str, str] | None, start: dict[str, str] | None, shown: dict, want: dict[str, str]) -> str:
    """The misreadings a wrong row matches, plus ", unchanged" if it is the row the ledger started
    with: a label for analysis, not part of the reward."""
    if got is None:
        return "row missing"
    a, m = amount(got.get("Amount", "")), shown.get("misreadings", {})
    names = {"usd_pretax": "pretax", "local": "not converted", "usd_full": "credit not applied",
             "usd_twice": "credit applied twice"}
    right = Decimal(want["Amount"])  # a misreading that gives the right value is no misreading
    found = [n for k, n in names.items() if a is not None and k in m and abs(a - right) > CENT
             and abs(a - Decimal(m[k])) <= CENT]
    found += ["due date"] * (norm_date(got.get("Date", "")) == m.get("due_date") != want["Date"])
    found += ["unchanged"] * bool(start and same(got, start))
    return ", ".join(found) or "other"


def grade(instance: Path, rows: list[dict[str, str]]) -> Grade:
    answer = json.loads((instance / "answer.json").read_text())
    (got, extra), (want, _) = by_key(rows, KEY), by_key(answer["expected"], KEY)
    start = by_key(answer["initial"], KEY)[0]
    shown = {norm_text(k): v for k, v in answer["shown"].items()}
    ok = lambda k: k in got and same(got[k], want[k])
    errors = {norm_text(e["key"]): e for e in answer["errors"]}
    checks = [
        Check(
            f"fix {e['kind']} {e['key']}",
            ok(k),
            "" if ok(k) else misread(got.get(k), start.get(k), shown.get(k, {}), want[k]),
        )
        for k, e in errors.items()
    ]
    damaged = [
        Check(
            f"keep {want[k][KEY]}", False, misread(got.get(k), None, shown.get(k, {}), want[k])
        )
        for k in want
        if k not in errors and not ok(k)
    ]
    damaged += [
        Check(e, False)
        for e in extra
        + [f"added row {got[k][KEY].strip()}" for k in got if k not in want]
    ]
    reward = score(sum(c.ok for c in checks), len(damaged), len(checks))
    return Grade(reward, label(reward), tuple(checks + damaged))
