# Status

As of 2026-12-16, after the k = 3 runs. "Verified" means a test or a run we can point to. The fast suite gives 276 passed and 10 VM tests deselected (`uv run pytest`). Real-VM Episodes in all: 82, 3 masked (3.7%); 54 of them are committed in `results/`.

| Component | State | Evidence | How the rest gets done |
|---|---|---|---|
| Tasks and graders (invoice, fund_update, invoice_hard) | Works, verified without a VM, including added rows and duplicate keys (ADR0019). All three graded on real Numbers. invoice and fund_update: oracle, noop, partial and agent runs, tamper for invoice (40 Episodes). invoice_hard: oracle, noop, partial, tamper (6) and agents k = 3 on seeds 0–2 (9), mean 0.095 over 7 scored. | `test_graders`, `test_judge`, `test_contract`, `test_invoice_hard`; `results/*/run.json`; ADR0007, ADR0019, ADR0025, ADR0033 | invoice and fund_update at k = 3 over OpenEnv: 18 of 18 at 1.0, so saturated for this model (`2026-12-16-k3-agents`). invoice_hard's agent reward is set by the 100-step limit (open work). invoice seeds 0 and 1 have no missing row (docs/manual/use-cases/overview.mdx). |
| Episode log, MacEnv, OpenEnv server | Works, verified with the folder sandbox and on real VMs. | `test_episode`, `test_env`; run.json | — |
| `sandbox.py` on cua-spacesd | Works. 8 of 8 VM tests pass on `bom-golden`, twice. | `test_sandbox`, `test_vm`; ADR0005, ADR0016, ADR0026 | — |
| Per-VM token | Works, verified. | `test_sandbox`, `test_vm`; ADR0013 | — |
| Foreground clicks | Works on a VM. A click is still refused when a system prompt or another app is in front (UAT 2, UAT 3); in the 9 invoice_hard agent runs, 15 of the 25 `tool_error`s are such refusals over a Finder window not in front (the other 10 are `no frame within 15 s` during one host stall). | `test_vm`; ADR0014; `results/analysis.md` | Retry a refused click once after activating the app (ADR index, open work). |
| Golden build (Numbers copied from host) | Build 2 (Contacts answered, ADR0029), 2026-12-15, with a person at the VM; `bom report` records it as `golden`. Its screen access expires on 2027-01-14. | `cli.py install`; ADR0015, ADR0017, ADR0026 | Rebuild before 2027-01-14. Record the image tag (ADR0026). |
| Numbers seed/export (AppleScript) | Works on macOS 26.5. Collect is fixed by golden build 2: at most 5.5 s in 9 Episodes (four took 129–181 s before, behind the Contacts prompt). Setup is still bimodal (about 8 s or 31 s): Numbers' first launch after boot is slow, in one attempt, with no prompt (A22). | `numbers.py`; `results/analysis.md` | Find what the cold launch waits on. |
| Real-VM episodes (WP-4) | Done for invoice and fund_update on 2026-12-15: 40 Episodes, 0 masked. The 19 later Episodes (invoice_hard, OpenEnv client) had 2 masked; see the Mask rate line. Invoice: oracle 11/11 at 1.0, noop 3/3 at 0, tamper 2/2 `tampered` (`2026-12-15-invoice`). fund_update: oracle 3/3, noop 3/3, partial 3/3 at the predicted fraction (`2026-12-15-fund-update-partial`). One deviation: invoice seed 1 partial scored 0 `fail` behind the Contacts prompt. | the three run.json, `results/expected.md`, `results/analysis.md` | — |
| fund_update emails | Works. The emails are `.txt` files in `~/Documents/Mail`. No account, no key. AgentMail is gone. | `tasks/fund_update.py`, `test_fund_update_emails_are_text_files_with_the_correction_last`; ADR0025 | Limit: the task no longer uses Mail (ADR0025). |
| `bom mcp` | Works on real VMs (9 Claude Code runs). Masks the Episode when the client closes stdin, and now on SIGTERM or SIGHUP too. | `test_mcp`, `test_sigterm_still_releases_the_episode`; ADR0011, ADR0028 | The signal fix is tested without a VM only. A client killed with SIGKILL is left to the sweep (next row). |
| Sweep of unended Episodes | Works: an Episode past its deadline is not live, so `bom prune` takes its VM. Verified on UAT 2's leftover. | `test_sweep_takes_the_vm_of_an_unended_episode_past_its_deadline`; ADR0028 | — |
| Claude Code rollout | Done: 9 runs through `bom mcp`, `--tools ""`. Before golden build 2, invoice 0: 2 of 3 at 1.0, 1 never ended (Contacts prompt). On build 2, invoice and fund_update seeds 0–2: 6 of 6 at 1.0, $4.37 in all. The later k = 3 runs went through OpenEnv's client; see that row. | `tests/test_uat.py` (`BOM_UAT`); `results/analysis.md` | opencode wasn't run (not installed). |
| `results/` and failure analysis | Done for all three tasks, with pass@k for invoice_hard (k = 3) and a red-team run. | `results/2026-12-15-invoice/`, `results/2026-12-15-fund-update-partial/`, `results/2026-12-15-agent-sweep/`, `results/analysis.md`, `test_results.py`; ADR0024 | Still open (ADR0024): teardown and wall time aren't in run.json. The golden is recorded as `build N @ <time>`, read when `bom report` runs. |
| Numbers Contacts prompt | Fixed: golden build 2 answers it (ADR0029). No prompt in 9 Episodes on it, agents included. | `results/2026-12-15-agent-sweep/run.json`; ADR0029 | — |
| Screen-prompt masking | Not built. No reliable signal yet. | ADR0015, ADR0026 | Until then the guard is rebuilding the golden image before its approval expires. |
| Scaling measurements (WP-3d) | Measured on one host: boot, setup, agent, collect, teardown, 2 VMs at once, mask rate. | `docs/design/specs/0007-spike.md`, run.json | Unmeasured: clone disk use, and whether a stopped clone holds a slot. |
| Scaling design | Written, inputs measured. Router and registry distribution not built. | 0005-scaling.md; ADR0021 | — |
| Claude Desktop extension (optional) | Built: `extension/backofficemac.mcpb`, a launcher that finds `bom` without the Terminal's PATH. The bundle passes `mcpb validate`. Unpacked and run with an empty PATH, it answers MCP `initialize` and lists all 18 tools (16 actions, `submit`, `start_task`). Claude Desktop opens its install preview with no error. | `extension/`; `test_extension_bundle_matches_its_source` | Not done: clicking Install and a chat episode in Claude Desktop (WP-7 check 2). Rebuild after an edit: `npx @anthropic-ai/mcpb pack extension extension/backofficemac.mcpb`. |
| `backofficemac` VM account | Deferred by decision: keep `lume` for the take-home. | ADR0012 | Create the account in the golden build, move auto-login and the CUA service to it, delete `lume`, reboot once. |
| Rollouts through OpenEnv's client | Done: the manual's client code drove one invoice Episode (1.0), the 9 invoice_hard agent runs, a red-team run, fund_update seed 0 (1.0), k = 3 on invoice and fund_update seeds 0–2 (19, 18 scored, all 1.0) and two instructed tamper runs (both declined), all through `bom serve`. A scripted PyAutoGUI-style policy ran through the manual's `translate()` with no tool error. No shipped harness kit: `results/rollout.py` is the record of how they were run, and the manual's cookbook is the recipe (ADR0032). | `results/2026-12-16-openenv-client/`, `-invoice-hard-agents/`, `-red-team/`, `-fund-update-agent/`, `-pyautogui-rows/`; `test_the_first_client_example_runs_as_printed` | A customer's own policy has not run (A2, A3). |

