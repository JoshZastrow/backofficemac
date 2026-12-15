# Assumptions register

As of commit `e3fdfb0`, 2026-12-15. **Confirmed** names the evidence. **Guessed** means nobody has checked it yet. When evidence arrives, update the row. Don't delete it.

| # | Assumption | Confirmed or guessed | Why it's reasonable | Depends on it | If it's wrong |
|---|---|---|---|---|---|
| A1 | The customer wants to train agents in their own RL stack, not run a benchmark. | Confirmed: brief, as restated in trd.md §1 ("train their computer use system", "grindable... training environments"). | It's what they asked for. | Masking (ADR0008), seeds, OpenEnv (ADR0009) | If it's really an eval, a fixed test set matters more than seeds and masking. |
| A2 | They bring their own models and harnesses. | Partly confirmed: trd.md §5 puts the harness and training out of scope. Which harness they use is a guess. | Labs own their policy code. | Tool names (ADR0009); no harness in the repo | We'd owe them a reference harness. `examples/claude_harness.py` was dropped. |
| A3 | OpenEnv fits their stack. | Guessed. trd.md §6 Q2 asked them. No answer is recorded. | OpenEnv plugs into common RL trainers (contract review). | `env.py`, `server.py` | Write a thin adapter over `MacEnv`. `bom mcp` shows a second front end is ~125 lines. |
| A4 | They run it on Apple Silicon Macs they own. | Guessed: our proposal (trd.md §2), not the brief. | macOS VMs only run on Apple hardware. Cloud Macs bill a 24 h minimum. | ADR0003, `bom install`, scaling.md | Cloud Macs need lease terms that cover this use (A6). |
| A5 | Two macOS VMs per host, at most. | Confirmed by docs: macOS licence §2B(iii) (read from this host's licence file, macOS 27.3). Lume docs say Apple Virtualization enforces it, and `run` returns 409 at the limit. We haven't tried a third VM. | It's Apple's own text. | scaling.md, ADR0021 | Only a written agreement with Apple lifts it. |
| A6 | Our use is a permitted use of macOS VMs. | **Guessed, legal risk.** §2B(iii) allows VMs only for software development, testing during development, macOS Server, or personal non-commercial use. It bars service-bureau and time-sharing use. Leasing (§3, how EC2 Mac works) covers only CI. RL training isn't named. | Training and testing an agent is arguably software development. | The whole product | Get legal sign-off or a written Apple agreement before selling hosted capacity. |
| A7 | The host runs macOS 26 or later. | Confirmed: a VM can't be newer than its host, and Numbers 16 needs 26.0 (ADR0004, ADR0017). | — | README, manual hardware check | Customers on 15 upgrade first (ADR0004). |
| A8 | Numbers copied from the host is licensed and works. | Works: measured once. Numbers 16.0 opened in a macOS 26.5 VM with no sign-in (ADR0017). Licensed: **guessed**. The App Store terms cover devices you "own or control", and nobody has checked whether a VM counts. No full golden build yet. | It's the customer's copy, on their own Mac. | `bom install`, both tasks | Switch apps (changes ADR0002) or move to cloud Macs. |
| A9 | The App Store won't sign in inside a VM. | Confirmed: it failed on our first try, and Parallels documents the same limit (ADR0017). | — | ADR0017 | If Apple lifts it, sign in inside the VM instead of copying. |
| A10 | Screen-access approval in the golden VM carries into every clone. | **Guessed.** Clones copy the disk, but no golden VM built this way has passed `pytest -m vm`. The idea that macOS asks again monthly is also a guess (ADR0015). | The approval is stored on disk. | ADR0015, every episode | Clones hit the prompt and input is lost. That should be masked, but nothing detects it yet. |
| A11 | Grading the final table is enough. | Partly confirmed: `test_graders` covers oracle, no-op, partial, over-edit and reformatted on seeds 0–2, with no VM. Added rows and duplicate keys are covered since ADR0019. Never run on real Numbers. | The same result gets the same reward. MacArena and OSWorld grade final state. | `grading.py`, `tasks/` | Grade the trajectory only where process matters. |
| A12 | Masked is not zero. | Confirmed in tests: `test_env` (host exception), `test_mcp` (disconnect). Real mask rate not measured. | Infra noise shouldn't train the policy. | `env.py`, ADR0008 | A policy that learns to cause masks shows up as a rising mask rate. |
| A13 | Answer keys never enter the VM. | Confirmed by code: setup uploads only files under `guest/` (`env.py`). `answer.json` stays on the host. No test asserts it yet. | — | ADR0006 | The agent could read the key from inside the VM. |
| A14 | An agent with a host shell can read answer keys. | Confirmed by inspection: keys are in `~/BackOfficeMac/runs`, readable by the user (ADR0011). Not exploited in a test. | — | ADR0011, WP-7 check 1 (`--tools ""`) | Known hole. Fix: write runs as a separate account. |
| A15 | AgentMail delivers fund_update mail fast, one inbox per slot. | **Partly confirmed.** `mail.py` is built (ADR0018). The API showed self-sent mail as received in 7.2 s and 9.7 s. The current key lacks `message_delete` and `inbox_update`, so seeding fails and episodes mask until it's replaced. How fast Mail in the VM shows it is unmeasured. One golden image also means one inbox in Mail for every slot (scaling.md). | A hosted inbox keeps Apple IDs out of the VM (ADR0002). | fund_update, ADR0002 | Fall back to fund notices as files in Preview (contract review). |
| A16 | The target is 100+ concurrent rollouts. | Confirmed: brief (trd.md §5). It's a design target, not a load test (trd.md §6). | — | scaling.md, ADR0021 | — |
| A17 | One VM per OpenEnv server is fine at scale. | Guessed: chosen for simplicity (`SUPPORTS_CONCURRENT_SESSIONS = False`). | A host holds two VMs, so it runs two servers at most. | `env.py`, ADR0009 | One server per host with two sessions. A small change. |
| A18 | 8 GB and 4 cores per VM are enough. | Guessed: `environment.toml` defaults, not measured with Numbers. Lume docs say a 16 GB host for one 8 GB guest. | Numbers and Mail are light. | Host sizing | Two slots need roughly 24 GB hosts (estimate). The README says 16 GB, which fits one slot. |

## Confirmed requirements vs our guesses

The brief itself isn't in the repo. trd.md §1, §2 and §5 restate it, and the contract review's opening sums it up.

**The brief states:**
- Train computer-use agents on realistic, verifiable macOS work.
- At least two original tasks in native macOS apps; at least one with multiple instances whose initial states differ meaningfully. (Three seeds per task is our choice.)
- Graders with partial credit, tested on success, partial, failure and reward hacking.
- At least one end-to-end agent rollout, with failure analysis.
- A credible architecture for 100+ concurrent rollouts.
- Handoff: repo, README, results folder, write-up.

**We inferred:**
- The framing in trd.md §1 ("long-running, permission-aware, background work") is our reading of the customer, not the brief's words.
- OpenEnv as the protocol (A3).
- The customer's own Macs (A4).
- macOS 26 (A7).
- Numbers and Mail as the apps (ADR0002).
- AgentMail for email (A15).
- Pixels-only observation (ADR0006).
- Final-state grading (A11).
- One VM per server (A17).
- The out-of-scope list in trd.md §6.
- That the macOS licence permits this use (A6).
