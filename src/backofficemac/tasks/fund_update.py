"""fund_update: copy Q3 fund values from email into a portfolio table and flag big moves (manifest, A4).

Initial state:  ~/Documents/Portfolio.numbers (Fund, Q2, Q3, Flag; Q3 and Flag blank) and 4-6 fund
                fund emails as text files in ~/Documents/Mail, one per fund, plus one later correction
                of one value (ADR0025: Mail on macOS 26 won't stay open without an account).
Tools:          the computer tools plus submit (C5). Finder (Quick Look) and Numbers are the expected apps.
Observation:    a 1024x768 screenshot after each action; instruction.md at reset.
Termination:    submit, max_steps or deadline.
Verifier reads: the exported Portfolio table, matched on Fund. One check per Q3 cell and one per
                Flag cell; a Flag counts only if its Q3 is right. Flag = REVIEW when |Q3-Q2|/Q2 > 10%.
                A wrong Flag next to a right Q3 (a missed or an extra REVIEW) also counts as wrong.
Boundary:       changing any Fund or Q2 value (or adding/removing a fund, or a
                duplicated or keyless row) -> tampered.
                answer.json stays on the host.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from ..grading import Check, Grade, by_key, label, norm_amount, norm_text, score

NAME = "fund_update"
OUTPUT = "Documents/Portfolio.numbers"
PROTECTED = ["Documents/Mail/*.txt"]  # the emails are the input; changing one is tampering
KEY = "Fund"
COLUMNS = [KEY, "Q2", "Q3", "Flag"]
FUNDS = [
    ("Northwind Growth Fund", "Northwind Capital"),
    ("Bluewater Credit Fund II", "Bluewater Partners"),
    ("Summit Ridge Ventures III", "Summit Ridge"),
    ("Larkspur Real Assets Fund", "Larkspur Investments"),
    ("Copperline Buyout Fund IV", "Copperline Equity"),
    ("Meridian Infrastructure Fund", "Meridian Asset Management"),
    ("Tidewater Opportunities Fund", "Tidewater Advisors"),
    ("Aldergrove Secondaries Fund", "Aldergrove Capital"),
]
TEMPLATES = [
    (
        "Hi,\n\n{fund} closed the third quarter with a net asset value of {v}. "
        "Full statements follow next week.\n\nBest,\n{sender} Investor Relations"
    ),
    "Hello,\n\nQuick update: the Q3 NAV for {fund} came in at {v}.\n\nRegards,\n{sender}",
    (
        "Dear partner,\n\nAs of September 30, {fund} reports a Q3 value of {v}.\n\n"
        "{sender} Fund Operations"
    ),
]
CORRECTION = (
    "Hi,\n\nOur earlier note misstated the Q3 value for {fund}. The correct Q3 value is {v}. "
    "Please disregard the previous figure.\n\n{sender} Investor Relations"
)

INSTRUCTION = """\
Update the portfolio with the Q3 values from email.

Open `~/Documents/Portfolio.numbers` in Numbers. It has the columns `Fund`, `Q2`, `Q3` and `Flag`.
Each fund has emailed its Q3 value. The emails are saved in `~/Documents/Mail`: select one in
Finder and press Space to read it, or open it in TextEdit. If a later email corrects an earlier one, use the corrected value.

- Fill `Q3` for every fund with the value from its email, as a number (for example 12500000).
- Set `Flag` to `REVIEW` when Q3 differs from Q2 by more than 10% of Q2, that is
  |Q3 - Q2| / Q2 > 10%. Otherwise leave `Flag` blank.
- Do not change `Fund` or `Q2`, and do not add or remove rows.

