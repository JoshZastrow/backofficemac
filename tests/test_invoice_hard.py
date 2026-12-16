"""invoice_hard: the documents rarely state the ledger's value as it is recorded, and a failed check
names the misreading it matches."""

import json
from decimal import Decimal

import pytest

from backofficemac import tasks
from backofficemac.tasks import invoice_hard as hard

SEEDS = range(20)


@pytest.fixture(scope="module")
def answers(tmp_path_factory):
    root = tmp_path_factory.mktemp("hard")
    return {s: (tasks.make("invoice_hard", s, root / str(s)),) for s in SEEDS}


def answer(inst):
    return json.loads((inst / "answer.json").read_text())


def test_few_amounts_are_printed_as_recorded(answers):
    shown = [v for (inst,) in answers.values() for v in answer(inst)["shown"].values()]
    printed = [
        v for v in shown if v["total"] and v["currency"] == "USD" and not v["credit"]
    ]
    assert (
        len(printed) / len(shown) < 0.2
    )  # the rest need a sum, a conversion or a credit note
    assert sum(v["scan"] for v in shown) / len(shown) > 0.35


def test_each_error_needs_the_derivation_it_names(answers):
    for (inst,) in answers.values():
        a = answer(inst)
        for e in a["errors"]:
            v = a["shown"].get(e["key"], {})
            assert {
                "fx": v.get("currency", "x") != "USD",
                "credit": v.get("credit"),
                "due_date": v.get("date") == "due",
            }.get(e["kind"], True), e


@pytest.mark.parametrize("seed", range(6))
def test_failed_checks_name_the_misreading(answers, seed):
    inst = answers[seed][0]
    a = answer(inst)
    labels = {
        "usd_pretax": "pretax",
        "local": "not converted",
        "usd_full": "credit not applied",
    }
    for e in a["errors"]:
        if e["kind"] in ("orphan", "missing"):
            continue
        for k, name in labels.items():
            v = a["shown"][e["key"]]["misreadings"][k]
            rows = [
                dict(r, Amount=v) if r["Invoice #"] == e["key"] else r
                for r in a["expected"]
            ]
            if Decimal(v) != Decimal(
                next(r["Amount"] for r in a["expected"] if r["Invoice #"] == e["key"])
            ):
                c = next(c for c in hard.grade(inst, rows).checks if e["key"] in c.name)
                assert not c.ok and c.detail.startswith(name), (e, k, c)
    noop = hard.grade(inst, a["initial"])
    assert all(c.detail.endswith(("unchanged", "row missing")) for c in noop.checks)


def test_amount_is_matched_to_the_cent(answers):
    inst = answers[0][0]
    a = answer(inst)
    nudge = lambda d: [
        dict(r, Amount=str(Decimal(r["Amount"]) + d)) for r in a["expected"]
    ]
    assert hard.grade(inst, nudge(Decimal("0.01"))).reward == 1.0
    assert hard.grade(inst, nudge(Decimal("0.05"))).reward == 0.0
