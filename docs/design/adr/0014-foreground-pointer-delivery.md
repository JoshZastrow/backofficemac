---
id: adrs-adr0014
title: 'ADR0014: Clicks use foreground delivery'
description: Architecture Decision Record (ADR) for how pointer input reaches the VM's desktop
status: WIP
---

## Context

`cua-spacesd` is built for a machine a person might be using at the same time. So by default it refuses a click at screen coordinates if the spot is over a window that isn't the front app. It says "Nothing was sent", and suggests either targeting the window by process and window id, or opting into foreground delivery if nobody else is using the screen. The SDK's plain `click`, `drag` and `scroll` helpers use that default.

We found this through the server test: the agent's `left_click` on a TextEdit window behind another app came back as an error, so its typing went somewhere else. An agent on a real Mac would expect that click to just work.

The window-target route would change what the agent does. It sees pixels and clicks pixels (ADR0006), and we'd have to translate every click into a process and window first. That's a layer we'd own, and it wouldn't behave like a real Mac.

## Decision

We will send every pointer action (click, double click, right click, drag, scroll) as a raw `ComputerService.Pointer` request with `delivery: DELIVERY_FOREGROUND`, through the SDK's `pointer_json`. A click then goes wherever the pixel is, and brings that window forward, as it would for a person. Nobody else uses the VM's screen, which is the case cua names for this mode. Keyboard input stays on the SDK's `type_text`, `press` and `hotkey`, which go to the focused app.

## Consequences

- The agent's action space stays plain screen coordinates, the same as before the port.
- Scroll now takes its position in the same request instead of moving the pointer first, and `dx` scrolls sideways too.
- We're writing proto3 JSON by hand (camelCase fields, enum names as strings), and the SDK doesn't check it. The mock tests pin the exact request for each action, so a typo shows up there, not in a VM.
- Seen on the golden VM: clicks, drags, scrolls and the server test's agent clicks all land, and all eight VM tests pass.
- Still open: foreground delivery doesn't get past every refusal. With a system prompt in front (`UserNotificationCenter`), a click on a window behind it was still refused as "not the app in front". That's arguably right, since the prompt has to be answered first. And we still haven't watched a click on a window behind another app bring it forward.
- Revisited (2026-12-16): the 2026-12-15 runs answer the second part, the other way. Five clicks or drags on Numbers with Quick Look in front were refused as `delivery failed` ("not the app in front"), not delivered (`results/analysis.md`). They are environment errors, not the agent's.
- Revisited again (2026-12-16): 15 more refusals in the 9 `invoice_hard` agent runs, each a click on a Finder window not in front ("would do background work with the user's pointer"), though every request asks for foreground delivery. Since nothing checks our hand-written proto3 JSON, the first step is to confirm the guest reads `target.delivery` at all.
- Lead (2026-12-16, from the SDK's native library, not yet tried on a VM): the input service has a session policy, `view_only`, `background_only` or `allow_activation`, read from `CUA_DRIVER_SESSION_POLICY_FILE`, besides the per-request `delivery`. A `background_only` session refuses a click that would raise a window whatever the request asks, which matches the refusals. So step (1) should check the guest's session policy first; setting it to `allow_activation` in the golden build may remove the refusals without a retry.
- Plan, owner the environment engineer: (1) confirm the field on one VM click over a background window; (2) on a refusal, activate the app under the point and resend once, logged and counted in `tool_error`; (3) a mock test that pins the retry (0.5 day). Complete when an agent run shows no `not the app in front` errors.
