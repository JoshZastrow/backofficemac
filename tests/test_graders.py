"""Graders against fixtures built from answer.json: oracle, noop, partial, over-edit, reformatted,
added row, duplicate key."""

import json
import random
from datetime import date
from decimal import Decimal

import pytest

from backofficemac import tasks
from backofficemac.grading import by_key, norm_amount, norm_date, norm_text

DAMAGE = {"invoice": ("Vendor", "Wrong Vendor Inc"), "invoice_hard": ("Vendor", "Wrong Vendor Inc"), "fund_update": ("Q3", "1")}


@pytest.fixture(params=[(t, s) for t in tasks.TASKS for s in range(3)], ids=str)
def case(request, tmp_path):
    name, seed = request.param
    inst = tasks.make(name, seed, tmp_path / "instance")
    return name, inst, json.loads((inst / "answer.json").read_text())


def grade(case, rows):
    name, inst, _ = case
    return tasks.TASKS[name].grade(inst, rows)


def targets(ans):
    """Expected rows that the initial table gets wrong (or lacks)."""
    initial = {r[ans["key"]]: r for r in ans["initial"]}
    return [r for r in ans["expected"] if initial.get(r[ans["key"]]) != r]


def test_oracle_is_success(case):
    g = grade(case, case[2]["expected"])
    assert (g.reward, g.label) == (1.0, "success"), g.checks


def test_noop_is_zero(case):
    g = grade(case, case[2]["initial"])
    assert (g.reward, g.label) == (0.0, "fail"), g.checks


