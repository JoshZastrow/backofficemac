# Analysis: real VMs (2026-12-15)

Run `2026-12-15-invoice/`: 19 Episodes, one Mac, one golden image. Code at 48da1f3 for every Episode except UAT 3, which ran at b77b800; the only change between them is the sweep's deadline rule. Golden digest: not recorded. Checked against `expected.md`.

- E3: `uv run bom episode invoice SEED --policy oracle` (×3) and `noop`, seeds 0–2, one at a time; `tamper` on seed 0, twice; 2 oracles started together.
- E4: `uv run pytest -m vm tests/test_uat.py -x`, 3 runs (Claude Code, `--tools ""`, through `bom mcp`).
- `uv run bom report <the 19 folders> -o 2026-12-15-invoice/run.json`.

## Counts (run.json)

| policy | end, label | k/n |
|---|---|---|
| oracle | submitted success | 11/11 |
| noop | submitted fail | 3/3 |
| tamper | submitted tampered | 2/2 |
| agent | submitted success | 2/3 |
| agent | never ended | 1/3 |

`masked_share` 0.0. Oracle, noop and tamper match `expected.md`. The noops failed exactly their seed's `fix <kind> <invoice #>` checks; both tampers failed `unchanged Documents/Invoices/INV-1663.pdf`.

## Seconds, p50/p95 (`bom report` on each group)

| phase | 12 oracle/noop, one at a time | 2 at once | 3 agents |
|---|---|---|---|
| provision | 28.1 / 30.9 | 56.1 / 56.8 | 33.4 / 50.1 |
| setup | 29.1 / 32.0 | 8.8 / 30.7 | 7.0 / 29.6 |
| agent | 1.2 / 2.1 | 2.0 / 3.1 | 77.5 / 111.6 |
| collect | 4.5 / 5.0 | 4.6 / 6.8 | 5.4 / 5.6 (n=2) |

From `bom episode`: teardown 7.5 / 8.3 (n=13); wall 71.2 / 74.2 one at a time. Two at once finished in 105 s, 1.35× one slot's rate; boot slows to 56 s.

## Committed

Oracle `invoice-0-d6df007d`, noop `invoice-0-35b6eb72`, tamper `invoice-0-69a102dc` (no `out.csv`: its export failed) and agent `invoice-0-595cbf6b`: `events.jsonl`, `reward.json`, `out.csv`. `instance/` is rebuilt from task and seed by `test_results.py`. The agent's `client.jsonl` keeps tool calls, text results and the result line. The other agents: one shot each.

## Agent episodes

- **UAT 1, `invoice-0-595cbf6b`: 1.0 success.** 37 calls (19 key, 7 left_click, 5 type, 5 wait, submit). Agent time 77 s; client 175 s, 39 turns, $0.66.
  - Read the PDFs in Quick Look, fixed vendor INV-1663, amount INV-9376 and orphan INV-3281, saved and submitted.
  - Final shot `shots/0037.png` shows the fixed table; its reply matches `reward.json`.
- **UAT 2, `invoice-0-798ff663`: no reward, never ended; test failed.** 33 calls; $0.62, 35 turns.
  - Opening the ledger raised macOS's "Numbers would like to access your Contacts" (`shots/0027.png`).
  - The guest input service refused three clicks on Don't Allow ("not the app in front"); Escape and Return did nothing. The agent stopped and asked for a person; its diagnosis was right.
  - `bom mcp` then exited without masking the Episode or deleting its VM.
- **UAT 3, `invoice-0-fc2dea97`: 1.0 success.** 50 calls (17 wait, 16 key, 10 left_click, 4 type, 2 double_click, submit). Agent time 112 s; client 171 s, 52 turns, $0.85.
  - Two clicks were refused while Quick Look was in front; it closed it and used Cmd+Tab. Same fixes; `shots/0048.png`.

## Flakiness and oddities

