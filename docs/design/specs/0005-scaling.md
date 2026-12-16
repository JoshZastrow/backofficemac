# Scaling to 100+ concurrent rollouts

A design, not a load test (0001-macos-rl-environments.md §6). Inputs are named variables that WP-3d fills from `events.jsonl`. See ADR0021 and assumptions A4–A6, A17, A18, A20, A21.

## Hard limits

- **Apple Silicon only.** macOS guests need Apple's Virtualization framework.
- **Two macOS VMs per host.** macOS licence §2B(iii) sets the limit. Lume's docs say Virtualization enforces it, and `POST /vms/{name}/run` returns 409 at the limit. Only running VMs count. A stopped clone is just disk (we believe this; spike risk 6 asks).
- **Permitted use.** The same clause allows VMs only for development, testing, macOS Server or personal use. It bars service-bureau use. Before anyone sells hosted capacity, legal has to confirm RL training fits (A6).
- **Host ≥ guest.** Hosts need macOS 26+ (ADR0004).
- **Memory.** Lume's docs want a 16 GB host per 8 GB guest. Measured (2026-12-16, `results/2026-12-16-invoice-hard/host-samples.csv`): two running guests sized 8 GB peaked at 7.3 GB of host memory together (about 3.7 GB each) during scripted episodes. An agent episode keeps Numbers and Preview open longer, so plan 24 GB hosts for two slots (A18).

## Shape

```
harness ──WS──▶ router ──▶ host k: slot 0 = OpenEnv server :8000 + VM
                                   slot 1 = OpenEnv server :8001 + VM
```

- **Slot.** A slot is one OpenEnv server and one VM at a time. That's how `env.py` works today (`SUPPORTS_CONCURRENT_SESSIONS = False`).
- **Host.** A host runs two slots, both cloned from one local golden image.
- **Router.** A small scheduler that keeps a table of slots: `host:port` and `idle`, `busy` or `draining`. A harness asks for a session, gets one idle slot's WebSocket URL, and talks OpenEnv to it directly. It can also queue `(task, seed)` jobs (contract review).
- **Not fleet-ready.** `bom serve` binds `127.0.0.1` with no auth (out of scope, 0001-macos-rl-environments.md §6). A fleet needs a private network or a per-slot token.

## Formulas

| Name | Meaning | Value |
|---|---|---|
| `C` | target concurrent rollouts | 100 (brief) |
| `t_boot` | clone + boot + first frame (s) | One VM: 57 (p50 `provision_s` 28.1 + `setup_s` 29.1). Two agent VMs at once, the case the fleet runs: 80.2 p50, 121.8 p95 (`provision_s` 48.7 / 75.2 + `setup_s` 31.5 / 46.6, n 9, `results/2026-12-16-invoice-hard-agents/run.json`) |
| `t_ep` | agent time per episode (s) | `invoice`: 77.5 p50, 111.6 p95 (n 3, Claude Code on invoice 0). `invoice_hard`: 342 p50, 559 p95 (n 9, two at once, every scored run at the 100-step limit). At most `deadline_s` = 1200 |
| `t_down` | export, grade, delete (s) | 12 measured (`collect_s` 4.5 + teardown 7.5, p50) |
| `m` | mask rate | 3 of 82 measured (one connection drop took two; one harness credential failure) |
| `t_pair` | two episodes on one host at once, provision to `ended` (s) | 87.4, 98.8, 101.8 in 3 trials (scripted `invoice_hard`, agent time near 0; `concurrency` in `results/2026-12-16-invoice-hard/run.json`). Paired: `provision_s` p50 54.2, p95 67.2 (n 6); `setup_s` p50 23.4, p95 33.8 |
| `t_*` paired, agents | the same phases with two agent Episodes at once (s), n 9 | `provision_s` 48.7 p50, 75.2 p95; `setup_s` 31.5, 46.6; `collect_s` 6.4, 9.0 (n 7); `results/2026-12-16-invoice-hard-agents/run.json` |
| `H_spare` | spare hosts for loss and image rollouts | a choice |

```
hosts            = ceil(C / 2) + H_spare
episodes/slot/h  = 3600 / (t_boot + t_ep + t_down)
scored/h (fleet) = 2 * hosts * episodes/slot/h * (1 - m)
```