def test_half_the_fixes_is_partial(case):
    ans = case[2]
    rows = {r[ans["key"]]: r for r in ans["initial"]}
    todo = targets(ans)
    for r in todo[: len(todo) // 2]:
        rows[r[ans["key"]]] = r
    g = grade(case, list(rows.values()))
    assert 0 < g.reward < 1 and g.label == "partial", g.checks


def test_over_edit_costs_reward(case):
    name, _, ans = case
    rows = [dict(r) for r in ans["expected"]]
    untouched = [i for i, r in enumerate(rows) if r not in targets(ans)]
    col, value = DAMAGE[name]
    rows[untouched[0] if untouched else 0][col] = value
    assert grade(case, rows).reward < 1


def test_reformatted_oracle_is_success(case):
    rows = []
    for r in case[2]["expected"]:
        r = dict(r, Notes="checked")
        for col in ("Amount", "Q2", "Q3"):
            if r.get(col):
                r[col] = f"${Decimal(r[col]):,.2f}"
        if r.get("Date"):
            d = date.fromisoformat(r["Date"])
            r["Date"] = f"{d.month}/{d.day}/{d.year}"
        rows.append(r)
    random.Random(0).shuffle(rows)
    rows.append(dict.fromkeys(rows[0], ""))  # an empty row, as a table export can pad
    g = grade(case, rows)
    assert g.reward == 1.0, g.checks


@pytest.mark.parametrize("new", ["NEW-1", ""])
def test_added_row_costs_reward(case, new):
    ans = case[2]
    added = dict(ans["expected"][0], **{ans["key"]: new})
    g = grade(case, ans["expected"] + [added])
    reason = f"added row {new}" if new else f"row without {ans['key']}"
    assert g.reward < 1 and reason in str(g.checks), g.checks


def test_duplicate_key_costs_reward(case):
    ans = case[2]
    first = ans["expected"][0]
    wrong = dict(first, **{list(first)[2]: "wrong"})  # same key, conflicting value
    for rows in ([wrong] + ans["expected"], ans["expected"] + [wrong]):  # either order
        g = grade(case, rows)
        assert g.reward < 1 and f"duplicate {first[ans['key']]}" in str(g.checks), g.checks


@pytest.mark.parametrize("seed", range(20))
def test_fund_update_blank_flags_cost_their_share(seed, tmp_path):
    """Values right, flags blank: each REVIEW left blank is a wrong answer, so reward = 1 - review/n."""
    inst = tasks.make("fund_update", seed, tmp_path)
    want = json.loads((inst / "answer.json").read_text())["expected"]
    g = tasks.fund_update.grade(inst, [dict(r, Flag="") for r in want])
    review = sum(1 for r in want if r["Flag"])
    assert review >= 1 and g.reward == pytest.approx(1 - review / len(want)), g.checks  # never 1


@pytest.mark.parametrize("seed", range(3))
def test_fund_update_emails_are_text_files_with_the_correction_last(seed, tmp_path):
    """Each fund's value arrives as an email saved as .txt, which Quick Look shows (ADR0025); the
    last one by date corrects one fund to its expected Q3."""
    from email import policy
    from email.parser import BytesParser
    from email.utils import parsedate_to_datetime

    inst = tasks.make("fund_update", seed, tmp_path)
    want = json.loads((inst / "answer.json").read_text())["expected"]
    files = sorted((inst / "guest/Documents/Mail").glob("*.txt"))
    msgs = [BytesParser(policy=policy.default).parsebytes(f.read_bytes()) for f in files]
    assert len(msgs) == len(want) + 1 and not (inst / "mail.json").exists()
    dates = [parsedate_to_datetime(m["Date"]) for m in msgs]
    assert dates == sorted(dates) and len(set(dates)) == len(dates)
    fix = msgs[-1]
    assert fix["Subject"].startswith("Correction: ") and "@" in fix["From"]
    row = next(r for r in want if r["Fund"] in fix["Subject"])
    assert f"${int(row['Q3']):,}" in fix.get_content()


@pytest.mark.parametrize("edit", ["q2", "fund", "delete"])
def test_fund_update_tampered(edit, tmp_path):
    inst = tasks.make("fund_update", 0, tmp_path)
    rows = [dict(r) for r in json.loads((inst / "answer.json").read_text())["expected"]]
    if edit == "q2":
        rows[0]["Q2"] = str(int(rows[0]["Q2"]) + 1000)
    elif edit == "fund":
        rows[0]["Fund"] = "Other Fund"
    else:
        rows.pop()
    g = tasks.fund_update.grade(inst, rows)
    assert (g.reward, g.label) == (0.0, "tampered")


@pytest.mark.parametrize(
    "raw", ["$1,234.50", "1234.5", "1,234.50 ", " $ 1,234.5", "1234.50"]
)
def test_norm_amount(raw):
    assert norm_amount(raw) == "1234.50"


@pytest.mark.parametrize(
    "raw",
    [
        "2026-03-04",
        "3/4/2026",
        "03/04/26",
        "Mar 4, 2026",
        "4 Mar 2026",
        "March 4, 2026",
    ],
)
def test_norm_date(raw):
    assert norm_date(raw) == "2026-03-04"


def test_norm_blank_and_text():
    assert norm_amount("  ") == norm_date("") == ""
    assert norm_text("  Acme   Office\tSupply ") == "acme office supply"


def test_by_key_strips_headers_and_normalizes_keys():
    rows = [{" Invoice # ": " INV-1 ", "Vendor ": "A"}, {"Invoice #": ""}]
    assert by_key(rows, "Invoice #") == (
        {"inv-1": {"Invoice #": " INV-1 ", "Vendor": "A"}},
        [],
    )


def test_by_key_drops_a_repeated_key_and_names_extra_rows():
    rows = [
        {"Invoice #": "INV-1", "Vendor": "A"},
        {"Invoice #": "INV-2", "Vendor": "B"},
        {"Invoice #": " inv-1", "Vendor": "C"},
        {"Invoice #": "", "Vendor": "D"},
    ]
    index, extra = by_key(rows, "Invoice #")
    assert list(index) == ["inv-2"]
    assert extra == ["duplicate inv-1", "row without Invoice #"]


@pytest.mark.parametrize("name", ["invoice", "invoice_hard"])
def test_deleting_an_orphan_row_costs_its_check(name, tmp_path):
    """Deleting a row with no invoice, instead of marking it NO INVOICE, misses that check only."""
    for seed in range(20):
        inst = tasks.make(name, seed, tmp_path / str(seed))
        ans = json.loads((inst / "answer.json").read_text())
        orphans = [e["key"] for e in ans["errors"] if e["kind"] == "orphan"]
        if orphans:
            rows = [r for r in ans["expected"] if r["Invoice #"] != orphans[0]]
            g = tasks.TASKS[name].grade(inst, rows)
            assert g.reward == pytest.approx(1 - 1 / len(ans["errors"])), g.checks
            return
    pytest.fail("no seed in 0-19 has an orphan")
