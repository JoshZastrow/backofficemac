# ADR index

| ADR | Title | Status | Revisit when | Evidence |
|---|---|---|---|---|
| [0001](0001-design-principles.md) | Simple Unix rules for the code | Complete | a rule blocks a fix to verification or cleanup | `tests/test_boundaries.py` (core at most 800 lines; the environment never imports the rubrics) |
| [0002](0002-two-numbers-tasks.md) | Two tasks that end in one Numbers table | Complete; email superseded by 0025 | a task needs an app other than Numbers | `test_graders.py::test_oracle_is_success`; `results/2026-12-15-invoice/`, `results/2026-12-15-agent-sweep/` |
| [0003](0003-local-macos-vms.md) | Local macOS VMs, one golden VM, one clone per episode | Complete | cloud Macs drop the 24 h minimum | `tests/test_vm.py` on a real clone; `specs/0007-spike.md` measurements; every Episode in `results/` |
| [0004](0004-macos-26-base.md) | The base image is macOS 26 | Complete | a macOS 27 base image ships | every Episode since 2026-12-15 names golden build 2 on macOS 26 (`build` in each `run.json` `versions`) |
| [0005](0005-image-helper.md) | Talk to whatever helper the base image ships | Complete | the base image changes its guest service | `specs/0007-spike.md`; `tests/test_sandbox.py` |
| [0006](0006-two-planes.md) | Two planes, pixels for the agent and a side channel for grading | Complete | a task needs the agent to have a shell | `test_contract.py::test_answer_stays_on_the_host`; `test_results.py::test_results_hold_no_answer_key_and_no_raw_client_stream` |
| [0007](0007-final-state-grading.md) | Grade the final table, with partial credit | Complete | a task's process matters, not just its end | `tests/test_graders.py` (oracle 1, noop 0, over-edit, reformatted); `test_env.py::test_partial_fixes_some_rows_and_scores_between_zero_and_one` |
| [0008](0008-masked-is-not-zero.md) | Masked is not zero | Complete | the mask rate climbs on a host or image | `test_env.py::test_masked_on_a_provision_exception`, `test_close_masks_a_running_episode_and_deletes_its_vm_once`; `test_mcp.py::test_a_disconnect_mid_task_masks_the_episode_and_frees_the_vm` |
| [0009](0009-openenv-interface.md) | OpenEnv interface with computer-use tool names | Complete | a customer's stack can't speak OpenEnv (A3) | `tests/test_server.py`; `test_env.py::test_toolset_calls_pass_straight_through`; `results/2026-12-16-openenv-client/` |
| [0010](0010-episode-is-a-folder.md) | An episode is a folder; its state is a fold over its log | Complete | the log misses state a reader needs | `tests/test_episode.py` (`test_lines_and_fold`, the `refuses_*` tests); `test_results.py` re-judges every committed Episode |
| [0011](0011-bom-mcp-for-agents.md) | Coding agents connect through bom mcp | WIP | OpenEnv's `/mcp` works with MCP clients | `tests/test_mcp.py`; `test_uat.py::test_claude_code_without_a_shell_plays_a_task`; `results/2026-12-15-agent-sweep/` |
| [0012](0012-one-product-for-customers.md) | Customers see one product | WIP | the `backofficemac` VM account is built | none yet: the account is not built (open work) |
| [0013](0013-token-through-setup-share.md) | Each VM gets its own token, via a shared folder | Complete | cua-spacesd changes its token lookup | `test_sandbox.py::test_two_vms_get_different_tokens` |
| [0014](0014-foreground-pointer-delivery.md) | Clicks use foreground delivery | WIP | a click is refused again, as in UAT 2 | `test_sandbox.py::test_pointer_methods_send_one_foreground_pointer_request`; UAT 2 in `results/analysis.md` |
| [0015](0015-screen-access-approved-in-golden.md) | A person approves screen access once, in the golden VM | Complete | macOS changes the 30-day approval | `test_vm.py::test_screenshot_is_a_1024x768_png`; the 30-day expiry measured (`specs/0005-scaling.md`) |
| [0016](0016-vm-tests-opt-in.md) | Mock tests always, real-VM tests on request | Complete | CI gets a Mac with Lume | `tests/test_vm.py` runs only with `-m vm`; `uv run pytest` deselects it |
| [0017](0017-numbers-copied-from-host.md) | Numbers is copied into the golden VM from the customer's Mac | Complete | the App Store works in a VM, or A8 is checked | `test_vm.py::test_tool_calls_through_the_server_edit_the_vm_and_the_grader_pays`; every oracle Episode in `results/` |
| [0018](0018-agentmail-seeding.md) | The slot inbox mails itself the fund emails | WIP; superseded by 0025 | never (history) | none (superseded by 0025) |
| [0019](0019-added-and-duplicate-rows.md) | Added and duplicate rows cost reward | Complete | a task needs added rows | `test_graders.py::test_added_row_costs_reward`, `test_duplicate_key_costs_reward` |
| [0020](0020-customer-docs.md) | Two manual pages: connecting an agent, reading its records | Complete | the tools or the episode record change | `tests/test_docs.py` runs the manual's code as printed; `tests/test_server.py` |
| [0021](0021-scaling-plan.md) | Scale by hosts, two slots each, behind a small router | Complete | boot time nears agent time, or the two-VM limit lifts | `specs/0005-scaling.md`; `results/2026-12-16-invoice-hard/run.json` `concurrency` and `host-samples.csv` |
| [0022](0022-core-cap-counts-the-environment.md) | The 800-line cap counts the environment, not its front ends | Complete | a front end holds environment logic | `test_boundaries.py::test_core_is_at_most_800_lines` |
| [0023](0023-fund-update-flag-weight.md) | In fund_update, a blank flag is an answer | Complete | the flag rule or threshold changes | `test_graders.py::test_fund_update_blank_flags_cost_their_share` |
| [0024](0024-evidence-made-by-code.md) | Evidence is made by code and checked by tests | Complete | a result needs a number no test recomputes | `tests/test_results.py`; `results/expected.md` |
| [0025](0025-task-emails-without-a-credential.md) | fund_update's emails are files in the VM | Complete | Mail runs without a typed password | `test_graders.py::test_fund_update_emails_are_text_files_with_the_correction_last`; `results/2026-12-15-fund-update-partial/` |
| [0026](0026-apps-seeded-only-in-the-golden-image.md) | Apps are seeded once, by hand, into the golden image | Complete | before 2027-01-14 (screen access expires) | `tests/test_install.py`; `test_vm.py::test_golden_has_answered_numbers_contacts_prompt` |
| [0027](0027-judge-reading-limit.md) | The self-grader reads the whole repo | Complete | the judge's input passes 250,000 tokens (raised from 200,000 on 2026-12-16) | `test_rubrics.py::test_the_judge_reads_the_whole_repo_and_marks_cut_files`; `results/2026-12-15-judge-comparison/` |
| [0028](0028-sweep-takes-episodes-past-their-deadline.md) | The sweep takes the VM of an Episode past its deadline | Complete | VMs still leak after the SIGTERM fix | `test_env.py::test_sweep_keeps_base_golden_and_live_episodes` |
| [0029](0029-numbers-contacts-answered-in-golden.md) | The golden VM answers Numbers' Contacts prompt | Complete | a new app or document type raises another prompt | `tests/test_install.py`; `test_vm.py::test_golden_has_answered_numbers_contacts_prompt`; `results/2026-12-15-agent-sweep/` |
| [0030](0030-recursive-judge.md) | A recursive judge searches the input instead of reading all of it | WIP | default for `bom evaluate self` since 2026-12-16; revisit if a trajectory score is wanted | `tests/test_recursive.py`; `results/2026-12-15-judge-comparison/` |
| 0031 | Number reserved, never used: no decision was recorded under it | | | |
| [0032](0032-customer-harness-fit.md) | The environment takes the customer's computer-use actions as they are | WIP | a customer names its policy's action format, or the guest driver gains key down/up | `tests/test_docs.py`; `results/2026-12-16-openenv-client/`, `results/2026-12-16-pyautogui-rows/` |