Measured values come from `results/2026-12-15-invoice/run.json` and `docs/design/specs/0007-spike.md` (WP-3d). With them, `episodes/slot/h` = 3600 / (57 + 78 + 12) ≈ 24 for one slot alone.

**Two slots on one host, measured in 4 trials.** The first (2026-12-15) gave 2 oracle Episodes in 105 s. Three more (2026-12-16) gave 87–102 s per pair, 75 scripted Episodes per host per hour (`bom report` `concurrency`). Boots contend: paired `provision_s` p50 is 54 s against 28 s alone. So for agent episodes a host does `2 * 3600 / (t_boot_paired + t_ep + t_down)` = 2 × 3600 / (78 + 78 + 12) ≈ 43 episodes per hour at the measured `t_ep` p50, and 2 × 3600 / (78 + 1200 + 12) ≈ 5.6 at the deadline. For 100 concurrent rollouts that is 50 hosts plus spares; at the p50 they finish about 2,100 episodes per hour.

**Checked against paired agent runs.** For `invoice_hard` with two agents at once (n 9), the formula gives 2 × 3600 / (48.7 + 31.5 + 342 + 6.4 + 7.5) ≈ 16.5 episodes per host-hour at the p50s, and 2 × 3600 / (75.2 + 46.6 + 559 + 9.0 + 8.3) ≈ 10.3 at the p95s. `bom report` measured 16.3 over the same run (`concurrency`). For `invoice` and `fund_update` with two agents at once (n 18, `2026-12-16-k3-agents`), the p50s (56.4 + 29.5 + 128.7 + 8.8 + 7.5) give ≈ 31 per host-hour against 28.1 measured. So for 100 concurrent `invoice_hard` rollouts, 50 hosts finish about 820 episodes per hour, `m` = 2/59 leaving about 790 scored.

The first estimate (before any measurement: `t_boot` 60 s, `t_ep` at the 1200 s cap, `t_down` 0) gave 2.9 episodes per slot per hour; it is the deadline-bound floor and is kept only in git history.

**Main bottleneck.** The two-VM licence limit per host makes hosts, not CPU or memory, the unit of scale: 100 concurrent rollouts need 50 hosts, whatever the hardware. Within a host, agent time dominates (`t_ep` p50 78 s for `invoice`, against 78 s for a paired boot and 12 s down), so faster boots give at most about 1.5x. A screenshot is a 1024x768 PNG of about 320 KB with Numbers open.

**Built and not built.**

| Part | State |
|---|---|
| One slot: `bom serve --host --port`, one VM per server, masked close | Built and tested (`tests/test_server.py`) |
| Two slots on one host | Run: 4 paired trials (above) |
| Sweep of leftover VMs | Built (`bom prune`, the sweep before each reset; ADR0028) |
| Episode names its code and image (`version`, `build`) | Built |
| Router, warm pool, registry push and pull, per-slot auth, screen-prompt check | Not built: this document is their design |

## Golden image distribution