## Numbers

| Quantity | Value | Source |
|---|---|---|
| Screenshot | 1024x768 PNG, scale 1.0 | Measured (spec v4) |
| Base image download | about 24 GB | ADR0003 |
| Numbers archive | about 850 MB | ADR0017 |
| VM test run | about 3 min, 8 tests | ADR0016 |
| Clone → first frame (`provision_s`) | 28.1 / 30.9 s p50/p95, one at a time; 56 s when two boot together | 0007-spike.md |
| Setup (`setup_s`) | 6.4–9.2 s or 28.9–32.0 s (two clusters); on golden build 2, 7.9–9.0 s or 30.7–35.1 s | 0007-spike.md, `results/analysis.md` |
| Episode wall time | 71.2 / 74.2 s p50/p95, 12 oracle/noop; capped at 1200 s by `environment.toml` | 0007-spike.md |
| Agent time, Claude Code | 77.5 / 111.6 s p50/p95, 3 runs; 66 / 179 s, 6 runs on golden build 2 (client wall 112–232 s) | 0007-spike.md, `results/analysis.md` |
| Agent time, invoice_hard over OpenEnv | 342 / 559 s p50/p95, n = 9, every scored run at the 100-step limit; provision 48.7 / 75.2 s and setup 31.5 / 46.6 s with two at once | `results/2026-12-16-invoice-hard-agents/run.json` |
| Teardown | 7.5 / 8.3 s p50/p95 (n=13) | 0007-spike.md |
| Two VMs on one host | 1.35× one slot | 0007-spike.md |
| Mask rate | 3 of 82: two when two servers' connections dropped at once (invoice_hard agents), one when the harness's credential refresh failed (k3 agents); 0 in the other 79 | run.json |
| Guest failures after the agent acted (`sandbox_lost`, scored 0) | 0 of 82 | run.json `counts` |
| PNG size per step | about 320 KB with Numbers open, about 1 MB on the desktop | 0005-scaling.md |
| Golden image screen access | 30 days; today's image expires 2027-01-14 | ADR0015, ADR0026 |
