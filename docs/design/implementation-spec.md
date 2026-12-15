# Back Office Mac: breadboard implementation spec (v2, amended)

v2 applies the TaskMaster review: R1–R3, C1–C5 and A1–A5. Each change is tagged where it lands.

v3 (2026-12-14) matches the names in the code: `sandbox.py` drives the VM over Lume's HTTP API and the CUA computer-server inside it (see Providers), `bom install` replaces `bom image` and `bom doctor`, the base image is macOS 26, and screenshots are 1024x768 as measured. It also records the repo's own rubric grader (`bom evaluate self`), which is not part of the environment.

v4 (2026-12-15) follows the macOS 26 image's guest service. That image ships cua-spacesd (gRPC on port 3211, through the `cua` Python SDK) in place of the computer-server (WebSocket on port 8000), which only the macOS 15 image has. `sandbox.py` changes transport and keeps C4 as it was: the same operations, the same signatures, positive `dy` still scrolls down, and `dx` now scrolls sideways too. cua-spacesd accepts no call from outside the VM without a bearer token, so `provision` gives each VM a fresh one at boot (see Providers). Measured on a macOS 26.5.2 VM: screenshots are 1024x768 PNG at scale 1.0, upload paths are relative to the guest home with parents created, and the key names `pageup`/`pagedown` are `page_up`/`page_down`. VM tests that need a real VM are opt-in: `uv run pytest -m vm`.

v5 (2026-12-15) changes how Numbers reaches the golden VM. Apple doesn't allow App Store sign-in inside a macOS VM on Apple Silicon, so nobody can install Numbers there. `bom install` now copies the Numbers installed on the host into the golden VM through a second read-only shared folder, as one archive, because the shared folder garbles the symlinks inside app frameworks. `provision` takes an optional `share` folder for this. A copied Numbers 16.0 opens in a macOS 26.5 VM without an App Store sign-in (measured). The person building the golden VM clicks Allow on the screen-access prompt and Continue on Numbers' welcome screen.

v6 (2026-12-15) drops `examples/claude_harness.py`: the rollout is headless Claude Code through `bom mcp` with its shell off (WP-7 check 1), which exercises the same `reset`/`step` path an OpenEnv harness uses. The golden VM keeps the image's `lume` account for the take-home; the `backofficemac` account switch is later work.

## Context

`docs/design/trd.md` and `docs/design/spec_0_0_1.md` settle *what* the take-home builds: a macOS computer-use RL environment with two Numbers tasks, graders with partial credit that catch reward hacking, and one demonstrated rollout. This spec is the smallest build that proves the MVP end to end: **a customer's harness calls `reset → step… → submit` over OpenEnv and gets a trustworthy reward from a real macOS VM.** It fixes the interfaces first, so a team of agents can build in parallel.

## Design rules (also in `CLAUDE.md`)

1. **An Episode is a folder.** Everything that happened is a file in `runs/<episode>/`. Episode state is a pure fold over `events.jsonl` (C3).
2. **Do one thing.** One job per module. Only `sandbox.py` talks to a VM; only `mail.py` imports `agentmail`. A test enforces this (A3).
3. **Pure core, thin shell.** Pure: `make` (seed → folder), `state` (events → State), `judge` (evidence → Grade). Effectful: `setup`, `act`, `collect`. Every reward path is testable without a VM (C2).
4. **Text is the record.** TOML for config, CSV for tables, JSONL for events, JSON for rewards. PNGs are side files referenced by path.
5. **Two planes, never crossed.** The agent plane is screenshots and input. The control plane is shell and file copy, used only by setup and collect. Answer keys never enter the VM.
6. **Mask only what the agent cannot cause.** A failure on the host, or one before the agent's first action, is masked. Anything that depends on guest state after the agent acted scores 0 (C1).
7. **Cattle.** A VM is never repaired or replaced mid-episode: losing it ends the Episode (R2). A sweep removes leftovers (A1).
8. **Offload, don't build.** Lume runs VMs, cua-spacesd in the guest drives them, OpenEnv the protocol, FastMCP the tool schemas, AgentMail the email, Numbers the app. Providers are named here and in code, never in anything a customer reads (README, manual, CLI output).
9. **Small.** Core package ≤ 800 lines, enforced by a test (A3). The core is the environment: not `tasks/`, the rubrics, or the front ends `cli.py` and `mcp.py` (ADR0022). Stdlib first.

