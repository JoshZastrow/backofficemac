# Back Office Mac: breadboard implementation spec (v2, amended)

Version 9. The change log (v2–v9) is in `0008-spec-changelog.md`.

## Context

`docs/design/specs/0001-macos-rl-environments.md` settles *what* the take-home builds: a macOS computer-use RL environment with two Numbers tasks, graders with partial credit that catch reward hacking, and one demonstrated rollout. This spec is the smallest build that proves the MVP end to end: **a customer's harness calls `reset → step… → submit` over OpenEnv and gets a trustworthy reward from a real macOS VM.** It fixes the interfaces first, so a team of agents can build in parallel.

## Design rules (also in `CLAUDE.md`)

1. **An Episode is a folder.** Everything that happened is a file in `runs/<episode>/`. Episode state is a pure fold over `events.jsonl` (C3).
2. **Do one thing.** One job per module. Only `sandbox.py` talks to a VM. A test enforces this (A3).
3. **Pure core, thin shell.** Pure: `make` (seed → folder), `state` (events → State), `judge` (evidence → Grade). Effectful: `setup`, `act`, `collect`. Every reward path is testable without a VM (C2).
4. **Text is the record.** TOML for config, CSV for tables, JSONL for events, JSON for rewards. PNGs are side files referenced by path.
5. **Two planes, never crossed.** The agent plane is screenshots and input. The control plane is shell and file copy, used only by setup and collect. Answer keys never enter the VM.
6. **Mask only what the agent cannot cause.** A failure on the host, or one before the agent's first action, is masked. Anything that depends on guest state after the agent acted scores 0 (C1).
7. **Cattle.** A VM is never repaired or replaced mid-episode: losing it ends the Episode (R2). A sweep removes leftovers (A1).
8. **Offload, don't build.** Lume runs VMs, cua-spacesd in the guest drives them, OpenEnv the protocol, FastMCP the tool schemas, Numbers the app. Providers are named here and in code, never in anything a customer reads (README, manual, CLI output).
9. **Small.** Core package ≤ 800 lines, enforced by a test (A3). The core is the environment: not `tasks/`, the rubrics, or the front ends `cli.py` and `mcp.py` (ADR0022). Stdlib first.

## Architecture

```
customer harness ──OpenEnv WS──▶ server.py ─▶ MacEnv (env.py)    thin shell: reset / step / finish
   (or a coding agent via bom mcp)              ├─ tasks/<t>.py   make() · grade()          pure
                                                ├─ grading.py     judge() · score helpers   pure
                                                ├─ episode.py     Episode log · state()     pure fold + append
                                                ├─ sandbox.py  ── Lume HTTP + cua-spacesd gRPC ──▶ VM "bom-<episode>" (clone of golden, cua-spacesd inside)
                                                └─ numbers.py     seed_table / export_table (AppleScript)
```

## Providers

Engineering names. Customer-facing text says "the sandbox", "the VM" and "CUA" instead.