1. Build `bom-golden` once on a build Mac, with a person to click Allow and Continue (ADR0015, ADR0017). See ADR0026, "Apps are seeded once, by hand, into the golden image": a person per image build, the app version taken from the build Mac, and screen access that expires fleet-wide 30 days after the build (2027-01-14 for today's image).
2. Run `uv run pytest -m vm` against it (ADR0005).
3. Push it to a private OCI registry: `lume push bom-golden bom-golden:<date> --registry <reg> --organization <org>`.
4. Each host runs `lume pull bom-golden:<date> bom-golden` before it takes work.
5. Each Episode names its software: `episode_started` records `version` (package version and git commit) and `build` (the golden marker, for example `build 2 @ 2026-12-15T19:03:50+00:00`). With a registry, the image tag replaces the marker.

We haven't checked whether copying a golden image that contains the customer's Numbers to other hosts they own is licensed (A8).

## Clones and the warm pool

Every episode clones the stopped golden VM and deletes the clone afterwards (ADR0003). Lume's docs ask for about 50 GB free per macOS guest. Clones are APFS copy-on-write. Measured (2026-12-16, `host-samples.csv`): with two clones running, the host's free disk fell by 2.96 GB, so about 1.5 GB per live clone, against the golden's 30 GB. Right after both clones were deleted only 0.9 GB had come back; a few minutes later free disk was above where it started, so APFS frees a deleted clone late, not never. Each Episode folder keeps about 1.5 MB.

**The warm pool runs into the two-VM limit.** Booting the next clone while the current episode runs uses the host's second VM, so the host has only one active slot. Compare two active slots with no pre-boot against one active slot plus one warming:

```
two slots, cold:       2 / (t_boot + t_ep + t_down)
one active, one warm:  1 / (t_ep + t_down)        (when t_boot < t_ep + t_down)
```

Two cold slots win whenever `t_ep + t_down > t_boot`, which should be almost always. So the plan:

- Pre-clone. A stopped clone doesn't count against the limit.
- Keep the server and the instance folder ready.
- Boot only when a session arrives.
- Revisit if WP-3d shows `t_boot` close to `t_ep`. cua's docs report a first step 19 s after restoring a saved 8 GiB VM on a Mac mini. That's their number, not ours, and an option for later.

## Host loss and retries

| Failure | Result | Router action |
|---|---|---|
| Host or server dies | No reward is written. The harness sees the WebSocket drop. | Treat as masked. Retry the same `(task, seed)` on another host, at most twice. Mark the host `draining`. |
| Clone fails to boot, or setup fails | `masked` (ADR0008) | Retry on another slot. |
| VM lost after the agent acted | `sandbox_lost`, 0 (ADR0008) | No retry. The agent may have caused it. |
| Leftover `bom-*` VMs after a crash | The sweep removes them before the next episode (ADR0003). | — |

Watch `m` per host and image tag. A climb means a bad host, or a policy that learned to cause masks (ADR0008).

## Image updates

1. Rebuild the golden image (a person is needed).
2. Run the VM tests.
3. Push a new tag.
4. Set hosts to `draining` one batch at a time. Each batch finishes its episodes, pulls the new tag, then goes `idle`. `H_spare` covers the batch that's out.

Measured (ADR0015): screen access lasts 30 days. Clones copy the approval date, so all clones should hit the prompt on the same day (A20). The golden image needs a rebuild at least monthly, and a screen-prompt check, not built yet, has to mask those episodes instead of scoring them 0. A sudden fleet-wide rise in `m` is the alarm.

## Email

Nothing to scale. Since ADR0025, fund_update's emails are `.txt` files in the instance folder, and setup uploads them with the other guest files. Each Episode gets its own copy, so there's no inbox, no account and no key to share across slots.

## Cost: owned Mac minis vs EC2 Mac

AWS facts, from the [EC2 Mac docs](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-mac-instances.html) and [FAQ](https://aws.amazon.com/ec2/instance-types/mac/faqs/):

- Mac instances are bare metal on Dedicated Hosts, one instance per host.
- A host has a 24-hour minimum allocation. After that it bills per second.
- On-Demand only, or Savings Plans. No Spot.
- A launch takes about 6–20 min.
- `mac-m4.metal` has 24 GiB, enough for two 8 GB guests. `mac2.metal` (M1) has 16 GiB, which by Lume's guidance fits one.

The 24-hour minimum mirrors macOS licence §3A(ii), and leasing there covers only CI use (A6).

```
EC2 cost for a D-hour run   = hosts * r_ec2 * max(D, 24)
owned cost per hour         = hosts * (P_mini / L_hours + p_power + p_ops)
cost per scored episode     = fleet cost per hour / scored per hour
```

**Example (estimate).**
- `r_ec2` = $1.23/h for `mac-m4.metal`. Source: [instances.vantage.sh](https://instances.vantage.sh/aws/ec2/mac-m4.metal), 2026-12-15, a third-party listing not checked against AWS pricing, with no region given.
- 50 hosts × 24 h × $1.23 ≈ $1,476 minimum for one day of 100 slots.
- Per episode, with the measured two-slot throughput: $1.23 per host-hour / 43 episodes per host-hour ≈ $0.03 at the `t_ep` p50, and $1.23 / 5.6 ≈ $0.22 at the 1200 s deadline. Model calls cost more: $0.47 for the one OpenEnv `invoice` run, and $0.87 per `invoice_hard` agent run against $1.23 / 16.3 ≈ $0.08 of host (results/analysis.md), so host cost is under a tenth of the total.
- We left `P_mini` unfilled: Apple's store page didn't show prices to our fetch.

Owned Macs suit steady daily training. EC2 suits bursts of 24 h or more. Both need A6 settled first.