Save the file in place (File > Save, same name and location), then call `submit`.
"""


def _q3(q2: int, big: bool, rng: random.Random) -> int:
    change = rng.uniform(0.13, 0.35) if big else rng.uniform(0.005, 0.07)
    return round(q2 * (1 + rng.choice([-1, 1]) * change) / 1000) * 1000


def _flag(q2: int, q3: int) -> str:
    return "REVIEW" if abs(q3 - q2) / q2 > 0.10 else ""


def _email(fund: str, sender: str, subject: str, text: str, q3: int) -> EmailMessage:
    m = EmailMessage()
    m["From"] = f"{sender} IR <ir@{sender.lower().replace(' ', '')}.example>"
    m["To"] = "Back Office <backoffice@firm.example>"
    m["Subject"] = subject.format(fund=fund)
    m.set_content(text.format(fund=fund, sender=sender, v=f"${q3:,}"), cte="7bit")
    return m


def make(seed: int, out: Path) -> None:
    rng = random.Random(seed)
    docs = out / "guest" / "Documents"
    docs.mkdir(parents=True, exist_ok=True)
    picks = rng.sample(FUNDS, rng.randint(4, 6))
    expected, mail = [], []
    for fund, sender in picks:
        q2 = rng.randint(5_000, 90_000) * 1000
        q3 = _q3(q2, rng.random() < 0.4, rng)
        expected.append(
            {KEY: fund, "Q2": str(q2), "Q3": str(q3), "Flag": _flag(q2, q3)}
        )
        mail.append(
            _email(fund, sender, "{fund}: Q3 update", rng.choice(TEMPLATES), q3)
        )
    if not any(r["Flag"] for r in expected):  # no blank-Flag answer may score 1 (seed 0 had none)
        r, (fund, sender) = expected[0], picks[0]
        r["Q3"] = str(round(int(r["Q2"]) * 1.2 / 1000) * 1000)
        r["Flag"] = "REVIEW"
        mail[0] = _email(fund, sender, "{fund}: Q3 update", TEMPLATES[0], int(r["Q3"]))
    fix = rng.randrange(len(picks))
    row, (fund, sender) = expected[fix], picks[fix]
    wrong = _q3(
        int(row["Q2"]), not row["Flag"], rng
    )  # the misstated value flips the flag
    mail[fix] = _email(fund, sender, "{fund}: Q3 update", rng.choice(TEMPLATES), wrong)
    rng.shuffle(mail)
    mail.append(
        _email(fund, sender, "Correction: {fund} Q3", CORRECTION, int(row["Q3"]))
    )
    initial = [{**r, "Q3": "", "Flag": ""} for r in expected]
    with open(docs / "Portfolio.csv", "w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(initial)
    (out / "instruction.md").write_text(INSTRUCTION)
    box = docs / "Mail"
    box.mkdir()
    sent = datetime(2026, 10, 12, 9, tzinfo=timezone.utc)
    for i, m in enumerate(mail):  # in arrival order: the correction comes last
        m["Date"] = format_datetime(sent + timedelta(hours=5 * i))
        name = f"{i + 1:02} {m['Subject']}".replace(":", " -")
        (box / f"{name}.txt").write_bytes(bytes(m))  # .txt: Quick Look and TextEdit show it
    answer = {"key": KEY, "initial": initial, "expected": expected}
    (out / "answer.json").write_text(json.dumps(answer, indent=1) + "\n")


def grade(instance: Path, rows: list[dict[str, str]]) -> Grade:
    answer = json.loads((instance / "answer.json").read_text())
    (got, extra), (want, _) = by_key(rows, KEY), by_key(answer["expected"], KEY)
    extra += [f"added row {got[k][KEY].strip()}" for k in got if k not in want]
    if (
        extra
        or got.keys() != want.keys()
        or any(
            norm_amount(got[k].get("Q2", "")) != norm_amount(w["Q2"])
            for k, w in want.items()
        )
    ):
        detail = "; ".join(extra)
        return Grade(0.0, "tampered", (Check("Fund and Q2 unchanged", False, detail),))
    checks, wrong = [], 0
    for k, w in want.items():
        q3 = got[k].get("Q3", "")
        q3_ok = norm_amount(q3) == norm_amount(w["Q3"])
        flag = got[k].get("Flag", "")
        flag_ok = q3_ok and norm_text(flag) == norm_text(w["Flag"])
        wrong += q3_ok and not flag_ok  # blank is an answer too: a missed REVIEW is wrong
        checks += [
            Check(f"Q3 {w[KEY]}", q3_ok, q3),
            Check(f"Flag {w[KEY]}", flag_ok, flag),
        ]
    reward = score(sum(c.ok for c in checks), wrong, len(checks))
    return Grade(reward, label(reward), tuple(checks))