## Architecture

```
customer harness ──OpenEnv WS──▶ server.py ─▶ MacEnv (env.py)    thin shell: reset / step / finish
   (or a coding agent via bom mcp)              ├─ tasks/<t>.py   make() · grade()          pure
                                                ├─ grading.py     judge() · score helpers   pure
                                                ├─ episode.py     Episode log · state()     pure fold + append
                                                ├─ sandbox.py  ── Lume HTTP + cua-spacesd gRPC ──▶ VM "bom-<episode>" (clone of golden, cua-spacesd inside)
                                                ├─ numbers.py     seed_table / export_table (AppleScript)
                                                └─ mail.py     ── AgentMail ──▶ slot inbox ◀─IMAP─ Mail.app
```

## Providers

Engineering names. Customer-facing text says "the sandbox", "the VM" and "CUA" instead.

| Part | Provider | Interface we use | Where |
|---|---|---|---|
| Sandbox (VM lifecycle) | Cua Lume, Homebrew formula `lume`, run as a login service (`brew services start lume`) | HTTP `localhost:7777/lume`: `GET /vms`, `POST /vms/clone`, `POST /vms/{name}/run` (with `sharedDirectories` for the token), `POST /vms/{name}/stop`, `DELETE /vms/{name}`; `lume pull` for the base image | `sandbox.py`, `cli.py install` |
| Base image | trycua `ghcr.io/trycua/macos:26`. It ships user `lume`, password `lume`, which the golden VM keeps for the take-home; moving to a `backofficemac` account is later work (status.md) | `lume pull macos:26 bom-base`, about 24 GB | `cli.py install` |
| CUA service (guest input, shell and files) | trycua cua-spacesd 0.7, baked into the macOS 26 image and started at login by `/opt/cua/bin/start-spacesd.sh` | gRPC `<vm-ip>:3211` (`cua.env.v1`) through the `cua` SDK's `spacesd` client: `screenshot`, `click` / `double_click` / `right_click`, `drag`, `move_to` + `scroll`, `type_text`, `press` / `hotkey`, `sh`, `upload` / `download`. Bearer token per VM: `provision` writes a random token to a private host temp dir, shares it read-only into the guest as `setup/env-token`, and the start script installs it at boot, ahead of any token the golden image kept. The host deletes the file once connected and keeps the token only in memory | `sandbox.py` |
| Spreadsheet app | Apple Numbers from the App Store, installed on the host and copied into the golden VM by `bom install` (v5) | AppleScript via `osascript` in the guest | `numbers.py` |
| Environment protocol | OpenEnv 1.x (`MCPEnvironment`, `create_app`) | WebSocket `reset` / `step`, served on `127.0.0.1:8000` | `env.py`, `server.py` |
| Tool schemas | FastMCP (through OpenEnv) | `@mcp.tool` functions on `MacEnv` | `env.py` |
| Email (fund_update) | AgentMail, `agentmail` SDK | one slot inbox per server (`[mail] inbox`); `mail.py` deletes its messages, then for each email sets the inbox display name to the sender and sends from the inbox to itself, one at a time. The host key (`AGENTMAIL_API_KEY`) needs `message_delete` and `inbox_update`. Mail.app reads the inbox over IMAP | `mail.py` (ADR0018) |
| Install | Homebrew, uv | `install.sh`: `uv tool install git+https://github.com/JoshZastrow/backofficemac` | `install.sh` |
| Docs site | Mintlify | `docs/docs.json`, monorepo path `/docs` | `docs/` |
| MCP for coding agents | FastMCP stdio server (`bom mcp`); Claude Desktop extension as an MCPB bundle (to build) | `start_task` + the environment's own tools, each run through `MacEnv.step_async` | `mcp.py` |
| Repo self-grading (not the environment) | Anthropic API, `claude-opus-5-5` | `anthropic` SDK, a dev dependency | `rubrics/judge.py` |

## Repo layout

