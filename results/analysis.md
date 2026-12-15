# Analysis: invoice on real VMs (2026-12-15)

Run `2026-12-15-invoice/`: 19 Episodes, one Mac, one golden image. Code at 48da1f3 for every Episode except UAT 3, which ran at b77b800; the only change between them is the sweep's deadline rule. Golden digest: not recorded. Checked against `expected.md`.

- E3: `uv run bom episode invoice SEED --policy oracle` (×3) and `--policy noop` for seeds 0–2, one at a time; `--policy tamper` on seed 0, twice.
- 2 VMs: oracle on seeds 1 and 2, started together.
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

From `bom episode`'s output (not in run.json): teardown 7.5 / 8.3 (n=13), and wall 71.2 / 74.2 for the 12 one-at-a-time runs (850 s in all). Two at once: both finished 105 s after starting (walls 101.3 and 82.0), 52.5 s each, so 1.35× one slot's rate. Boot slows to 56 s when two boot together.

## Committed

The folders for oracle `invoice-0-d6df007d`, noop `invoice-0-35b6eb72`, tamper `invoice-0-69a102dc` and agent `invoice-0-595cbf6b` hold `events.jsonl`, `reward.json` and `out.csv`; the tamper has no `out.csv` because its export failed. `instance/` is not committed: `test_results.py` rebuilds it from the task and seed and checks the digest. The agent's `client.jsonl` keeps only its tool_use blocks, tool results that carry text (start_task's first line, submit, refusals) and the result line. Images, thinking, hook output and image stand-ins that name local paths were dropped. The other agents: one shot each, events left out for size.

## Agent episodes

- **UAT 1, `invoice-0-595cbf6b`: 1.0 success.** 37 calls (19 key, 7 left_click, 5 type, 5 wait, submit). Agent time 77 s; client 175 s, 39 turns, $0.66.
  - What it did: opened the PDFs in Quick Look from Finder, then the ledger. It fixed vendor INV-1663, amount INV-9376 and orphan INV-3281 (`NO INVOICE`), saved and submitted.
  - Final shot `shots/0037.png` shows the fixed table. No call was refused.
  - Its reply's fixes and "reward 1.00" match `reward.json`, and the test checked MCP calls = `tool_call` events.
  - Odd: provision 50 s (others 25–33 s).
- **UAT 2, `invoice-0-798ff663`: no reward, never ended; test failed.** 33 calls; $0.62, 35 turns.
  - Opening the ledger raised macOS's "Numbers would like to access your Contacts" (`shots/0027.png`).
  - The guest input service refused three clicks on Don't Allow ("not the app in front"), and Escape and Return did nothing. The agent stopped and asked for a person, without submitting. Its diagnosis was right.
  - `bom mcp` then exited without masking the Episode or deleting its VM.
- **UAT 3, `invoice-0-fc2dea97`: 1.0 success.** 50 calls (17 wait, 16 key, 10 left_click, 4 type, 2 double_click, submit). Agent time 112 s; client 171 s, 52 turns, $0.85.
  - Two clicks were refused while a Quick Look preview was in front. It closed the preview, used Cmd+Tab to reach Numbers and retried.
  - Same three fixes. Final shot `shots/0048.png`; its reply matches `reward.json`.

## Flakiness and oddities

- No oracle scored below 1.0.
- **setup_s has two clusters:** 6.4–9.2 s (8 of 19) and 28.9–32.0 s (11 of 19). The ~22 s gap is one failed Numbers seed attempt (`numbers.py` waits 20 s for a document, then `killall; sleep 2` and retries). Most first launches after boot don't answer.
- **Both tamper collects were slow:**
  - 181 s, an export that failed at `sb.run`'s 180 s limit, and 131 s. The other 17 collects took at most 6.8 s.
  - The labels were still right, because hashes are judged first.
  - Cause not proven: no shot is taken during collect. A gap of about 120 s fits one AppleEvent timeout, and UAT 2 shows that Numbers can raise a prompt nobody answers.
  - In an oracle Episode this would have scored 0 (output unreadable), not masked.

## Prune (WP-7 check 4)

1. A stopped clone of bom-golden named `bom-invoice-0-leftover0`: `bom prune` deleted it and kept bom-base and bom-golden.
2. UAT 2's leftover: `bom prune` kept it, because its Episode never ended. Fixed in b77b800: an Episode past its deadline is not live. After its deadline, `bom prune` deleted it and kept bom-base and bom-golden.

**Reading:** On real VMs the grader scores exactly as pre-registered: 11/11 oracles 1.0, 3/3 noops 0, 2/2 tampers caught, none masked. A model with no shell solved invoice 0 in 2 of 3 runs, and each reward matches its transcript.

**Limit:** One task, one agent seed, 3 agent runs and one host. The golden image lets Numbers ask for Contacts. That blocked 1 of 3 agents, and no rule masks it. A client that exits mid-task leaves its Episode unended. fund_update was not run: Mail had no account and the AgentMail key could not delete.