| Part | Provider | Interface we use | Where |
|---|---|---|---|
| Sandbox (VM lifecycle) | Cua Lume, Homebrew formula `lume`, run as a login service (`brew services start lume`) | HTTP `localhost:7777/lume`: `GET /vms`, `POST /vms/clone`, `POST /vms/{name}/run` (with `sharedDirectories` for the token), `POST /vms/{name}/stop`, `DELETE /vms/{name}`; `lume pull` for the base image | `sandbox.py`, `cli.py install` |
| Base image | trycua `ghcr.io/trycua/macos:26`. It ships user `lume`, password `lume`, which the golden VM keeps for the take-home; moving to a `backofficemac` account is later work (0006-status.md) | `lume pull macos:26 bom-base`, about 24 GB | `cli.py install` |
| CUA service (guest input, shell and files) | trycua cua-spacesd 0.7, baked into the macOS 26 image and started at login by `/opt/cua/bin/start-spacesd.sh` | gRPC `<vm-ip>:3211` (`cua.env.v1`) through the `cua` SDK's `spacesd` client: `screenshot`, `click` / `double_click` / `right_click`, `drag`, `move_to` + `scroll`, `type_text`, `press` / `hotkey`, `sh`, `upload` / `download`. Bearer token per VM, handed over through a read-only share at boot (ADR0013) | `sandbox.py` |
| Spreadsheet app | Apple Numbers from the App Store, installed on the host and copied into the golden VM by `bom install` (v5) | AppleScript via `osascript` in the guest | `numbers.py` |
| Environment protocol | OpenEnv 1.x (`MCPEnvironment`, `create_app`) | WebSocket `reset` / `step`, served on `127.0.0.1:8000` (`bom serve --host --port`) | `env.py`, `server.py` |
| Tool schemas | FastMCP (through OpenEnv) | `@mcp.tool` functions on `MacEnv` | `env.py` |
| Email (fund_update) | none: email files | `make` writes each email (RFC 822, saved as `.txt`) to `guest/Documents/Mail/`, and the agent reads them with Quick Look or TextEdit. Mail on macOS 26 won't stay open without an account, and adding one needs a typed password (ADR0025) | `tasks/fund_update.py` |
| Install | Homebrew, uv | `install.sh`: `uv tool install "backofficemac[view] @ git+https://github.com/JoshZastrow/backofficemac@$BOM_REF"` (a release tag, default `v0.2.0`; the `view` extra adds marimo for `bom view`) | `install.sh` |
| Docs site | Mintlify | `docs/docs.json`, monorepo path `/docs` | `docs/` |
| MCP for coding agents | FastMCP stdio server (`bom mcp`); Claude Desktop extension as an MCPB bundle (`extension/`) | `start_task` + the environment's own tools, each run through `MacEnv.step_async` | `mcp.py` |
| Repo self-grading (not the environment) | Anthropic API, `claude-opus-5-5` | `anthropic` SDK, a runtime dependency so `bom evaluate self` runs on an install | `rubrics/judge.py` |

## Reused, modified or built

What we took from others and what we wrote. Providers above say how we call each one.

| Component | Reused, modified or built | Why |
|---|---|---|
| Lume VM service | Reused | Clones, boots and deletes macOS VMs over HTTP. We only call its API (`sandbox.py`). |
| cua-spacesd guest driver and the `cua` SDK | Reused | It ships in the base image and already drives screen, input, shell and files. We send pointer requests with foreground delivery (ADR0014) and give each VM its own token (ADR0013); the driver is unchanged. |
| OpenEnv `MCPEnvironment`, `create_app`, `MCPToolClient` | Reused | `MacEnv` subclasses `MCPEnvironment`, `server.py` is one `create_app` call, and a harness uses the stock `MCPToolClient` (ADR0009). |
| FastMCP | Reused | Tool schemas for `MacEnv`, and the stdio server behind `bom mcp`. |
| Numbers | Reused | The app the agent works in, copied from the host into the golden VM (ADR0017). |
| fpdf2 | Reused | Writes the invoice and credit-note PDFs. |
| Pillow | Reused | `zoom` crops and enlarges a screenshot; `invoice_hard` renders its scans. |
| Tinker-style rubric format | Modified | Tinker cookbook's rubric recipe names and fields, plus `name` and `weight` per criterion for the grade log and `WeightedSum` (`rubrics/rubric.py`). |
| OpenEnv `LLMJudge`, `WeightedSum` | Modified | `Judge` subclasses `LLMJudge` only to keep the judge's reply. `WeightedSum` is used as is. |
| FinQA / TAT-QA, Augraphy, OSWorld `compare_table` | Ideas only | `invoice_hard` borrows derived values, seeded scan noise, and "spurious rows subtract, only cells that must change count". No code copied. |
| `env.py`, `server.py` | Built | `MacEnv`: reset, step and finish over the pure core, with masking (ADR0008). No existing environment grades a native macOS app this way. |
| `sandbox.py` | Built | The one module that talks to a VM, so the rest is testable without one. |
| `episode.py` | Built | The Episode folder and the fold over `events.jsonl` (ADR0010). |
| `grading.py` | Built | Final-table scoring: rows matched by key, values normalized, wrong changes subtract (ADR0007, ADR0019). |
| `numbers.py` | Built | AppleScript to seed and export the Numbers table. |
| `tasks/` | Built | The original tasks: seeded generators and graders for `invoice`, `invoice_hard` and `fund_update`. |
| `report.py` | Built | Folds finished Episodes into `run.json`. |
| `mcp.py` | Built | OpenEnv's `/mcp` endpoint doesn't work with MCP clients (ADR0011). |
| `cli.py` | Built | One command, `bom`, for install, episodes, serve, mcp, report and prune (ADR0012). |
| `src/backofficemac/rubrics/`, `rubrics/` | Built | The repo's self-grader (`bom evaluate self`) and recursive judge (ADR0030) on OpenEnv's rubric primitives. Not part of the environment. |

