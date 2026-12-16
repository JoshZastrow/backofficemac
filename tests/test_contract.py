"""Instance folders (C1) and task modules (C2) keep their contract."""

import csv
import json
from pathlib import Path

import pytest

from backofficemac import tasks

FLAGS = {"invoice": ["NO INVOICE"], "invoice_hard": ["NO INVOICE", "Net 30", "exchange rate"], "fund_update": ["REVIEW", "10%"]}


@pytest.fixture(params=list(tasks.TASKS))
def name(request):
    return request.param


def test_instruction_states_what_is_graded(name, tmp_path):
    inst = tasks.make(name, 0, tmp_path)
    text = (inst / "instruction.md").read_text()
    columns = json.loads((inst / "answer.json").read_text())["expected"][0]
    for word in [f"`{c}`" for c in columns] + FLAGS[name]:
        assert word in text
    assert "save the file in place" in text.casefold()


def test_digest_depends_only_on_seed(name, tmp_path):
    def meta(seed, sub):
        return json.loads(
            (tasks.make(name, seed, tmp_path / sub) / "meta.json").read_text()
        )

    a, b, c = meta(0, "a"), meta(0, "b"), meta(1, "c")
    assert a == b == {"task": name, "seed": 0, "digest": a["digest"]}
    assert c["digest"] != a["digest"]


def test_answer_stays_on_the_host(name, tmp_path):
    inst = tasks.make(name, 0, tmp_path)
    assert (inst / "answer.json").is_file()
    assert not [p for p in (inst / "guest").rglob("*") if p.name.endswith(".json")]


def test_module_contract(name, tmp_path):
    task = tasks.TASKS[name]
    inst = tasks.make(name, 0, tmp_path)
    guest = inst / "guest"
    assert task.NAME == name and callable(task.make) and callable(task.grade)
    for pattern in task.PROTECTED:
        assert list(guest.glob(pattern)), pattern
    seeded = guest / Path(task.OUTPUT).with_suffix(".csv")  # setup turns it into OUTPUT
    with open(seeded, newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows == json.loads((inst / "answer.json").read_text())["initial"]