What the build reused, modified or built: [0002-implementation-spec.md](../specs/0002-implementation-spec.md#reused-modified-or-built).
| [0033](0033-harder-material-not-longer-tasks.md) | The harder variant gets harder material, not a longer task | WIP | agents saturate invoice_hard too, or a customer supplies its own documents | `tests/test_invoice_hard.py`; `results/2026-12-16-invoice-hard/` |

## Open work

Each open item that a record accepts, with its plan. Owner: the environment engineer (one person) unless named.
Sizes are working days.

| Item | From | Steps | Size |
|---|---|---|---|---|
| `invoice_hard` reward set by the step limit, not the reading | ADR0033 (revisited), `results/analysis.md` (invoice-hard-agents) | Done: `invoice_hard` gets 200 steps and `wait` is not a step. Next: pre-register, run k = 3 on seeds 0–2 with these limits | 0.5, about $10 of model calls (not approved yet) |
| A dedicated `backofficemac` VM account | ADR0003, ADR0012 | Add the account in the golden build; log in to it in setup; rebuild the golden; rerun the VM tests | 1 |
| Screen-prompt check that masks instead of scoring 0 | ADR0026, A20 | Detect the screen-recording prompt in the first screenshot; mask with reason `screen prompt`; a test with a recorded frame | 0.5 |
| Foreground delivery: retry a refused click once | ADR0014; 15 refusals in `results/2026-12-16-invoice-hard-agents/` | On "not the app in front", activate the app and resend once; log it; count it in `tool_error` | 0.5 |
| `bom mcp` through OpenEnv's `/mcp` | ADR0011 | When OpenEnv's `/mcp` serves stdio clients, point the MCP config at it and delete `mcp.py` | 0.5, waits on OpenEnv |
| A customer's own policy run end to end | ADR0032, A2, A3 | The scripted PyAutoGUI rows ran on a real VM (2026-12-16); next, a customer's policy through the same recipe | 0.5, needs a customer |
| Router, warm pool, registry, per-slot auth | ADR0021, 0005-scaling.md | Build the slot table and session hand-out; push and pull the golden by tag; a token per slot | 5 |