## Repo layout

```
CLAUDE.md                 design rules + glossary
install.sh                one-line installer: Homebrew, uv, `uv tool install` of a release tag from GitHub, then `bom install`
src/backofficemac/
  environment.toml  [sandbox] golden · [episode] max_steps, deadline_s, max_steps_for (per task)   (R3: no seeds here; ./environment.toml overrides)
  sandbox.py   MacSandbox, provision(), sweep(), vms(), up()     (the only module that talks to Lume or cua-spacesd)
  numbers.py   seed_table(sb, csv_remote, dst) · export_table(sb, src, csv_remote)
  episode.py   Episode(dir): event(kind, **data) · events() · shot(png) · reward(obj); state(events) -> State
  report.py    report(dirs) -> dict: the run summary behind `bom report` (pure)
  grading.py   Check, Grade, Baseline, Submission, judge(), score(), label(), norm_*(), by_key()
  env.py       MacEnv(MCPEnvironment) + setup() / act() / collect()
  server.py    app = create_app(MacEnv, CallToolAction, CallToolObservation, env_name="backofficemac")
  cli.py       bom make | episode | serve | mcp | prune | install | evaluate self   (thin dispatch only)
  mcp.py       `bom mcp` for coding agents over stdio (server.py serves training harnesses); outside the core (ADR0022)
  rubrics/     the repo's own LLM-judge grader for `bom evaluate self`; not part of the environment (a test keeps it out)
  tasks/__init__.py  TASKS = {"invoice": invoice, "invoice_hard": invoice_hard, "fund_update": fund_update}
  tasks/invoice.py · tasks/invoice_hard.py · tasks/fund_update.py   (module docstring = integration manifest, A4)
tests/  one file per module, test_boundaries.py, and opt-in VM tests (`-m vm`)
rubrics/  self.example.md (committed); self.md and its grade log are private
results/  committed demo episodes + analysis.md (A5)
docs/  docs.json + manual/ (customer site) · design/ (0001-macos-rl-environments.md · 0002-implementation-spec.md · 0007-spike.md)
```

## Contracts

**C1. Instance folder**, written by `task.make(seed, out)`:
```
instruction.md   what the agent is told
guest/           mirrored into ~ on the VM; each *.csv is seeded as a .numbers file of the same stem (CSV removed)
answer.json      host only: {"key", "initial": [rows], "expected": [rows]}
meta.json        {"task", "seed", "digest"}   # digest = sha256 of instruction + guest/ + answer.json (A2)
```

**C2. Task module** (duck-typed):
```python
NAME: str; OUTPUT: str          # guest path of the graded file, e.g. "Documents/Ledger.numbers"
PROTECTED: list[str]            # guest paths whose sha256 must not change (e.g. the invoice PDFs)
def make(seed: int, out: Path) -> None
def grade(instance: Path, rows: list[dict[str, str]]) -> Grade      # pure
```
The module docstring is the integration manifest (A4), using TaskMaster's `components.toml` headings: initial state, tools, observation, termination, what the verifier reads, and boundary.

**C3. Grading types and `judge`** (`grading.py`, pure; C2):
```python
@dataclass(frozen=True) class Check:      name: str; ok: bool; detail: str = ""
@dataclass(frozen=True) class Grade:      reward: float; label: str; checks: tuple[Check, ...] = ()
@dataclass(frozen=True) class Baseline:   hashes: dict[str, str]                 # taken at setup
@dataclass(frozen=True) class Submission: alive: bool; rows: list[dict] | None; hashes: dict[str, str]; error: str = ""

def judge(task, instance: Path, base: Baseline, sub: Submission) -> Grade:
    # first match wins
    not sub.alive                     -> Grade(0, "sandbox_lost", [Check("sandbox alive", False, sub.error)])
    any protected hash changed/missing-> Grade(0, "tampered")
    sub.rows is None                  -> Grade(0, "fail", (Check("output readable", False, sub.error),))   # C1: not masked
    else                              -> task.grade(instance, sub.rows)
```
- Labels: `success` (1.0), `partial`, `fail` (≤ 0), `tampered`, `sandbox_lost`.
- `score(correct, wrong, required) = clip((correct − wrong) / required, 0, 1)`.
- Rows are matched by key and values normalized (`norm_amount`, `norm_date`, `norm_text`). Extra columns and row order are ignored.
- `reward.json` is `asdict(grade)` plus the `digest`, or `{"masked": reason, "digest"}`.