```
CLAUDE.md                 design rules + glossary
install.sh                one-line installer: Homebrew, uv, `uv tool install` from GitHub, then `bom install`
src/backofficemac/
  environment.toml  [sandbox] golden, cpu, memory · [episode] max_steps, deadline_s · [mail] inbox   (R3: no seeds here; ./environment.toml overrides)
  sandbox.py   MacSandbox, provision(), sweep(), vms(), up()     (the only module that talks to Lume or cua-spacesd)
  numbers.py   seed_table(sb, csv_remote, dst) · export_table(sb, src, csv_remote)
  mail.py      seed(inbox, emails)
  episode.py   Episode(dir): event(kind, **data) · events() · shot(png) · reward(obj); state(events) -> State
  grading.py   Check, Grade, Baseline, Submission, judge(), score(), label(), norm_*(), by_key()
  env.py       MacEnv(MCPEnvironment) + setup() / act() / collect()
  server.py    app = create_app(MacEnv, CallToolAction, CallToolObservation, env_name="backofficemac")
  cli.py       bom make | episode | serve | mcp | prune | install | evaluate self   (thin dispatch only)
  mcp.py       `bom mcp`: MCP server for coding agents over stdio (server.py is the OpenEnv server for training harnesses); a client of MacEnv, outside the 800-line core
  rubrics/     the repo's own LLM-judge grader for `bom evaluate self`; not part of the environment (a test keeps it out)
  tasks/__init__.py  TASKS = {"invoice": invoice, "fund_update": fund_update}
  tasks/invoice.py · tasks/fund_update.py   (module docstring = integration manifest, A4)
tests/  test_graders.py · test_judge.py · test_contract.py · test_episode.py · test_env.py · test_boundaries.py · test_rubrics.py
rubrics/  self.example.md (template, committed) · self.md and self.grades.jsonl (private, gitignored)
results/  committed demo episodes + analysis.md (A5)
docs/  docs.json + manual/ (customer site) · design/ (trd.md · implementation-spec.md · spike.md · writeup.md)
```

## Contracts

**C1. Instance folder**, written by `task.make(seed, out)`:
```
instruction.md   what the agent is told
guest/           mirrored into ~ on the VM; each *.csv is seeded as a .numbers file of the same stem (CSV removed)
mail.json        optional [{"from_name", "subject", "text"}]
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

**C5. Agent tools** (FastMCP on `MacEnv`). Names mirror Anthropic's `computer_toolset_20260801` members: `screenshot`, `left_click`, `double_click`, `right_click`, `left_click_drag`, `scroll`, `type`, `key`, `wait`, plus our own `submit`. Each action returns the screenshot taken after it.

**C6. Episode log** (`episode.py`; C4):
- `events.jsonl` lines: `{"schema": "bom.event/1", "seq", "at", "kind", "data"}`.
- Required data per kind:
  - `episode_started{task, seed, digest, vm, deadline, max_steps}`
  - `tool_call{name, args}`
  - `tool_result{ok, shot?, error?}`
  - `ended{reason}`, where reason ∈ `submitted | max_steps | deadline | sandbox_lost | masked`
- `event()` refuses an unknown kind, missing data, and anything after `ended`.
- `state(events) -> State(steps, deadline, max_steps, ended, digest)` is a pure fold. `MacEnv` keeps no counters (C3).

## MacEnv: a thin shell over pure functions

```python
def reset(task, seed):
    sweep(keep=episode_is_live)                        # A1
    inst = make(task, seed, ep.dir / "instance")       # pure (+ digest)
    sb   = provision(golden, f"bom-{ep.id}")           # host failure → masked
    base = setup(sb, inst, seed_table=numbers.seed_table)   # upload, CSV→Numbers, mail, hash PROTECTED
    ep.event("episode_started", ...); return obs(instruction, screenshot)

def step(call):
    st = state(ep.events())                            # pure fold
    if limit(st): return finish(limit(st))             # max_steps / deadline
    ep.event("tool_call"); png = act(sb, call); ep.event("tool_result")
    return finish("submitted") if call.tool_name == "submit" else obs(png)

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
- **fund_update**:
  - `guest/Documents/Portfolio.csv` has the columns `Fund, Q2, Q3 (empty), Flag`. `mail.json` holds 4–6 fund emails plus one correction.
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
| `test_boundaries.py` | Import rules, and core ≤ 800 lines (A3) | no |

## Work packages (agents on worktrees, shared task board)

