# ADR index

| ADR | Title | Status | Revisit when |
|---|---|---|---|
| [0001](0001-design-principles.md) | Simple Unix rules for the code | Complete | a rule blocks a fix to verification or cleanup |
| [0002](0002-two-numbers-tasks.md) | Two tasks that end in one Numbers table | Complete; email superseded by 0025 | a task needs an app other than Numbers |
| [0003](0003-local-macos-vms.md) | Local macOS VMs, one golden VM, one clone per episode | Complete | cloud Macs drop the 24 h minimum |
| [0004](0004-macos-26-base.md) | The base image is macOS 26 | Complete | a macOS 27 base image ships |
| [0005](0005-image-helper.md) | Talk to whatever helper the base image ships | Complete | the base image changes its guest service |
| [0006](0006-two-planes.md) | Two planes, pixels for the agent and a side channel for grading | Complete | a task needs the agent to have a shell |
| [0007](0007-final-state-grading.md) | Grade the final table, with partial credit | Complete | a task's process matters, not just its end |
| [0008](0008-masked-is-not-zero.md) | Masked is not zero | Complete | the mask rate climbs on a host or image |
| [0009](0009-openenv-interface.md) | OpenEnv interface with computer-use tool names | Complete | a customer's stack can't speak OpenEnv (A3) |
| [0010](0010-episode-is-a-folder.md) | An episode is a folder; its state is a fold over its log | Complete | the log misses state a reader needs |
| [0011](0011-bom-mcp-for-agents.md) | Coding agents connect through bom mcp | WIP | OpenEnv's `/mcp` works with MCP clients |
| [0012](0012-one-product-for-customers.md) | Customers see one product | WIP | the `backofficemac` VM account is built |
| [0013](0013-token-through-setup-share.md) | Each VM gets its own token, via a shared folder | Complete | cua-spacesd changes its token lookup |
| [0014](0014-foreground-pointer-delivery.md) | Clicks use foreground delivery | WIP | a click is refused again, as in UAT 2 |
| [0015](0015-screen-access-approved-in-golden.md) | A person approves screen access once, in the golden VM | Complete | macOS changes the 30-day approval |
| [0016](0016-vm-tests-opt-in.md) | Mock tests always, real-VM tests on request | Complete | CI gets a Mac with Lume |
| [0017](0017-numbers-copied-from-host.md) | Numbers is copied into the golden VM from the customer's Mac | Complete | the App Store works in a VM, or A8 is checked |
| [0018](0018-agentmail-seeding.md) | The slot inbox mails itself the fund emails | WIP; superseded by 0025 | never (history) |
| [0019](0019-added-and-duplicate-rows.md) | Added and duplicate rows cost reward | Complete | a task needs added rows |
| [0020](0020-customer-docs.md) | Two manual pages: connecting an agent, reading its records | Complete | the tools or the episode record change |
| [0021](0021-scaling-plan.md) | Scale by hosts, two slots each, behind a small router | Complete | boot time nears agent time, or the two-VM limit lifts |
| [0022](0022-core-cap-counts-the-environment.md) | The 800-line cap counts the environment, not its front ends | Complete | a front end holds environment logic |
| [0023](0023-fund-update-flag-weight.md) | In fund_update, a blank flag is an answer | Complete | the flag rule or threshold changes |
| [0024](0024-evidence-made-by-code.md) | Evidence is made by code and checked by tests | Complete | a result needs a number no test recomputes |
| [0025](0025-task-emails-without-a-credential.md) | fund_update's emails are files in the VM | Complete | Mail runs without a typed password |
| [0026](0026-apps-seeded-only-in-the-golden-image.md) | Apps are seeded once, by hand, into the golden image | Complete | before 2027-01-14 (screen access expires) |
| [0027](0027-judge-reading-limit.md) | The self-grader reads the whole repo | Complete | the judge's input passes 250,000 tokens (raised from 200,000 on 2026-12-16) |
| [0028](0028-sweep-takes-episodes-past-their-deadline.md) | The sweep takes the VM of an Episode past its deadline | Complete | VMs still leak after the SIGTERM fix |
| [0029](0029-numbers-contacts-answered-in-golden.md) | The golden VM answers Numbers' Contacts prompt | Complete | a new app or document type raises another prompt |
| [0030](0030-recursive-judge.md) | A recursive judge searches the input instead of reading all of it | WIP | default for `bom evaluate self` since 2026-12-16; revisit if a trajectory score is wanted |
| [0032](0032-customer-harness-fit.md) | The environment takes the customer's computer-use actions as they are | WIP | a customer names its policy's action format, or the guest driver gains key down/up |

What the build reused, modified or built: [0002-implementation-spec.md](../specs/0002-implementation-spec.md#reused-modified-or-built).
| [0033](0033-harder-material-not-longer-tasks.md) | The harder variant gets harder material, not a longer task | WIP | agents saturate invoice_hard too, or a customer supplies its own documents |

## Open work

Each open item that a record accepts, with its plan. Owner: the environment engineer (one person) unless named.
Sizes are working days.

| Item | From | Steps | Size |
|---|---|---|---|
| Agent runs on `invoice_hard`, k = 3 per seed, and one red-team run | ADR0033, `results/expected.md` | Run `results/rollout.py` on two slots; commit with `rollout.py commit`; report pass@k and `failed_why` | 0.5, about $10 of model calls (needs approval) |
| A dedicated `backofficemac` VM account | ADR0003, ADR0012 | Add the account in the golden build; log in to it in setup; rebuild the golden; rerun the VM tests | 1 |
| Screen-prompt check that masks instead of scoring 0 | ADR0026, A20 | Detect the screen-recording prompt in the first screenshot; mask with reason `screen prompt`; a test with a recorded frame | 0.5 |
| Foreground delivery: retry a refused click once | ADR0014 | On "not the app in front", activate the app and resend once; log it; count it in `tool_error` | 0.5 |
| `bom mcp` through OpenEnv's `/mcp` | ADR0011 | When OpenEnv's `/mcp` serves stdio clients, point the MCP config at it and delete `mcp.py` | 0.5, waits on OpenEnv |
| A customer's own policy run end to end | ADR0032, A2, A3 | The scripted PyAutoGUI rows ran on a real VM (2026-12-16); next, a customer's policy through the same recipe | 0.5, needs a customer |
| Router, warm pool, registry, per-slot auth | ADR0021, 0005-scaling.md | Build the slot table and session hand-out; push and pull the golden by tag; a token per slot | 5 |