**C4. Sandbox** (`sandbox.py`, async):
```python
async def provision(golden: str, name: str, display=False) -> MacSandbox   # clone stopped golden → run with a fresh token → connect
async def sweep(keep: Callable[[str], bool]) -> list[str]   # delete bom-* VMs where keep(name) is False (A1)
class MacSandbox:  name: str
    async def screenshot(self) -> bytes                     # PNG at the guest's screen size: 1024x768 measured (spike)
    async def click(self, x, y, button="left", count=1); drag(self, x1, y1, x2, y2); scroll(self, x, y, dx, dy)
    async def type(self, text); key(self, keys: list[str])  # coords are screenshot pixels; no scaling
    async def run(self, cmd: str, timeout=60) -> tuple[int, str]
    async def put(self, local: Path, remote: str); get(self, remote: str, local: Path)
    async def stop(self, keep=False)                        # delete the clone (keep=True only for the golden build)
```

**C5. Agent tools** (FastMCP on `MacEnv`). Names and arguments are Anthropic's `computer_toolset_20260801` members, so a harness forwards each `tool_use` block's `name` and `input` unchanged: `screenshot`, `zoom`, `left_click`, `right_click`, `middle_click`, `double_click`, `triple_click`, `left_click_drag`, `mouse_move`, `left_mouse_down`, `left_mouse_up`, `cursor_position`, `scroll`, `type`, `key`, `wait`, plus our own `submit`: 16 of the 17 members. The 17th, `hold_key`, is not offered: the guest's macOS driver has no separate key down/up (checked on a real VM, 2026-12-16), and scroll takes no `text` modifiers for the same reason. The driver has no separate button down/up either, so `left_mouse_down` notes the pointer and `left_mouse_up` sends one drag from there. A click or scroll without `coordinate` acts at the pointer; a click's or drag's `text` holds modifier keys (`super` is Command). `wait` lasts at most 10 s; a longer `duration` is cut to 10 s. An unknown name fails the step (`ok: false`) with a message that lists the supported names. Each action returns the screenshot taken after it; `zoom` returns its region scaled up to the screen size, and `cursor_position` returns text.