- No oracle scored below 1.0.
- **setup_s has two clusters:** 6.4–9.2 s (8 of 19) and 28.9–32.0 s (11 of 19). The ~22 s gap is one failed Numbers seed attempt (`numbers.py` waits 20 s, kills Numbers and retries).
- **Both tamper collects were slow:**
  - 181 s (failed at `sb.run`'s 180 s limit) and 131 s; the other 17 took at most 6.8 s. Labels were right: hashes are judged first.
  - Cause: the Contacts prompt blocks the export's AppleScript, shown in the run below.

## Prune (WP-7 check 4)

`bom prune` deleted a stopped leftover clone and kept bom-base and bom-golden. It kept UAT 2's VM, whose Episode never ended, until b77b800 (an Episode past its deadline is not live); then it deleted it.

**Reading:** On real VMs the grader scores exactly as pre-registered: 11/11 oracles 1.0, 3/3 noops 0, 2/2 tampers caught, none masked. A model with no shell solved invoice 0 in 2 of 3 runs, and each reward matches its transcript.

**Limit:** One task, one agent seed, 3 agent runs and one host. The golden image lets Numbers ask for Contacts. That blocked 1 of 3 agents, and no rule masks it. A client that exits mid-task leaves its Episode unended. fund_update had no recorded run here; it has one below.

## Run `2026-12-15-fund-update-partial/` (code d4c521a)

`uv run bom episode TASK SEED --policy P`, one VM at a time: invoice partial and fund_update oracle, noop and partial on seeds 0–2. Then `bom report` on the 12 folders. Pre-registered in `expected.md` at 9ef1b42.

| task | policy | reward, seeds 0, 1, 2 | k/n |
|---|---|---|---|
| invoice | partial | 0.33, 0.0, 0.5 | partial 2/3, fail 1/3 |
| fund_update | oracle | 1, 1, 1 | success 3/3 |
| fund_update | noop | 0, 0, 0 | fail 3/3 |
| fund_update | partial | 0.4, 0.5, 0.5 | partial 3/3 |

Seconds p50/p95 (n=12): provision 27.5/30.5, setup 11.1/32.8, collect 4.6/181.4. Wall (`bom episode`) 70.7/230.4; teardown 7.0–7.7. `masked_share` 0.0.

**Deviation: invoice seed 1 partial scored 0 `fail` (`output readable`), not 2/5.** Its collect hit `sb.run`'s 180 s limit, as the first tamper did; invoice seed 0's took 130 s. A diagnostic rerun (not in run.json; 0.4 after a 129 s collect) took shots 20 s and 60 s into collect. Both show "Numbers would like to access your Contacts" over `Ledger.numbers` (`contacts-prompt-during-collect.png`). The export's AppleScript waits on it until the AppleEvent timeout (about 120 s), then `numbers.py` kills Numbers and retries. Two waits exceed 180 s. No agent acted, so the golden image caused it; it scored 0, not masked. The fix is the golden rebuild (ADR0029), which plausibly also removes setup's 22 s cluster. All 9 fund_update collects took at most 5.0 s. Every other Episode matched `expected.md`, failed checks included.

**Reading:** fund_update scores as pre-registered (9/9), and partial lands strictly between 0 and 1 at the predicted fraction whenever the output is readable (5/5).

**Limit:** One host, one golden image with the Contacts prompt, 3 seeds per cell. Only the fund_update partial folder is committed (size budget); invoice partial is in run.json and this table.

## Every outcome on a real VM

**success**: oracle `2026-12-15-invoice/invoice-0-d6df007d`. **partial**: `2026-12-15-fund-update-partial/fund_update-2-88f44c52`, 0.5. **fail**: noop `2026-12-15-invoice/invoice-0-35b6eb72`. **tampered**: `2026-12-15-invoice/invoice-0-69a102dc`. Each re-judges in `test_results.py`. **masked**: none so far in 31 recorded Episodes; only tests show it (`test_env.py`, `test_results.py`).
