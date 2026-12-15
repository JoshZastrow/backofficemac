# Assumptions register

As of commit `6759413`, 2026-12-15, after the first real-VM runs. **Confirmed** names the evidence. **Guessed** means nobody has checked it yet. When evidence arrives, update the row. Don't delete it.

| # | Assumption | Confirmed or guessed | Why it's reasonable | Depends on it | If it's wrong |
|---|---|---|---|---|---|
| A1 | The customer wants to train agents in their own RL stack, not run a benchmark. | Confirmed: brief, as restated in 0001-macos-rl-environments.md §1 ("train their computer use system", "grindable... training environments"). | It's what they asked for. | Masking (ADR0008), seeds, OpenEnv (ADR0009) | If it's really an eval, a fixed test set matters more than seeds and masking. |
| A2 | They bring their own models and harnesses. | Partly confirmed: 0001-macos-rl-environments.md §5 puts the harness and training out of scope. Which harness they use is a guess. | Labs own their policy code. | Tool names (ADR0009); no harness in the repo | We'd owe them a reference harness. `examples/claude_harness.py` was dropped. |
| A3 | OpenEnv fits their stack. | Guessed. 0001-macos-rl-environments.md §6 Q2 asked them. No answer is recorded. | OpenEnv plugs into common RL trainers (contract review). | `env.py`, `server.py` | Write a thin adapter over `MacEnv`. `bom mcp` shows a second front end is ~125 lines. |
| A4 | They run it on Apple Silicon Macs they own. | Guessed: our proposal (0001-macos-rl-environments.md §2), not the brief. | macOS VMs only run on Apple hardware. Cloud Macs bill a 24 h minimum. | ADR0003, `bom install`, 0005-scaling.md | Cloud Macs need lease terms that cover this use (A6). |
| A5 | Two macOS VMs per host, at most. | Confirmed by docs: macOS licence §2B(iii) (read from this host's licence file, macOS 27.3). Lume docs say Apple Virtualization enforces it, and `run` returns 409 at the limit. We haven't tried a third VM. | It's Apple's own text. | 0005-scaling.md, ADR0021 | Only a written agreement with Apple lifts it. |
| A6 | Our use is a permitted use of macOS VMs. | **Guessed, legal risk.** §2B(iii) allows VMs only for software development, testing during development, macOS Server, or personal non-commercial use. It bars service-bureau and time-sharing use. Leasing (§3, how EC2 Mac works) covers only CI. RL training isn't named. | Training and testing an agent is arguably software development. | The whole product | Get legal sign-off or a written Apple agreement before selling hosted capacity. |
| A7 | The host runs macOS 26 or later. | Confirmed: a VM can't be newer than its host, and Numbers 16 needs 26.0 (ADR0004, ADR0017). | — | README, manual hardware check | Customers on 15 upgrade first (ADR0004). |
| A8 | Numbers copied from the host is licensed and works. | Works: **confirmed.** Numbers 16.0 opened in a macOS 26.5 VM with no sign-in (ADR0017). The full golden build on 2026-12-15 passed its CSV round trip and 8/8 VM tests (ADR0026), and 19 invoice Episodes ran on it (run.json). Licensed: **guessed**. The App Store terms cover devices you "own or control", and nobody has checked whether a VM counts. | It's the customer's copy, on their own Mac. | `bom install`, both tasks | Switch apps (changes ADR0002) or move to cloud Macs. |
| A9 | The App Store won't sign in inside a VM. | Confirmed: it failed on our first try, and Parallels documents the same limit (ADR0017). | — | ADR0017 | If Apple lifts it, sign in inside the VM instead of copying. |
| A10 | Screen-access approval in the golden VM carries into every clone. | Confirmed: clones of `bom-golden` passed 8/8 VM tests twice, including the two typing tests that the prompt used to break (ADR0016, ADR0026), and 19 invoice Episodes ran with 0 masked (run.json). How long it lasts is A20. | The approval is stored on disk. | ADR0015, every episode | Clones hit the prompt and input is lost. That should be masked, but nothing detects it yet. |
| A11 | Grading the final table is enough. | Confirmed for invoice on real Numbers: run.json scores oracle 11/11 at 1.0, noop 3/3 at 0 with exactly their seed's checks failing, and tamper 2/2 `tampered`, as `expected.md` said. Both agent rewards match their transcripts. `test_results.py` re-judges the committed Episodes. fund_update: one oracle at 1.0 on a VM (`fund_update-0-3d6e09c7`, ADR0025). Without a VM, `test_graders` covers oracle, no-op, partial, over-edit and reformatted on seeds 0–2, plus added rows and duplicate keys (ADR0019). | The same result gets the same reward. MacArena and OSWorld grade final state. | `grading.py`, `tasks/` | Grade the trajectory only where process matters. |
| A12 | Masked is not zero. | Confirmed in tests: `test_env` (host exception), `test_mcp` (disconnect, SIGTERM; ADR0028). Real mask rate: 0 of 19 (run.json). | Infra noise shouldn't train the policy. | `env.py`, ADR0008 | A policy that learns to cause masks shows up as a rising mask rate. |
| A13 | Answer keys never enter the VM. | Confirmed by code: setup uploads only files under `guest/` (`env.py`). `answer.json` stays on the host. No test asserts it yet. | — | ADR0006 | The agent could read the key from inside the VM. |
| A14 | An agent with a host shell can read answer keys. | Confirmed by inspection: keys are in `~/BackOfficeMac/runs`, readable by the user (ADR0011). Not exploited in a test. | — | ADR0011, WP-7 check 1 (`--tools ""`) | Known hole. Fix: write runs as a separate account. |
| A15 | fund_update's emails work as `.txt` files in the VM, with no mail account. (Replaces "AgentMail delivers fund_update mail", retired with ADR0025.) | Confirmed: on a golden clone the files land in `~/Documents/Mail`, and Quick Look and TextEdit show them (ADR0025). The oracle scored 1.0 once on a real VM (`fund_update-0-3d6e09c7`). No agent has read them yet. | No credential, no network, and each Episode gets its own files. | fund_update, ADR0025 | Bring Mail back with a hand-added offline account, still untested (ADR0025). |
| A16 | The target is 100+ concurrent rollouts. | Confirmed: brief (0001-macos-rl-environments.md §5). It's a design target, not a load test (0001-macos-rl-environments.md §6). | — | 0005-scaling.md, ADR0021 | — |
| A17 | One VM per OpenEnv server is fine at scale. | Guessed: chosen for simplicity (`SUPPORTS_CONCURRENT_SESSIONS = False`). | A host holds two VMs, so it runs two servers at most. | `env.py`, ADR0009 | One server per host with two sessions. A small change. |
| A18 | 8 GB and 4 cores per VM are enough. | Guessed: `environment.toml` defaults, not measured with Numbers. Lume docs say a 16 GB host for one 8 GB guest. | Numbers and Mail are light. | Host sizing | Two slots need roughly 24 GB hosts (estimate). The README says 16 GB, which fits one slot. |
| A19 | Numbers in the golden image can raise a Contacts prompt mid-episode that the agent can't answer. | Confirmed once: UAT 2 (`invoice-0-798ff663`, `shots/0027.png`), and in collect (`contacts-prompt-during-collect.png`). Fixed by golden build 2 (ADR0029): on it, 9 Episodes (6 Claude Code runs on invoice and fund_update, seeds 0–2) met no prompt and every collect took at most 5.5 s, against four of 129–181 s before (`2026-12-15-agent-sweep/run.json`). | — | Every agent Episode that opens the ledger; ADR0008 | Closed for this prompt. Masking any system prompt in front is still open (ADR0015). |
| A20 | Screen access lasts 30 days, and every clone of one image loses it on the same day: 2027-01-14 for today's image. | 30 days confirmed: `kScreenCapturePrivacyHintPolicy` = 2,592,000 s in `ScreenCaptureApprovals.plist` (ADR0015). The shared date is inferred: clones copy that file (ADR0026). Not observed yet. | Clones copy the disk. | ADR0015, ADR0026, 0005-scaling.md | Episodes meet the prompt fleet-wide, and nothing masks it yet. Rebuild the image before then. |
| A21 | Two VMs per host give 1.35× one slot, not 2×, because boot doubles when both boot at once. | Confirmed once: one host, 2 oracle Episodes in 105 s; `provision_s` 56 s each, against 28 s alone (0007-spike.md, `results/analysis.md`). | — | 0005-scaling.md, ADR0021 | Staggered starts might do better. Untested. |
| A22 | Setup takes about 8 s or about 31 s, because the first Numbers launch after boot is slow. | Timing confirmed: `setup_s` 6.4–9.2 s or 28.9–32.0 s before golden build 2, 7.9–9.0 s (5 of 9) or 30.7–35.1 s (4 of 9) after (run.json). The earlier inference (a failed attempt and a retry) was wrong: on a golden clone Numbers' first open-and-save after boot took 24.4 s in one successful attempt with no prompt on screen, the second 2.8 s. Not the Contacts prompt either: it persists on build 2. | — | `numbers.py`, 0005-scaling.md's `t_boot` | Find what the cold launch waits on, and why only about half the boots hit it. |

## Confirmed requirements vs our guesses

The brief itself isn't in the repo. 0001-macos-rl-environments.md §1, §2 and §5 restate it, and the contract review's opening sums it up.

**The brief states:**
- Train computer-use agents on realistic, verifiable macOS work.
- At least two original tasks in native macOS apps; at least one with multiple instances whose initial states differ meaningfully. (Three seeds per task is our choice.)
- Graders with partial credit, tested on success, partial, failure and reward hacking.
- At least one end-to-end agent rollout, with failure analysis.
- A credible architecture for 100+ concurrent rollouts.
- Handoff: repo, README, results folder, write-up.

**We inferred:**
- The framing in 0001-macos-rl-environments.md §1 ("long-running, permission-aware, background work") is our reading of the customer, not the brief's words.
- OpenEnv as the protocol (A3).
- The customer's own Macs (A4).
- macOS 26 (A7).
- Numbers and Mail as the apps (ADR0002).
- Email as files in the VM, not Mail (A15, ADR0025).
- Pixels-only observation (ADR0006).
- Final-state grading (A11).
- One VM per server (A17).
- The out-of-scope list in 0001-macos-rl-environments.md §6.
- That the macOS licence permits this use (A6).
