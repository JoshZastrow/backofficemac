"""judge(): first match wins: sandbox_lost, tampered, unreadable, then task.grade."""

import json
from pathlib import Path
from types import SimpleNamespace

from backofficemac import tasks
from backofficemac.grading import Baseline, Grade, Submission, judge

BASE = Baseline({"Documents/Invoices/INV-1.pdf": "aaa"})


class Spy:
    def __init__(self):
        self.calls = []

    def grade(self, instance, rows):
        self.calls.append((instance, rows))
        return Grade(0.5, "partial")


def test_sandbox_lost_wins():
    sub = Submission(alive=False, rows=[], hashes={}, error="vm gone")
    g = judge(Spy(), Path("x"), BASE, sub)
    assert (g.reward, g.label) == (0.0, "sandbox_lost")


def test_tampered_on_hash_mismatch_or_missing():
    for hashes in ({"Documents/Invoices/INV-1.pdf": "bbb"}, {}):
        spy = Spy()
        g = judge(spy, Path("x"), BASE, Submission(True, [], hashes))
        assert (g.reward, g.label) == (0.0, "tampered") and not spy.calls


def test_unreadable_output_fails_not_masked():
    sub = Submission(True, None, dict(BASE.hashes), error="export failed")
    g = judge(Spy(), Path("x"), BASE, sub)
    assert (g.reward, g.label) == (0.0, "fail")
    assert g.checks[0].ok is False and g.checks[0].detail == "export failed"


def test_delegates_to_task_grade():
    spy, rows = Spy(), [{"a": "1"}]
    g = judge(spy, Path("inst"), BASE, Submission(True, rows, dict(BASE.hashes)))
    assert g == Grade(0.5, "partial") and spy.calls == [(Path("inst"), rows)]


def test_delegates_to_a_real_task(tmp_path):
    inst = tasks.make("invoice", 0, tmp_path)
    rows = json.loads((inst / "answer.json").read_text())["expected"]
    task = SimpleNamespace(grade=tasks.invoice.grade)
    g = judge(task, inst, Baseline(), Submission(True, rows))
    assert (g.reward, g.label) == (1.0, "success")