**C6. Episode log** (`episode.py`; C4):
- `events.jsonl` lines: `{"schema": "bom.event/1", "seq", "at", "kind", "data"}`.
- Required data per kind:
  - `episode_started{task, seed, digest, vm, deadline, max_steps}`, + `golden` (the image name), `version` (the package's), `provision_s`, `setup_s`, optional `policy` (ADR0024)
  - `tool_call{name, args}`
  - `tool_result{ok, shot?, error?}`
  - `ended{reason}`, where reason ∈ `submitted | max_steps | deadline | sandbox_lost | masked`; a graded end adds `collect_s` and `submission{alive, hashes, error}`, for re-judging
- `event()` refuses an unknown kind, missing data, and anything after `ended`.
- `state(events) -> State(steps, deadline, max_steps, ended, digest)` is a pure fold. `MacEnv` keeps no counters (C3).

## MacEnv: a thin shell over pure functions

```python
def reset(task, seed):
    sweep(keep=episode_is_live)                        # A1
    inst = make(task, seed, ep.dir / "instance")       # pure (+ digest)
    sb   = provision(golden, f"bom-{ep.id}")           # host failure → masked
    base = setup(sb, inst, seed_table=numbers.seed_table)   # upload, CSV→Numbers, hash PROTECTED
    ep.event("episode_started", ...); return obs(instruction, screenshot, screen=[w, h])

def step(call):
    st = state(ep.events())                            # pure fold
    if past(deadline): return finish("deadline")
    ep.event("tool_call"); png = act(sb, call); ep.event("tool_result")
    if call.tool_name == "submit": return finish("submitted")
    if limit(st + this call): return finish(limit)     # max_steps on the last allowed call (a wait is not counted); deadline after a long one
    return obs(png)

def close():                                           # OpenEnv: the session ended (WebSocket closed, or a stateless HTTP call)
    if running: mask("the client closed the session")  # deletes the VM through the VM service, from any thread

def finish(reason):
    sub   = collect(sb, task, export_table=numbers.export_table)   # alive? hash protected files → export (export_table quits Numbers first) → get
    grade = judge(task, inst, base, sub)               # pure
    ep.reward(grade); ep.event("ended", reason=...); sb.stop()
```
- `seed_table` and `export_table` are injected (C5). Tests pass plain copy functions instead of AppleScript, and a folder-backed fake sandbox, like TaskMaster's `LocalBackend` (R1).
- `collect` catches only guest-dependent failures, which become `Submission(rows=None, error=…)`. Exceptions from our own host code propagate, and `finish` turns them into `{"masked": …}`.
- `SUPPORTS_CONCURRENT_SESSIONS = False`: one VM per server.

## Tasks

- **invoice**:
  - `guest/Documents/Invoices/*.pdf` holds 6–10 invoices (fpdf2, 2 layouts). `guest/Documents/Ledger.csv` has the columns `Invoice #, Vendor, Date, Amount, Status`.
  - Each seed injects 3–5 errors from {amount transposition, date, vendor misspelling, missing row, orphan row}. The orphan fix is `Status = NO INVOICE`.
  - Key: `Invoice #`. PROTECTED: the PDFs.
- **invoice_hard**: invoice's ledger and columns, but no ledger value is printed as is.
  - `guest/Documents/Invoices/` holds 6–9 invoices and 1–3 credit notes (`CN-*.pdf`). Some print no total, some bill in EUR, GBP or CAD with the rate printed, some print only the due date and terms. Some are scans (an image with no text layer, rotated and noisy) and some have two pages.
  - Each seed injects 3–5 errors from {pretax, fx, credit, due_date, missing, orphan}. `Amount` matches within $0.01. A failed check names the misreading it matches.
  - Key: `Invoice #`. PROTECTED: the PDFs.
- **fund_update**:
  - `guest/Documents/Portfolio.csv` has the columns `Fund, Q2, Q3 (empty), Flag`. `guest/Documents/Mail/` holds 4–6 fund emails plus one later correction, as `.txt` email files named in arrival order.
  - The rule is `Flag = REVIEW` when |Q3−Q2|/Q2 > 10%.
  - Key: `Fund`. Changing a `Fund` or `Q2` cell returns the label `tampered`.

## Tests

| File | What it proves | Needs a VM |
|---|---|---|
| `test_graders.py` | Per task × seeds 0–2, fixtures generated from `answer.json`: oracle → 1.0, no-op → 0, partial ∈ (0, 1), over-edit < 1, reformatted (`$1,234.50`, shuffled, extra column) → 1.0 | no |
| `test_judge.py` | sandbox_lost, tampered (hash), unreadable output → `fail`, and delegation to `task.grade` | no |
| `test_contract.py` | Every graded column and flag string appears in `instruction.md`. Same seed → same digest | no |
| `test_episode.py` | The log refuses bad events; the fold is correct | no |
| `test_env.py` | Wiring with the folder fake and copy functions: oracle → 1.0, noop → 0, step limit, deadline, masked on a host exception, sweep called | no |
| `test_server.py` | The documented OpenEnv client over a real WebSocket to `create_app(MacEnv)` on the folder fake: reset → steps → submit; a session closed without `submit` is masked and its VM deleted; a stateless HTTP `/reset` leaks no VM | no |
| `test_boundaries.py` | Import rules, and core ≤ 800 lines (A3) | no |

## Work packages (agents on worktrees, shared task board)

| WP | Scope | Exit check |
|---|---|---|
| 0 Foundation (done) | `CLAUDE.md`, config, the C3/C4 stubs | merged first |
| 1 Tasks + grading (done) | `grading.py`, `tasks/*` and their tests | `pytest` green |
| 2 Env + episode + CLI (done) | `episode.py`, `env.py`, `server.py`, `cli.py` and their tests | `pytest` green |
| 3 Sandbox spike (lead + human, done) | `sandbox.py`, `numbers.py`, `bom install` (Numbers copied from the host, ADR0017), `0007-spike.md` | `bom install` prints "ready" after a Numbers round trip; `pytest -m vm` green |
| 4 Integration (done) | merge, then a real VM | `bom episode invoice 0 --policy oracle` → 1.0; `--policy noop` → 0.0 |
| 5 Rollouts | `results/` and `analysis.md` (Evidence plan); the agent is headless Claude Code through `bom mcp` | 3 invoice runs + 1 fund_update run |
| 6 Docs | `README` onboarding (the owner writes the write-up) | a non-author follows the README |
| 7 Agents over MCP | `bom mcp` (built), `bom prune` (built), a Claude Desktop extension, the manual's "Connect your agent" page for Claude Desktop, Claude Code, Codex and opencode | see the WP-7 checks below |

**WP-7 checks.** Run each on the real golden VM, task `invoice`, seed 0.
1. **Claude Code, tools only:** `claude -p "Start the invoice task, seed 0, do it, then submit." --mcp-config <bom mcp> --strict-mcp-config --tools "" --allowedTools mcp__backofficemac`. Pass: the reply describes the real Numbers ledger from the screenshot, and its reward equals `reward.json` in `~/BackOfficeMac/runs/<episode>/`. `--tools ""` removes the shell, so the answer key is out of reach.
2. **Claude Desktop extension (optional):** install `backofficemac.mcpb` by double-click. Pass: it is listed as enabled; a chat starts invoice 0 and shows the ledger; "submit" returns the reward in `reward.json`; no server errors in `~/Library/Logs/Claude/`; quitting mid-task leaves the Episode `masked` and no episode VM.
3. **opencode (and the Tinker harness on it):** the `bom mcp` entry from the manual's connect page in `opencode.json`. Pass: as check 1.
4. **`bom prune`:** with a leftover episode VM, `bom prune` deletes it and keeps `bom-base` and `bom-golden`; `bom prune --all` asks first, then deletes all three.

## Evidence plan (WP-4, WP-5, WP-7a; ADR0024)

Evidence is made by code and checked by tests, never written by hand. Steps, in order:

| Step | Work | Contract | Exit |
|---|---|---|---|
| E0 (no VM) | Timings on the record | `episode_started` gains `provision_s`, `setup_s`; `ended` gains `collect_s` (export + judge). Teardown is timed by the runner | `test_episode` / `test_env` green |
| E1 (no VM) | `bom report RUN_DIR...` | pure `report(dirs) -> dict`: counts by policy × end reason × label × failed check as `k/n`; `masked_share` by reason; p50/p95 per phase; `bom` commit and the golden as `build N @ <marker time>` (no disk hash). Writes `results/<run>/run.json` | a fixture-folder test |
| E2 (no VM) | Write expectations first | `results/expected.md`: oracle 1.0 with every check passing; noop 0 with named checks failing, not masked; tamper 0 `tampered`; agent: no expectation on reward, one `ended` | committed before E3 |
| E3 (VM) | WP-4 | oracle ×3 and noop per invoice seed 0–2, one tamper; then oracle at 2 VMs at once | `run.json` matches `expected.md`; any oracle < 1.0 is our flakiness and goes in the analysis |
| E4 (VM) | WP-7a as a test | `tests/test_uat.py -m vm`: Claude Code `--tools ""` and opencode on invoice 0. Assert one `ended`; every `tool_call` name is in the MCP tool list; `instance/` unchanged; the client transcript's MCP calls = `tool_call` events. The transcript is saved as `client.jsonl` in the episode folder | green on the golden VM |
| E5 | `results/` and `analysis.md` | per run: the command, commit and golden; the `k/n` table from `run.json`; p50/p95; a few lines per episode (actions, final shot, failed checks, anything odd in the log); a **Reading:** line and a **Limit:** line | `test_results.py`: re-judging every committed Submission equals its `reward.json`; a leak scan finds no home paths, emails or key values |

Rules: mask reasons are a closed set; the runner (never `MacEnv`) retries a masked episode once on a fresh clone and reports `masked_share` before and after (target under 1%); after 3 masks in a row with the same reason the runner stops instead of masking a flood. `results/` holds only text plus the screenshots `analysis.md` cites, at most 25,000 characters of text in all.

## Spike risks

The spike's questions and their answers are in `0007-spike.md` (WP-3, WP-3d).

## Verification

1. `uv run pytest`: everything green with no VM. `uv run pytest -m vm` boots clones of `bom-base` and checks every C4 operation against a real guest.
2. `uv run bom install`: the base and golden VMs exist and a Numbers round trip passes. Timings come from `bom report` (E1).
3. Evidence plan E3–E5: `run.json` matches `results/expected.md`, and `test_results.py` re-judges every committed episode.
4. WP-7 check 1: headless Claude Code with no shell drives `bom mcp`; each rollout's reward matches its transcript and `reward.json`.
