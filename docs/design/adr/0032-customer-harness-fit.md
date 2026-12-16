---
id: adrs-adr0032
title: "ADR0032: The environment takes the customer's computer-use actions as they are"
description: Architecture Decision Record (ADR) for how a customer's own harness and action format reach MacEnv
status: WIP
---

## Context

The brief says the customer brings their own models and harnesses. ADR0009 picked tool names that match Anthropic's computer-use toolset, so a Claude harness could forward each call to `step` with no translation. It implemented 9 of the toolset's 17 members and said "a model with different tool names needs a small mapping in its harness." Three things went wrong after that:

- **Nobody owned the mapping.** We dropped the planned reference harness (assumption A2) without a record. Spec 0003 noted that matching names doesn't cover omitted coordinates, modifier keys or key repeat, and nothing acted on it.
- **The path never ran.** Every agent rollout went through `bom mcp`, where Claude Code sees our tools as plain MCP tools. No model ever drove the environment through the OpenEnv client with its own action format (A3). So the gap stayed invisible: the one sign was Claude Code calling `zoom`, a member we didn't offer, which its client refused.
- **Terminate didn't work over OpenEnv.** `MacEnv` had no `close()`, so a harness that disconnected left its VM running until the deadline sweep, and `bom serve` only listened on `127.0.0.1:8000`.

A lab training a computer-use policy can't change what the policy emits. Its harness either forwards those actions or translates them, and every action we refuse costs it a step and a bad sample. So the fit between their action format and ours is a requirement, not a nicety.

| Option | Good | Bad |
|---|---|---|
| A. Keep 9 members; each customer writes a mapping | No work for us | Every customer pays; refused calls look like agent errors |
| B. Ship an adapter package per action format | Customers import it | We own code for policies we can't test; more surface |
| C. Take the common computer-use action set as is, and give a recipe for other formats | One server, no translation for the common set; other formats get a table and a snippet that a test runs | Some members can't be done on the guest's driver; we must say so |
| D. One generic action with a dozen optional fields | Fits any format with a small shim | Invalid combinations; nobody's policy emits it |

## Decision

We will take option C.

- **The environment takes the common computer-use action set by its own names and argument shapes.** That's 16 of the 17 members, including optional coordinates (act at the pointer), modifier keys on clicks and drags, `key` repeat, `zoom` and `cursor_position`. `super` is Command.
- **What the guest can't do, we say.** The guest's macOS driver has no separate key or button down/up. So `hold_key` isn't offered, `scroll` takes no modifiers, and `left_mouse_down` / `left_mouse_up` become one drag when the button is released.
- **Unsupported calls are visible.** An unknown name returns "unsupported action", lists the supported ones, and still counts as a step. `run.json` counts these calls under `out_of_scope`, separated by who caused them: `client_refused` and `unknown_tool` are an offer mismatch, `invalid_args` is the policy's, `tool_error` is ours.
- **Other action formats get a recipe, not a package.** The manual has a PyAutoGUI table and a `translate()` snippet, and `tests/test_docs.py` runs both as printed. The user chose no harness kit.
- **Terminate and remote access are part of the fit.**
  - Closing an OpenEnv session before `submit` masks the Episode and deletes its VM.
  - `bom serve --host --port` lets a harness on another machine connect, or a second server run on the same Mac.
  - Reset returns the screen size.

## Consequences

- A harness that uses the common action set forwards calls unchanged. Only `hold_key` and scroll modifiers fail, and they fail with a clear message.
- A PyAutoGUI-style policy needs about 40 lines from the manual. The table has rows marked "none" (keyDown/keyUp), and those return an error.
- The core grew by about 25 lines. `report.py` moved out of the 800-line count (ADR0022, revisited), because it reads finished records and never drives `MacEnv`.
- Some new paths are proven only in unit tests and the 2026-12-16 VM smoke test, not in a model rollout. These are: modifiers on a real app and the down/up drag. (`zoom` has since run 11 times in the 2026-12-16 rollout.)
- **Revisit when:**
  - a customer names its policy's action format;
  - the guest driver gains key down/up;
  - a second action format needs more than a table.

## Verification

- **Unit and wire tests:** `tests/test_env.py` drives every member with the documented shapes. `tests/test_server.py` runs the manual's `MCPToolClient` code against a real server, and checks that a dropped session is masked and its VM deleted. `tests/test_docs.py` runs the recipe's snippets.
- **VM smoke test (2026-12-16, invoice seed 0, one Episode, closed unscored):**
  - Worked: `mouse_move`, `cursor_position`, a click with no coordinate, a shift-click, `middle_click`, `triple_click`, `key` with repeat 3, `super+a`, `zoom`, an alt-drag, and down, move, up.
  - Refused by the guest driver: separate down and up. That's why `hold_key` and scroll modifiers went, and down/up became a drag.
  - `close()` masked the Episode, and no clone was left behind.
- **Live rollout (2026-12-16, `results/2026-12-16-openenv-client/`):** `claude-opus-5-5` with
  `computer_toolset_20260801` (with `hold_key` switched off) ran the manual's recipe against `bom serve` over
  `MCPToolClient`. Invoice seed 0 scored 1.0 in 66 actions (11 `zoom`) and 11 turns, for about $0.47, with an
  empty `out_of_scope`. That's the first model rollout through the customer's interface.
- **Done (2026-12-16):** every row of the manual's PyAutoGUI table ran on a real VM through the manual's own
  `translate()` and `rollout()`: 23 calls, including mouse down/up, scroll, key repeat and `super+s`, no tool
  error (`results/2026-12-16-pyautogui-rows/`, made by `results/pyautogui_rows.py`; scripted, so the reward is 0).
- **Still open:** no customer's own policy has run; `zoom` and modifier clicks have one VM Episode behind them.
