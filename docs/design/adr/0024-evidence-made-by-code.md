---
id: adrs-adr0024
title: 'ADR0024: Evidence is made by code and checked by tests (lessons from TaskMaster)'
description: Architecture Decision Record (ADR) for how real-VM runs become committed, checkable evidence
status: Complete
---

## Context

The work left is mostly evidence: real-VM episodes (WP-4), a real-model rollout (WP-7a), timings for the scaling plan (WP-3d) and `results/` with an analysis (WP-5). Before building it we reviewed TaskMaster, an RL environment project by the same owner (its ADRs 0002, 0006 and 0007, its runtime spec, `acceptance/` and `runs/`). Our core design already matches where TaskMaster ended up: one sandbox per episode, an append-only event log as the only state, a pure grader on the host, labels never in the sandbox, and an outside protocol served by one thin adapter (our `bom mcp`; their OpenEnv adapter) that never re-implements the end rule.

What TaskMaster does better is the evidence:

- **Expectations are written before the run.** A run's `experiment.json` says "pre-registered before results", and its RESULT.md lists every deviation.
- **Summaries are computed, never typed.** Each `run.json` has status counts, the unscored share and the records' digest. `acceptance/measure.py` turns record timestamps into p50 and p95, and its pass rules were fixed before any result.
- **Time is split into parts before anyone optimizes it.** A 51.6 s attempt splits into 35.1 s of model time, 3.8 s container start, 8.0 s grader and 4.6 s bookkeeping.
- **Write-ups are short and fixed in shape.** They give the command, then `k/n` counts, p50/p90, a "Reading:" line and a "Limit:" line.
- **Acceptance is a test.** One task under two harnesses must give exactly one `ended`, only allowed tool names, an unchanged task tree, and calls in the client's transcript that match the log.
- **Failures are a closed set, retried once, with a target.** Fewer than 1% unscored. A failure that hits every episode stops the run.

We checked our own log against this. `episode_started` is written after the VM boots, so `events.jsonl` can't tell boot time from setup time today. The scaling plan assumed it could.

## Decision

We will produce evidence the way the spec's new Evidence plan (E0–E5) says:

1. **Timings on the record.** `episode_started` carries `provision_s` and `setup_s`; `ended` carries `collect_s`.
2. **`bom report`.** A pure fold from episode folders to `run.json`: counts by policy × end reason × label × failed check, the masked share by reason, p50/p95 per phase, the commit and the golden digest.
3. **`results/expected.md`.** Committed before the first real run.
4. **WP-7a as `tests/test_uat.py -m vm`.** It saves the client's transcript in the episode folder and checks that the agent's environment holds no AgentMail key.
5. **`test_results.py`.** It re-judges every committed episode against its `reward.json`, then leak-scans `results/` for home paths, emails and key values.
6. **Retries and stops belong to the runner.** It retries a masked episode once on a fresh clone and stops after 3 masks in a row with one reason. `MacEnv` stays as it is.
7. **The per-host limit is found with the oracle.** Run at 1 VM, then 2.

## Consequences

- Every number a reviewer reads in `results/` can be traced to a file and recomputed by a test.
- A little more code: about 15 lines in `env.py` and about 60 for `report`, both pure.
- `results/` is capped at 25,000 characters of text, because a reader with a budget reads the repo.

We chose not to copy five things:
- Gitignoring all evidence, so that nobody else can check a result.
- One-off shell scripts per run.
- Vendor names in customer text.
- A grading sidecar. TaskMaster built one and then removed it.
- Marking a failure only by a missing reward. We keep `{"masked": reason}`.

## Verification