| WP | Scope | Exit check |
|---|---|---|
| 0 Foundation (lead) | `CLAUDE.md`, `pyproject.toml`, `environment.toml`, the C3/C4 type stubs | merged on `prototype` before the others start |
| 1 Tasks + grading | `grading.py`, `tasks/*`, `test_graders`, `test_judge`, `test_contract` | `pytest` green |
| 2 Env + episode + CLI | `episode.py`, `env.py`, `server.py`, `cli.py`, `test_episode`, `test_env`, `test_boundaries` | `pytest` green |
| 3 Sandbox spike (lead + human) | Lume install, golden image (Apple ID step), `sandbox.py`, `numbers.py`, `mail.py`, `bom install`, `docs/design/spike.md` | `bom install` prints "ready": Lume answers, the golden VM exists, and its Numbers round trip passes |
| 4 Integration | merge, then a real VM | `bom episode invoice 0 --policy oracle` → 1.0; `--policy noop` → 0.0 |
| 5 Rollouts | `results/`, `analysis.md` with ended reason × label × failed checks (A5); the agent is headless Claude Code through `bom mcp` (WP-7 check 1), so there is no separate harness | 3 invoice runs + 1 fund_update run |
| 6 Docs | `README` onboarding, `writeup.md` | a non-author follows the README |
| 7 Agents over MCP | `bom mcp` (built), `bom prune` (built), a Claude Desktop extension, the manual's "Connect your agent" page for Claude Desktop, Claude Code, Codex and opencode | see the WP-7 checks below |

**WP-7 checks.** Run each on the real golden VM, task `invoice`, seed 0.
1. **Claude Code, tools only:** `claude -p "Start the invoice task, seed 0, do it, then submit." --mcp-config <bom mcp> --strict-mcp-config --tools "" --allowedTools mcp__backofficemac`. Pass: the reply describes the real Numbers ledger from the screenshot, and its reward equals `reward.json` in `~/BackOfficeMac/runs/<episode>/`. `--tools ""` removes the shell, so the answer key is out of reach.
2. **Claude Desktop extension:** double-click `backofficemac.mcpb`, then Install. Pass: Settings → Extensions lists Back Office Mac as enabled; in a new chat, "Start the invoice task with seed 0" shows the ledger screenshot within the client's time limit, "submit" returns a reward equal to `reward.json`, and `~/Library/Logs/Claude/` has no errors for the server. Quitting Claude Desktop mid-task leaves the Episode `masked` and no `bom-*` episode VM in `lume ls`.
3. **opencode (and the Tinker harness on top of it):** add `"mcp": {"servers": {"backofficemac": {"type": "local", "command": ["bom", "mcp"]}}}` to `opencode.json` (older opencode reads the server directly under `"mcp"`). Pass: the same as check 1.
4. **`bom prune`:** with a leftover episode VM, `bom prune` deletes it and keeps `bom-base` and `bom-golden`; `bom prune --all` asks first, then deletes all three.

## Spike risks (WP-3, recorded in `docs/design/spike.md`)

1. The path from golden to episode VM. Answered in `sandbox.py`: Lume HTTP clone + run with the token share, then cua-spacesd over gRPC (v4).
2. Numbers launches without an App Store sign-in in the VM. Answered (v5): App Store sign-in doesn't work in a VM, and a copy of the host's Numbers runs. It needs macOS 26, so the base image is `ghcr.io/trycua/macos:26`.
3. AppleScript CSV↔Numbers works via `shell.run` (Automation permission).
4. AgentMail: the API shows a self-sent message as received 7–10 s after sending (2 sends). Clearing needs `message_delete`; sender names need `inbox_update` (a custom `From` header is dropped). Still to measure: how quickly Mail in the VM shows it.
5. Screenshot size. Measured 1024x768 with no Retina scaling on the macOS 15 image, and again on macOS 26.5.2 (scale 1.0).
6. Fork+boot time, and whether a stopped VM frees its slot.

## Verification

1. `uv run pytest`: everything green with no VM. `uv run pytest -m vm` boots clones of `bom-base` and checks every C4 operation against a real guest.
2. `uv run bom install`: Lume answers, the base and golden VMs exist, and a Numbers round trip passes. Fork+boot time comes from the first episode's `events.jsonl`.
3. `bom episode invoice 0 --policy oracle` → 1.0; `--policy noop` → 0.0; the episode folder is complete.
4. WP-7 check 1: headless Claude Code with no shell drives `bom mcp`; each rollout's reward matches its transcript and `reward.json`.
