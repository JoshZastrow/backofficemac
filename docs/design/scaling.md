# Scaling to 100+ concurrent rollouts

A design, not a load test (trd.md §6). Inputs are named variables that WP-3d fills from `events.jsonl`. See ADR0021 and assumptions A4–A6, A15, A17, A18.

## Hard limits

- **Apple Silicon only.** macOS guests need Apple's Virtualization framework.
- **Two macOS VMs per host.** macOS licence §2B(iii) sets the limit. Lume's docs say Virtualization enforces it, and `POST /vms/{name}/run` returns 409 at the limit. Only running VMs count. A stopped clone is just disk (we believe this; spike risk 6 asks).
- **Permitted use.** The same clause allows VMs only for development, testing, macOS Server or personal use. It bars service-bureau use. Before anyone sells hosted capacity, legal has to confirm RL training fits (A6).
- **Host ≥ guest.** Hosts need macOS 26+ (ADR0004).
- **Memory.** Lume's docs want a 16 GB host per 8 GB guest. Two slots at our default need about 24 GB (estimate, A18).

## Shape

```
harness ──WS──▶ router ──▶ host k: slot 0 = OpenEnv server :8000 + VM + inbox 0
                                   slot 1 = OpenEnv server :8001 + VM + inbox 1
```

- **Slot.** A slot is one OpenEnv server, one VM at a time, and one email inbox. That's how `env.py` works today (`SUPPORTS_CONCURRENT_SESSIONS = False`).
- **Host.** A host runs two slots, both cloned from one local golden image.
- **Router.** A small scheduler that keeps a table of slots: `host:port` and `idle`, `busy` or `draining`. A harness asks for a session, gets one idle slot's WebSocket URL, and talks OpenEnv to it directly. It can also queue `(task, seed)` jobs (contract review).
- **Not fleet-ready.** `bom serve` binds `127.0.0.1` with no auth (out of scope, trd.md §6). A fleet needs a private network or a per-slot token.

## Formulas

| Name | Meaning | Value |
|---|---|---|
| `C` | target concurrent rollouts | 100 (brief) |
| `t_boot` | clone + boot + first frame (s) | 57 measured (p50 `provision_s` 28.1 + `setup_s` 29.1, one VM; boot is 56 s when two boot together) |
| `t_ep` | agent time per episode (s) | 77.5 p50, 111.6 p95 measured (3 Claude Code runs on invoice 0); at most `deadline_s` = 1200 |
| `t_down` | export, grade, delete (s) | 12 measured (`collect_s` 4.5 + teardown 7.5, p50) |
| `m` | mask rate | 0 of 19 measured |
| `H_spare` | spare hosts for loss and image rollouts | a choice |

```
hosts            = ceil(C / 2) + H_spare
episodes/slot/h  = 3600 / (t_boot + t_ep + t_down)
scored/h (fleet) = 2 * hosts * episodes/slot/h * (1 - m)
```

Measured values come from `results/2026-12-15-invoice/run.json` and `docs/design/spike.md` (WP-3d). With them, `episodes/slot/h` = 3600 / (57 + 78 + 12) ≈ 24 for one slot alone. Two slots on one host gave 1.35× one slot, not 2×, because boots contend (2 oracle Episodes in 105 s).

**Example (estimates written before the measurements).**
- For `C` = 100: `hosts = ceil(100/2)` = 50 before spares. That's exact arithmetic.
- Inputs:
  - `t_boot` ≈ 60 s. Estimate from ADR0001's "a VM takes a minute to boot" and ADR0016's three clones in about 3 min.
  - `t_ep` = 1200 s, the deadline cap, so this is the worst case.
  - `t_down` = 0, unknown.
- Result: 3600 / 1260 ≈ 2.9 episodes per slot per hour, or about 286 per hour across 100 slots at `m` = 0. Real episodes end earlier, so this is a floor.
- The screenshot is a 1024x768 PNG, measured at about 320 KB with Numbers open and about 1 MB showing the desktop.

## Golden image distribution

1. Build `bom-golden` once on a build Mac, with a person to click Allow and Continue (ADR0015, ADR0017). See ADR0026, "Apps are seeded once, by hand, into the golden image": a person per image build, the app version taken from the build Mac, and screen access that expires fleet-wide 30 days after the build (2027-01-14 for today's image).
2. Run `uv run pytest -m vm` against it (ADR0005).
3. Push it to a private OCI registry: `lume push bom-golden bom-golden:<date> --registry <reg> --organization <org>`.
4. Each host runs `lume pull bom-golden:<date> bom-golden` before it takes work.
5. Record the image tag in `reward.json` next to the digest, so a score names its software. Not built yet.

We haven't checked whether copying a golden image that contains the customer's Numbers to other hosts they own is licensed (A8).

## Clones and the warm pool

Every episode clones the stopped golden VM and deletes the clone afterwards (ADR0003). Lume's docs ask for about 50 GB free per macOS guest. We believe clones are APFS copy-on-write, so the real cost per clone should be much less, but nobody has measured it.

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

Unverified risk (ADR0015): macOS may ask for screen access again about monthly. Clones copy the approval date, so all clones would hit it on the same day. If so, the golden image needs a monthly rebuild, and the screen-prompt check (status.md) has to mask those episodes instead of scoring them 0. A sudden fleet-wide rise in `m` is the alarm.

## Email: one inbox per slot

`environment.toml` takes one `[mail] inbox` per server, so 100 slots means 100 AgentMail inboxes. There's a gap, though: ADR0002 adds the inbox to Mail **in the golden VM**, so every clone of one golden image reads the same inbox. Options, none built:

- **(a)** Add the slot's account to Mail during setup, through the control plane. Not checked whether that can be scripted.
- **(b)** Build one golden variant per slot index. That fails across hosts: every host's slot 0 would share an inbox.
- **(c)** Drop email for files in Preview (contract review).

The choice of (a) or (c) waits on spike risk 4.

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
- We left `P_mini` unfilled: Apple's store page didn't show prices to our fetch.

Owned Macs suit steady daily training. EC2 suits bursts of 24 h or more. Both need A6 settled first.