- Done: the review findings were checked against TaskMaster's files. The spec gained the Evidence plan (v7). Its change log moved to `0008-spec-changelog.md` and its spike risks to `0007-spike.md`, which keeps the spec under the 20,000 characters a reader takes from one file.
- Built, no VM (2026-12-15): E0, E1, E2, and E5's tests.
  - E0: `episode_started` has `provision_s`, `setup_s` and, from `bom episode`, `policy`; a graded `ended` has `collect_s`. `REQUIRED` is unchanged.
  - The plan missed one thing: `tampered` and `sandbox_lost` can't be re-judged from `out.csv` alone. So a graded `ended` also records the Submission minus its rows (`alive`, `hashes`, `error`).
  - E1: `report.py` (57 lines, core 732 of 800) and `bom report RUN_DIR... [-o FILE]`, which adds the commit.
  - E2: `results/expected.md`.
  - E5: `test_results.py` re-judges committed episodes and leak-scans `results/`. Fixtures show it catches an edited reward or table and each leak kind. `test_uat.py` (`-m vm`) is collected and skipped.
  - `uv run pytest`: 154 passed, 9 deselected.
- Real VMs (2026-12-15): E3–E5 ran. `results/2026-12-15-invoice/run.json` and `results/analysis.md` hold the results.
  - E3: oracle 11/11 at 1.0 (three per seed for seeds 0–2, plus two started together), noop 3/3 at 0 `fail`, and `bom episode --policy tamper` 2/2 `tampered`, none masked. That matches `expected.md`. The tamper policy is the oracle's fix plus one byte appended to the first protected PDF, through the control plane before submit.
  - Two at once: 2 Episodes in 105 s, 1.35× one slot. Boot slowed from 28 s to 56 s.
  - E4: three `test_uat.py` runs gave 1.0, 1.0, and one that never submitted. In that run a Numbers Contacts prompt that no click could dismiss stopped the agent, and `bom mcp` exited without masking the Episode. The client now runs from a neutral folder, and `client.jsonl` writes the home folder as `~`. opencode isn't installed, so it was not run.
  - E5: `test_results.py` re-judges the committed oracle, noop, tamper and agent Episodes and leak-scans `results/`. It passes.
  - `instance/` isn't committed. `regrade` rebuilds it from the task and seed and asserts the digest recorded on `episode_started`. That's stronger than a committed copy and costs no space.
  - The committed `client.jsonl` keeps only tool calls, text results and the final result line.
  - The cap became 36,000 judge-visible characters (PDFs and PNGs excluded).
- Real VMs, second run (2026-12-15): `bom episode --policy partial` (the first half of the oracle's row changes) and fund_update, pre-registered at 9ef1b42. fund_update oracle 3/3 at 1.0, noop 3/3 at 0, partial 3/3 between 0 and 1; invoice partial 2/3 `partial`. `results/2026-12-15-fund-update-partial/` holds run.json and one partial Episode, so success, partial, fail and tampered each have a committed real-VM Episode; masked has none.
  - The third invoice partial scored 0: a screenshot during collect shows Numbers' Contacts prompt blocking the export. That is the golden image's defect (ADR0029).
- Golden build 2 (2026-12-15, pre-registered at a58226c): `bom report` now records `golden` as `build N @ <marker time>`, read at report time. Partial 0.4, tamper `tampered`, oracle 1.0, and every collect ≤ 5.5 s; setup stays bimodal (a cold Numbers launch, not Contacts). Six Claude Code runs on invoice and fund_update seeds 0–2 all scored 1.0 (`results/2026-12-15-agent-sweep/`).
- Trajectories (2026-12-15, no VM): `report.transcript` reduces the client's stream-json to `transcript.jsonl` (text, calls, text results, the result line; a screenshot becomes its `shots/` path). `test_uat.py` writes it next to `client.jsonl`, and `bom report` reads it for `agents` (model, calls, turns, cost, seconds) and `models`. All 9 agent Episodes are committed with 2–3 frames each, and `test_results.py` checks run.json's agent numbers against them. The whole-repo judge lists `.jsonl` files without reading them, as it does images; the recursive judge's store reads them.
- Still open:
  - Teardown and wall time are printed by `bom episode`, not recorded in `run.json`.
  - Masking a guest prompt the agent didn't cause (the Contacts prompt) and masking on client exit. ADR0028 covers the VM such an exit leaves behind.
