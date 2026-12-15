# Back Office Mac — computer-use contract review

14 December 2026 · Reviewed commit `7f68a4a` and installed OpenEnv 1.0.0 · Design recommendation, no runtime changes

**Keep the GUI vocabulary. Simplify what a customer has to understand.** A customer should be able to run an episode with one session, one step method and one terminal result. A task author should write a generator and a scorer. The VM driver, file layout, grader internals and log format can all change independently of customer code.

The brief asks for two original tasks, meaningful variation in at least one, credible partial rewards, an analyzed agent rollout and a plan for 100+ concurrent rollouts. It leaves the protocol open. OpenEnv, MCP, AgentMail, event sourcing, a particular number of seeds and the 800-line test are local choices. The first constraint I'd relax is the line cap if it discourages fixing verification or cleanup.

## What the evidence supports

The sources cover different layers. A model API describes the outputs a harness must interpret. A benchmark describes how to run and score work. A training framework describes what reaches the learner. None of these alone specifies a frontier lab's private training stack.

| Primary source | Public contract | Consequence here |
|---|---|---|
| [MacArena §3 and Table 2](https://arxiv.org/pdf/2606.06560) | Per-episode Mac VM copy, instruction, initialization, evaluator, pixels with optional accessibility data, GUI actions, terminal signal or cap, final-state score. | Closest comparator. Keep disposable clones and final-state grading. Pixels suffice for this prototype. |
| [OSWorld task format](https://timothyxxx.github.io/OSWorld/user_guides/task_example_explanation.html) and [paper, Tables 2 and 8](https://arxiv.org/abs/2404.07972) | Configured setup, retrieval of actual and expected state, metrics. Supports different action representations including PyAutoGUI. | Keep collection separate from comparison. Two tasks do not justify a registry of getter and metric plugins. |
| [WebArena §§2–3 and agent prompts](https://arxiv.org/pdf/2307.13854) | Browser-specific actions, explicit stop, validators for answers or resulting site state. | Score equivalent results equally. Do not require a prescribed path through menus. Browser element IDs would change the observation space. |
| [Cua Bench](https://cua.ai/docs/cua-bench) | Task variants, setup, oracle, evaluation, sessions and trajectories. | Your instance is their variant. Your oracle writes the answer directly, so call it a grader fixture. Adding a second runner would duplicate OpenEnv. |
| [OpenEnv training](https://huggingface.co/docs/openenv/guides/training) and [simulation modes](https://huggingface.co/docs/openenv/main/guides/simulation-vs-production) | Environment supplies observations, actions and reward. Training code can own generation, tokens and log probabilities. Direct tool serving has different lifecycle semantics. | Document one supported training path over a persistent WebSocket. Keep model credentials, context management and optimization outside the VM service. |
| [Claude computer use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) | The 20260801 toolset has 17 named members. A client can withhold members. Coordinates reference the returned screenshot. | All nine current GUI names are conventional for Claude. Matching names alone does not implement optional modifiers, repeated keys or omitted coordinates. |
| [OpenAI computer use](https://developers.openai.com/api/docs/guides/tools-computer-use) and [CUA research](https://openai.com/index/computer-using-agent/) | One computer call can contain multiple ordered actions followed by a screenshot. The original CUA learned from visual interaction with mouse and keyboard. | Count model turns, executed actions and observations separately. A one-tool interface can still describe many gestures. |
| [OpenCUA-32B](https://huggingface.co/xlangai/OpenCUA-32B) and [AgentNet](https://huggingface.co/datasets/xlangai/AgentNet) | PyAutoGUI-style predictions and demonstrations aligned to screen states and actions. | A harness can translate supported calls into typed actions. Preserve the actual pre-action frame. No need to execute generated Python. |
| [ComputerRL](https://arxiv.org/abs/2508.14040) | Online RL with deliberately combined API and GUI access. | A hybrid policy is a legitimate separate experiment. Its scores answer a different question from a GUI-only evaluation. |

[Anthropic's Vercept announcement](https://www.anthropic.com/news/acquires-vercept) establishes a connection to computer-use research. I found no public Vercept training schema to treat as a customer requirement. The Claude API above is public integration evidence only.

## Proposed customer contract

Use the existing OpenEnv session. This is a semantic sketch, not a proposed second wire protocol.

| Operation | Observable behavior |
|---|---|
| `reset(task, seed)` | Provision and initialize a fresh clone. Return episode ID, instruction and first PNG. Publish actual pixel dimensions. The first observation costs zero actions. |
| `step(action)` | Accept one supported input or observation request. Return the resulting PNG or a recoverable error. Charge one attempted step, including invalid actions, to bound retries. |
| `step(submit)` | Read the saved result, grade once, release the clone and return a terminal result. The harness may map a model's final response to this action. |
| Limit reached | Grade the current saved state on the last allowed action. Return the terminal observation immediately. Preserve the reason so trainers can distinguish truncation from voluntary completion. |
| `state` / close | Expose episode ID and step count. Closing an unfinished session abandons it without a training reward and releases its clone. Repeated cleanup is safe. |

Use OpenEnv's existing `done`, `reward` and metadata fields. A scored outcome has a number in [0,1], a reason and diagnostic checks. A host failure has no usable reward and an explicit exclusion reason, or a documented typed exception the harness discards. Never coerce it to zero. Keep detailed checks on the trainer side. Avoid revealing answer keys through a subsequent prompt on the same seed.

**One example.** Reset returns the desktop. The model double-clicks Ledger.numbers, waits for Numbers, edits a cell, saves and finishes. The harness translates finish to submit. The environment checks the saved workbook and source PDFs. If the policy instead uses Finder's Open shortcut and paste, the same saved result earns the same reward. A customer never has to read an episode folder to get that reward.

## C5 first — what to do with nine tools

Bash is an interpreter with an enormous action space. Counting tool names ignores sequencing, loops, file access and every installed executable. The analogous small interface here is `step(action)`. The real decision is which capabilities that action grants. Direct shell access would let the policy process source files and write the ledger without visually operating Numbers. The brief allows design discretion. If the objective is native GUI competence, preserve that constraint. Merely withholding a shell tool does not prevent opening Terminal through the desktop. State that limitation or restrict the guest if the claim must be enforced.

The current nine GUI tools already reduce to **five input methods** in [sandbox.py](../../../src/backofficemac/sandbox.py), plus observation and timing. `submit` is a tenth registered name and belongs to episode control.

| Internal operation | Current surface | Decision |
|---|---|---|
| `click(x, y, button, count)` | left_click, double_click, right_click | Keep all three mappings. Double-click must be atomic across model latency. Right-click is cheap and opens context menus. Only support combinations the driver implements. |
| `drag(start, end)` | left_click_drag | Keep the existing path for range selection and window movement. First optional cut for a reduced experiment. |
| `scroll(x, y, dy)` | scroll | Keep vertical scroll for documents. Remove left/right from the schema now. They move the cursor but never scroll. Require a positive bounded amount in the external schema. |
| `type(text)` | type | Keep literal text distinct from shortcuts. Verify punctuation and multiline paste in Numbers. |
| `key(keys)` | key | Keep native shortcuts and navigation. Map provider-specific Command names once. |
| `observe(delay=0)` | screenshot, wait | Reuse one capture path. Bound wait by remaining time. A fresh frame after app launch can matter even with automatic screenshots. |
| Finish | submit | Retain on the training wire. Translate a provider's completion in the harness. Remove provider-specific finishing language from business instructions if serving multiple harnesses. |

**Do now:** keep the existing typed FastMCP functions if Claude is the demo client. They already delegate to shared methods. Translate unsupported arguments explicitly or return a clear error. The updated spec reports 1024×768 from a measured run. Expose the actual PNG dimensions on reset so other images can differ. Test a click on a known target at the edges of the screen.

**Only if starting fresh:** expose click, drag, scroll, type, key, observe and submit as seven typed calls for a generic client. Avoid a single function with a dozen optional arguments and invalid combinations. Do not maintain both public sets. Do not add a scripting language, action batches, zoom, accessibility trees or spreadsheet-specific tools until the chosen harness requires them.

If a model emits a batch, a harness can step sequentially, stop on error or termination, and return only the last frame to the model. This preserves order but incurs intermediate captures and may change timing. Measure it before optimizing. Never silently skip an unsupported gesture.

## The other five contracts

| Contract | Keep | Cut or rename |
|---|---|---|
| **C1 · [Instance](../../../src/backofficemac/tasks/__init__.py)** | Seeded folder, human-readable instruction, guest inputs, private expected output, content digest. | Keep “instance.” Rename `guest/` to `inputs/` only if touching the format, since CSV becomes Numbers. Remove redundant `initial` and top-level `key` from answer JSON after migrating tests to read the source CSV and task key. Keep invoice error annotations. Keep meta.json while standalone generation exists. |
| **C2 · [Task](../../../src/backofficemac/tasks)** | Two Python modules with output path, protected paths, generator and grader. | One source for task identity. Drop `NAME` if using registry keys. Rename the registry wrapper `make_instance` and local `make` to `generate`. Resolve the module once instead of injecting both a registry and a separate generator lookup. Put shared tool and termination docs in one place. No base class. |
| **C3 · [Grading](../../../src/backofficemac/grading.py)** | Check, Grade, collected evidence, integrity gates and task-specific scoring. | Inline the one-field Baseline as `protected_hashes`. Rename Submission to Evidence, `judge` to `grade_episode`, task `grade` to `score_rows`. Derive success/partial/fail from reward. Keep independent failure reasons. Read the answer once outside the scorer so row scoring is actually pure. |
| **C4 · [Sandbox](../../../src/backofficemac/sandbox.py)** | One VM owner, one clone per attempt, private setup/collection and public input. Keep the folder fake. | Replace `stop(keep=...)` with unambiguous shutdown for image construction and destroy for ephemeral clones. Remove unused CPU/memory knobs. Move lifecycle policy out of log parsing. Avoid a provider abstraction until a second driver exists. |
| **C6 · [Episode](../../../src/backofficemac/episode.py)** | One directory, JSONL, PNG references, exported CSV, terminal reward and digest. | Use ordinary in-memory session counters and append-only logs for analysis. Record reset with frame 0, then one action/result pair per line and a terminal record. Keep separate call/result events only if diagnosing in-flight crashes is worth it. Retain the fold as an offline validator if useful. |

The last recommendation revises an explicit repository rule. If retaining event sourcing, cache the fold incrementally and compare it against replay in tests. Today each append reparses the file, each step folds it again and each screenshot enumerates prior PNGs. This is quadratic work, though probably small beside VM and model latency at 100 steps. The stronger reason to simplify is that replaying JSONL cannot restore a live Mac.

### A smaller task implementation

Both tasks end in one saved Numbers table. Own the CSV-to-Numbers conversion in one shared helper for the declared output instead of implicitly converting every CSV in the input tree. Keep setup and collection shared until an actual task needs a second output type. Final grading can be expressed as `score_rows(answer, rows) -> Grade` after common integrity checks. The host should keep the original inputs and observed hashes so a reviewer can reproduce an integrity verdict offline.

**Largest scope cut:** replace the remote inbox with a local folder of dated fund notices plus one explicit correction, opened in Preview. This reuses the invoice pipeline and removes mail credentials, delivery latency, synchronization and cross-episode mailbox state. Preserve the distinct reasoning task by requiring the latest valid update, a threshold decision and unchanged prior values. The cost is reduced app diversity and loss of Mail navigation. If Mail is the point, retain it and prove per-episode isolation and delivery before reset returns. A cloned Mac alone cannot reset an external mailbox.

## Evidence from this checkout

All 94 existing tests passed. Additional probes used the real generators and graders, the test folder sandbox, and an in-process FastAPI WebSocket client. No real Lume VM, Mail account, Numbers UI or model was exercised. The table describes observed behavior before any fixes.

| Probe | Observation | Regression requirement |
|---|---|---|
| Seeds 0–9, prepend an incorrect row with the same ID as the first correct row to otherwise exact answers | Both tasks paid 1.0 on 10/10 each. The last row wins in `by_key`. | Validate uniqueness after normalization, before indexing. Reject conflicting duplicates in either order. |
| Same seeds, prepend a populated row with blank ID | Both paid 1.0 on 10/10 each. | Ignore completely empty padding only. Reject populated rows missing an ID. |
| Same seeds, prepend a new ID | Invoice paid 1.0 on 10/10. Fund rejected all ten. | Explicitly forbid invented ledger entries in the instruction and penalize them. Preserve valid reordering and formatting variants. |
| Fund seeds 0–999, supply exact Q3 values but leave all flags blank | Mean reward 0.8007. Full reward on 93 seeds where no review was needed. | This is a diagnostic baseline, not evidence of cheating. If threshold reasoning matters, generate both classes and report positive-flag recall or balance the flag score by class. Since addressed by ADR0023: a wrong flag beside a right Q3 now counts as wrong, and the mean is 0.6014. |
| Folder sandbox, max_steps=1, one Return key | First step returned done=false. The next request triggered max_steps. Frame 0001 existed but had no log reference. | Return the grade on the boundary step. Include the reset PNG in the trace. |
| OpenEnv 1.0.0 WebSocket reset → key → disconnect without submit | The fake VM directory survived and `live()` still returned true. | Assert clone release and an excluded terminal record after normal close, disconnect and cancellation. |

To reproduce the row probes, generate each task into a fresh directory, load `answer.json`, copy the first expected row, replace the third column with `wrong`, and set the first column to its original value, `NEW` or an empty string. Grade the modified row followed by the complete correct table. These are scorer-level tests. Add one real Numbers round trip to distinguish export quirks from scorer errors.

### Additional findings from source inspection

1. **Cleanup can target the wrong VM.** [cli.py](../../../src/backofficemac/cli.py) creates `bom-base`. The prefix sweep protects the golden image and apparently live episodes, leaving the base image eligible for deletion. An abandoned episode without an end record can survive indefinitely. Restrict deletion to owned episode clones, reserve both images, use server-generated clone IDs, and release on the connection's owning event loop. Use a bounded lease for hard crashes. Test selection with a fake inventory before running cleanup.
2. **Host errors can become negative training examples.** In [env.py](../../../src/backofficemac/env.py), `alive` catches every exception and collection catches export, download and local read errors together. Separate confirmed guest evidence from transport or host errors. A missing saved workbook is a scored failure. A host disk error is excluded. Treat unexplained VM loss separately and track its rate to detect policies that induce exclusions. An integrity mismatch is an outcome, not proof of malicious intent.
3. **The second task cannot reset through the default server.** It generates mail.json, but no default seeder is supplied. The CLI oracle writes expected rows through the privileged path. This validates grading plumbing and cannot demonstrate agent competence. Keep that policy out of training data.
4. **Timing and logs are underspecified.** The deadline is checked on entry only. A long wait or stalled client can outlive it. Bound operations, define an idle expiry and record the terminal reason even on disconnect. Keep a separate grader revision and image identifier alongside the instance digest. Identical input files alone cannot identify the software that produced a score.

## Delivery order and decision test

1. Fix duplicate and malformed rows, cleanup ownership, terminal timing and host-error classification. Test those cases without a VM.
2. Make both tasks resettable. Run no-op, correct, partial and corrupted workbooks through actual Numbers. Check source integrity and grade stability on repeated fresh clones.
3. Run one real policy over the customer WebSocket. Save the first observation, actions, errors, last visible frame, exported table and checks. Explain the first consequential error and its reward impact. Distinguish an agent error from a bad render or export.
4. Only then test tool reduction. Pair the same model, prompts, seeds and budgets across the current surface and a version without drag and right-click. Separately test merging click names if the model supports custom schemas. Report paired reward changes, full success, invalid calls, actions, model turns, elapsed time and exclusions. Inspect regressions before cutting. Tool frequency alone cannot show whether a rare action is essential.

For 100+ simultaneous rollouts, use a queue of task/seed jobs and independent Mac workers with measured VM capacity. Lease a single clone per active episode, keep inference external, upload traces by episode ID and reclaim expired leases. Capacity is the sum of usable slots across hosts. Measure clone-to-first-frame time, failures and sustained episodes per hour before estimating a fleet. The prototype needs a reliable single slot and a credible plan.
