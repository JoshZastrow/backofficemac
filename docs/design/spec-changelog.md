# Implementation spec: change log

Moved out of `implementation-spec.md` (v7) so the spec itself stays short enough to read in one sitting.

v2 applies the TaskMaster review: R1–R3, C1–C5 and A1–A5. Each change is tagged where it lands.

v3 (2026-12-14) matches the names in the code: `sandbox.py` drives the VM over Lume's HTTP API and the CUA computer-server inside it (see Providers), `bom install` replaces `bom image` and `bom doctor`, the base image is macOS 26, and screenshots are 1024x768 as measured. It also records the repo's own rubric grader (`bom evaluate self`), which is not part of the environment.

v4 (2026-12-15) follows the macOS 26 image's guest service. That image ships cua-spacesd (gRPC on port 3211, through the `cua` Python SDK) in place of the computer-server (WebSocket on port 8000), which only the macOS 15 image has. `sandbox.py` changes transport and keeps C4 as it was: the same operations, the same signatures, positive `dy` still scrolls down, and `dx` now scrolls sideways too. cua-spacesd accepts no call from outside the VM without a bearer token, so `provision` gives each VM a fresh one at boot (see Providers). Measured on a macOS 26.5.2 VM: screenshots are 1024x768 PNG at scale 1.0, upload paths are relative to the guest home with parents created, and the key names `pageup`/`pagedown` are `page_up`/`page_down`. VM tests that need a real VM are opt-in: `uv run pytest -m vm`.

v5 (2026-12-15) changes how Numbers reaches the golden VM. Apple doesn't allow App Store sign-in inside a macOS VM on Apple Silicon, so nobody can install Numbers there. `bom install` now copies the Numbers installed on the host into the golden VM through a second read-only shared folder, as one archive, because the shared folder garbles the symlinks inside app frameworks. `provision` takes an optional `share` folder for this. A copied Numbers 16.0 opens in a macOS 26.5 VM without an App Store sign-in (measured). The person building the golden VM clicks Allow on the screen-access prompt (it lasts 30 days, so the golden VM is rebuilt monthly) and on the prompt to control Numbers, and clicks Continue on Numbers' two welcome screens (the second accepts its license). Numbers is sandboxed and may only read files opened through Launch Services, so `numbers.py` opens each file with `open -b com.apple.Numbers` before scripting it.

v6 (2026-12-15) drops `examples/claude_harness.py`: the rollout is headless Claude Code through `bom mcp` with its shell off (WP-7 check 1), which exercises the same `reset`/`step` path an OpenEnv harness uses. The golden VM keeps the image's `lume` account for the take-home; the `backofficemac` account switch is later work.

v7 (2026-12-15) adds the evidence plan for WP-4, WP-5 and WP-7a, from a review of TaskMaster's run records and acceptance tests (ADR0024). The change log moves to this file.

v8 (2026-12-15) drops AgentMail. fund_update's emails are `.eml` files that `make` writes to `guest/Documents/Mail/`, and the agent reads them with Finder's Quick Look (ADR0025). Mail on macOS 26 shows Add Account at every launch and quits when it is cancelled, its AppleScript can't create an account, and adding one by hand needs a typed password. `mail.py`, `mail.json`, `[mail]` and the `agentmail` dependency are gone; the existing guest upload carries the files. Recorded as a limit: the task no longer exercises Mail.
