"""Gate 5: a written finding checked against the Episode it cites."""

import shutil
from pathlib import Path

from backofficemac.viewer import cite

RUN = Path(__file__).parents[1] / "results/2026-12-16-invoice-hard-agents"
REPORT = RUN / "reports/inv-8364.md"
EP = "invoice_hard-1-89452f33"


def copy(tmp_path) -> Path:
    """The report and its Episode in a scratch run folder, to change."""
    run = tmp_path / RUN.name
    shutil.copytree(RUN / EP, run / EP)
    shutil.copytree(RUN / "reports", run / "reports")
    return run / "reports/inv-8364.md"


def statuses(md):
    return {c["id"]: c["status"] for c in cite.verify(md)["citations"]}


def test_the_committed_report_verifies_all_four_citations():
    v = cite.verify(REPORT)
    assert v["errors"] == [] and v["totals"] == {"Verified": 4}
    targets = {c["id"]: c["target"] for c in v["citations"]}
    assert targets["1"]["n"] == 100 and targets["1"]["side"] == "Before"
    assert targets["2"]["n"] == 100 and targets["2"]["side"] == "After"
    assert targets["3"]["view"] == "Output" and targets["4"]["check"] == "fix missing INV-8364"
    assert cite.find([RUN]) == [REPORT]


def test_one_changed_byte_is_changed_and_a_removed_frame_is_unavailable(tmp_path):
    md = copy(tmp_path)
    ep = md.parent.parent / EP
    png = ep / "shots/0100.png"
    png.write_bytes(png.read_bytes()[:-1] + bytes([png.read_bytes()[-1] ^ 1]))
    assert statuses(md)["2"] == "Changed"
    png.unlink()
    assert statuses(md)["2"] == "Unavailable"
    csv = ep / "out.csv"
    csv.write_text(csv.read_text().replace("INV-", "INX-", 1))
    assert statuses(md)["3"] == "Changed"


def test_identity_comes_first_a_different_digest_is_changed_a_missing_one_unavailable(tmp_path):
    md = copy(tmp_path)
    idx = md.with_suffix(".citations.json")
    text = idx.read_text()
    idx.write_text(text.replace("7319c128", "0000c128"))
    assert set(statuses(md).values()) == {"Changed"}
    idx.write_text(text.replace('"digest": "7319c128b6f1e0c3d526ce43543ca92826b445db585f01a501ceb22d08d5a94a",', ""))
    assert set(statuses(md).values()) == {"Unavailable"}


def test_markers_and_citations_must_match_one_to_one(tmp_path):
    md = copy(tmp_path)
    md.write_text(md.read_text().replace("[4]", "[4] [4]") + "\nSee [5].\n")
    errors = cite.verify(md)["errors"]
    assert "marker [4] appears 2 times" in errors and "marker [5] has no citation" in errors
    md.with_suffix(".citations.json").write_text("{")
    assert cite.verify(md)["errors"] == ["the citation index is missing or unreadable"]


def test_a_path_outside_the_episode_is_not_followed(tmp_path):
    md = copy(tmp_path)
    idx = md.with_suffix(".citations.json")
    idx.write_text(idx.read_text().replace('"shots/0100.png"', '"../../etc/passwd"'))
    c = next(c for c in cite.verify(md)["citations"] if c["id"] == "2")
    assert c["status"] == "Unavailable" and "not a frame path" in c["reason"]
    idx.write_text(idx.read_text().replace(f'"episode": "{EP}"', '"episode": "../x"'))
    assert set(statuses(md).values()) == {"Unavailable"}
