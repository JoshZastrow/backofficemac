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
- Still open: the requests are accepted (the reply says `focusChanged: true`), but we haven't yet seen a click on a background window bring it to the front. One probe still listed Finder as the front app afterwards. The screen-access prompt (ADR0015) was in the way of every check so far. Once the golden VM exists, the VM tests settle this, and the status moves to Complete.
