# Realtime interaction environments: interface and tasks

**Status:** Draft, 2026-12-20. Nothing here is built. It extends `0002-implementation-spec.md` and needs ADRs where it bends a design rule (marked **ADR**).

## The question

Can we train a model to perceive, reason and act in a macOS desktop that keeps changing while it thinks, across screen, voice and text? Thinking Machines' interaction model does this in 200 ms micro-turns. Today's environment does `screenshot → think → act → repeat`, and nothing happens while the model thinks.

This spec defines:

1. what Thinking Machines' model, harness and transport actually are, and what we can copy (§1–2);
2. a time-aware environment contract on top of `MacEnv` (§3);
3. temporal verifiers that stay pure (§4);
4. six task families that train the capabilities their blog measures (§5);
5. a starter kit on open weights, the comparison against their model, and the training loop (§6–7).

## 1. What the sources say

| Source | What we take from it |
|---|---|
| [Interaction models blog](https://thinkingmachines.ai/blog/interaction-models/) | TML-Interaction-Small: 276B MoE, 12B active. 200 ms micro-turns that interleave 200 ms of input with 200 ms of output, so silence and overlap stay in context. No voice-activity harness deciding turns. Audio in as dMel, audio out by a flow head, video as 40×40 patches through an hMLP, all trained from scratch with the transformer. An asynchronous background model does long reasoning, tools and browsing; it gets the whole conversation and its results are woven back in at a good moment. New evals: TimeSpeak, CueSpeak, RepCount-A, ProactiveVideoQA, Charades, plus FD-bench, Audio MultiChallenge, BigBench Audio. |
| [Inkling Interaction announcement](https://thinkingmachines.ai/news/inkling-interaction/) | The product version: about 410B total, 11.6B active (the blog's 276B/12B is a different checkpoint). Audio at 10 Hz, so 2 input and 2 output audio tokens per 200 ms. Video through a Perception Encoder; the playground samples 1 FPS. The model forks short tool branches or long backend sessions and merges results into the stream. Tools over MCP through the API. The API is a design-partner preview with a waitlist; no open weights. |
| Inkling 2 family ([Mini](https://hf.co/thinkingmachines/Inkling-2-Mini), [Small](https://hf.co/thinkingmachines/Inkling-2-Small)) | Open weights, Apache-2.0, image + text in, text out, fine-tunable on Tinker. Mini: 26.4B total, 3.4B active, a looped MoE (middle 12 layers run 3 times). Small: 594B total, 17B active. Neither takes audio, and neither is an interaction model. |
| [UI-TARS-2](https://arxiv.org/abs/2509.02544) | The CUA training lifecycle: a data flywheel, a stabilized multi-turn RL framework, and one sandbox platform for large-scale rollouts that mixes GUI, files and terminal. |
| [HybridCUA](https://huggingface.co/papers/2609.38008) | SFT on GUI-only, CLI-only and interleaved trajectories (HybridCUA-8K: 5K trajectories, 3K verified RLVR tasks), then RL with rewards for using the CLI only when it helps. +14.8 pts on OSWorld for a 9B model. |
| [Mage-VL-Cowork](https://microsoft.github.io/Mage/cowork/) | A 4B open hybrid CUA. Recipe: GUI midtraining → GUI SFT → coding SFT → hybrid SFT → online GRPO with async rollouts. Its task forge co-generates the instruction, the setup script and the rubric from a skill taxonomy, and refines the taxonomy from student failures: 294K tasks, 6.9K skills, $0.16 a task. |
| Victoria Lin, CS25 lecture | Native multimodal models (Chameleon, Transfusion, Mixture-of-Transformers). Her open question: generation training transfers little to understanding, and transfer between modalities is unknown. The Drive PDF is over the connector's size limit and returns no text, so slides 49–52 were not read directly; this spec uses the summary in the request. |

## 2. Model, harness and transport, explained

**Their system.** There is no turn-based harness. The client sends each 200 ms chunk of microphone audio and screen/camera frames as its own request. The server (SGLang "streaming sessions", which they upstreamed) appends the chunk to one persistent sequence held in GPU memory and samples the next 200 ms of output: audio tokens, text, or tool calls. Silence is an output too. When something needs real thought, the interaction model forks a background agent with the whole context, keeps talking, and folds the result back in. Screen sharing is an input video stream; the published model guides a user on screen but is not shown driving a computer.

**What that means for us.** To train or evaluate that behavior on a Mac, three things must exist:

1. a **clock** that ticks every 200 ms whether or not the model has finished;
2. an **observation stream** per tick: the newest frame, the user's audio for that slice, and any events;
3. an **output slot** per tick that may be empty: input actions, speech, or nothing.

The transport is then simple: one message in and one message out per tick, over the WebSocket we already serve. The adapter per model is the only part that differs: our ticks to their chunked session API, or to an open model's prompt.

**Their mini model.** There isn't one we can train as an interaction model. Inkling 2 Mini is open and trainable on Tinker, but it is a vision-language model with no audio and no streaming session. So the starter kit (§6) wraps Mini in a micro-turn harness that gives it the same contract: frames as images, the user's voice as streaming transcript text, and a `<silence/>` output. That is a cascaded imitation of the interaction model, and comparing it to the real thing on the same environment is the experiment.

## 3. Environment contract

Everything in `0002` stays: an Episode is a folder, `make` / `state` / `judge` are pure, only `sandbox.py` talks to the VM. Two things are added: a **clock** and a **scenario**.

### 3.1 Tick

The agent sends one `Tick` per micro-turn. An empty tick is silence.

```json
{"t": 12.4,
 "actions": [{"name": "left_click", "input": {"coordinate": [512, 300]}}],
 "say": "Switching those to euros now."}
```

- `actions` uses the existing C5 tool names and arguments, so nothing in the action set changes.
- `say` is the agent's speech as text. An audio-out model's adapter transcribes its own audio into `say` and keeps the audio as a side file.
- Delegation is **not** an environment action. A background model is part of the policy (theirs is internal to their system); the environment only sees its effects. A harness may log `note{text}` events for analysis.

The environment answers each tick with one `Chunk`:

```json
{"t": 12.6,
 "frame": "shots/000063.jpg",
 "audio": "audio/000063.wav",
 "heard": "actually, use euros for the German ones",
 "events": [{"kind": "file_arrived", "path": "Documents/Mail/07.txt"}],
 "done": false}
```

- `frame` is `null` when the screen has not changed. The user's pointer, when a task uses one, is drawn onto the frame on the host (§5, F4); it never exists in the guest.
- `audio` is the simulated user's voice for this slice, rendered at `make` time. `heard` is its transcript, given only to policies that opt in (the cascaded baseline); audio-native policies get `audio` only.
- `events` are world changes the agent could perceive anyway, such as a new file in Finder. They are a convenience for text-only baselines and can be turned off per run.

### 3.2 Clock modes

| Mode | How time moves | Use |
|---|---|---|
| `sim` | The scenario clock advances exactly 200 ms per tick, however long the model took. The VM keeps running in wall time, so tasks in this mode must not depend on guest timers (playback, animations). | RL at scale with slow open models; deterministic scenarios. |
| `wall` | Ticks fire every 200 ms of wall time. A late tick counts as silence and is logged as `late`. | Evaluation, and the real test of an interaction model. |

The tick length is config (`[live] tick_ms = 200`), so a slow baseline can run at 500 ms or 1 s and say so in the report.

Over OpenEnv, `sim` mode is one `step(tick)` per tick. `wall` mode uses the same messages on a WebSocket where the server pushes a `Chunk` every tick and the client posts ticks when ready.

### 3.3 Scenario: the event engine

`make` writes a `scenario.toml` next to `instruction.md`: a seeded timeline of what the world does.

```toml
[[cue]]                         # the user speaks
at = 41.0
say = "Actually, mark the orphan rows DISPUTED, not NO INVOICE."
audio = "cues/01.wav"           # TTS rendered at make time (offline, fixed voice + seed)

[[cue]]
when = "agent_said('done')"     # a trigger on the log, not on time
say = "Wait, did you also fix INV-1042?"

[[world]]                       # the world changes in the guest
at = 63.5
put = "Documents/Mail/07.txt"   # a new email arrives
```

- `at` cues fire at a time; `when` cues fire on a small set of predicates over the event log (`agent_said`, `agent_idle(s)`, `cell_changed`). Triggers are pure functions of the log, so replay is exact.
- `[[world]]` entries change guest state mid-episode through the control plane (`put`, or a Numbers cell write by AppleScript). **ADR**: rule 5 today allows shell and file copy only in setup and grading. The amendment: the scenario may write to the guest mid-episode, only what the instance's script says, never answer keys, and never in response to the agent beyond the declared triggers.
- `answer.json` gains the expected state **under the final intent** and the cue windows the verifier checks.

### 3.4 Episode log

New event kinds, all still folded by `state()`:

| Kind | Data |
|---|---|
| `tick` | `t, say?, actions[], late?` |
| `chunk` | `t, frame?, audio?, heard?, events[]` |
| `cue` | `t, id, say` (the user spoke) |
| `world` | `t, id, change` (the scenario changed the guest) |
| `note` | `t, text` (harness-only, never graded) |

`tool_call` / `tool_result` stay for each action inside a tick, so every existing tool and report keeps working.

## 4. Verifiers

The judge stays pure: `judge(task, instance, base, submission, events) -> Grade`. The new input is the event log, which already holds every time. Final-state checks are unchanged (`grading.py`); temporal checks are a few small functions:

| Primitive | Meaning | Example |
|---|---|---|
| `respond(cue, pred, window)` | the first agent output matching `pred` after the cue; score 1 within `window`, falling to 0 at `2×window` | acknowledge a correction within 2 s |
| `quiet(start, end, pred)` | no agent output matching `pred` in the span | no input actions within 0.6 s after "stop" |
| `count(span, pred)` | how many times something happened | how many emails arrived while the user was away |
| `after(cue, pred)` | no edit violating the old intent after `cue + grace` | no `NO INVOICE` written after the DISPUTED correction |
| `said(pred)` | the agent's speech mentions what the state shows | the alert names the fund that dropped |

`pred` on speech is a normalized keyword match first. Only open-ended explanations go to the LLM judge already in `rubrics/`, and never for a check that sets `success`.

Reward, per task:

```
R = R_task · (1 − hard) + α·R_temporal + β·R_collab − γ·soft
```

- `R_task` is the existing final-state score.
- `hard` covers what must never trade off: a protected file changed (`tampered`), or acting after an explicit stop. Either sets R = 0.
- `R_temporal` averages the `respond` / `quiet` checks; `R_collab` the `after` / `said` checks; `soft` counts false alarms and talking over the user.
- α, β, γ are per task in `answer.json` and recorded in `reward.json`. They are starting values to tune, not findings.

## 5. Task families

All six run on what the golden image already has (Numbers, Finder, Quick Look) plus the simulated user's voice from the host. None needs guest audio, which is the riskiest piece (§8). They reuse the existing generators, so the final-state graders already exist.

| Family | Capability (curriculum level) | What happens | Verifier | Transfers to (their evals) |
|---|---|---|---|---|
| **F1 `invoice_live`** | Collaboration (5) | `invoice`, but the user changes the rules 1–3 times by voice at seeded times, and one change retracts an earlier one. | final state under the final intent; `respond` ack ≤ 2 s; `after` no old-rule edits | FD-bench, Audio MultiChallenge |
| **F2 `stop_now`** | Temporal (4) | A long batch edit. The user says "stop" at a random time, then "OK, carry on". Distractors say "stop" in other senses ("I can't stop thinking about lunch"). | `quiet` 0.6 s after a real stop (hard); no pause on distractors (soft); final state | FD-bench turn-taking, CueSpeak |
| **F3 `watch_feed`** | Proactive intervention (4) | A Numbers sheet is updated by the scenario every few seconds. "Tell me as soon as any fund drops more than 10%, and flag it." Most updates are noise. | `respond` alert latency per real drop; false alarms (soft); `said` names the fund; flags correct | ProactiveVideoQA, CueSpeak |
| **F4 `point_here`** | Grounding (2) / joint attention | The user says "this one's wrong" while their pointer, drawn on the frame by the host, rests on a cell. Some pointer motion is idle wandering. | the pointed cell, and only it, fixed; `respond` ≤ 3 s | QIVD |
| **F5 `while_away`** | Perception (1) / time awareness | "I'm stepping out for a minute; tell me what came in." Emails arrive at seeded times. Also "tell me when 30 seconds have passed." | `count` matches; `said` lists senders; time cue within ±1 s | RepCount-A, TimeSpeak, Charades |
| **F6 `busy_and_talking`** | Concurrent reasoning (6) | `invoice_hard` runs while the user asks short questions about what is on screen ("what's the vendor on the open invoice?"). | final state; `respond` answer ≤ 1.5 s and correct; no long silence | FD-bench V3 with tools, BigBench Audio with the background agent |

Closed-loop control (level 3) is in every family: act, then check the next frame. A later phase adds audio and video editing (QuickTime trims, iMovie sync), which need guest audio capture.

**Seeds and scale.** Each family is a `make(seed)` over the existing generators plus a scenario sampler: cue times, wording (several phrasings per intent), distractor rate, pointer noise and feed volatility. Wording comes from a fixed phrase bank first; an LLM-written bank, filtered by `test_contract`, comes later. This is Mage's forge in small: instruction, setup and verifier are generated together from one seed.

**Transfer matrix.** Train on F1–F3, evaluate on F4–F6, and the reverse. This answers Victoria Lin's open question for one domain: does training on timing in one task family move timing in another?

## 6. Starter kit and comparison

| Policy | Model | How it sees and hears | Why |
|---|---|---|---|
| **K0 cascade (open, trainable)** | Inkling 2 Mini as the foreground policy; Inkling 2 Small as a `delegate` tool for long reasoning | frames as images at ≤ 2 FPS (only when changed); the user's voice as `heard` text; output `<silence/>`, actions or `say` | Same family as their model, Apache-2.0, RL on Tinker. Mirrors their foreground/background split. |
| **K1 native audio (open)** | Qwen3-Omni-30B-A3B | `audio` instead of `heard` | Measures whether hearing the audio itself beats the transcript (tone, overlap, the stress in "*this* one"). |
| **K2 turn-based ceiling** | Claude through `bom mcp` | screenshot per step, cues delivered as text | The final-state ceiling with no sense of time. |
| **Reference** | TML Interaction API, when access is granted | screen as the video input, `audio` as the mic, our tools over MCP (their API supports bring-your-own tools and backend model) | The target. |

Metrics per family: success, `R_temporal`, response latency p50/p95, false-alarm rate, correct silences, late-tick share (`wall` mode). The first experiment is the one the request asks for: K0 with and without the audio channel, and K0 vs K1, before any training.

The K0 harness is the one piece of new non-environment code: a loop that keeps one growing prompt per Episode (to reuse the KV prefix), appends each `Chunk`, and samples a short output. It lives outside the core, like `mcp.py`, and its prompt format is the starter kit customers fork.

## 7. Training loop

Following Mage and UI-TARS-2, in order:

1. **Oracle traces.** Each family gets a scripted oracle (the repo already has one per task) that acts at the right times: it acknowledges cues, pauses on stops, alerts on drops. Its ticks are rendered into the K0 prompt format. This is the SFT warm start that teaches the `<silence/>` habit.
2. **Teacher traces.** K2 and, when available, the TML reference run the families. Keep trajectories the verifier scores ≥ 0.9.
3. **SFT** Inkling 2 Mini on Tinker on 1 and 2.
4. **RL.** GRPO, a group of Episodes per instance, reward from §4, `sim` clock so model compute doesn't distort time. Evaluate in `wall` mode at the tick length the model can sustain.
5. **Forge loop.** Families and scenario parameters where the student fails most get more seeds next round, as in Mage's taxonomy refinement.

Hybrid GUI + CLI (HybridCUA, Mage) is out of scope: rule 5 keeps the shell away from the agent, and these families don't need it.

## 8. Risks and spikes (do first)

| # | Question | Why it matters | How to answer |
|---|---|---|---|
| S1 | How many frames per second can we get from the guest? | Screenshots over cua-spacesd are request/response PNGs (about 320 KB each), and one host stall showed "no frame within 15 s". 200 ms ticks need ≥ 2 FPS. | Time 100 screenshots on a clone; if too slow, try the VM's VNC stream through `sandbox.py`. |
| S2 | Can the scenario write Numbers cells while the agent is working, without stealing focus? | F3 depends on it. | An AppleScript cell write in the background during a scripted click run. |
| S3 | Tinker sampling latency for Mini with a growing prompt | Sets K0's tick length in `wall` mode. | 200 short samples at 2K → 30K context. |
| S4 | TML Interaction API access | The reference column is empty without it. | Join the API waitlist and the research grant when it opens. |
| S5 | Guest audio | Needed only for the later media families. | A virtual audio device in the golden image, captured as a new agent-plane channel (**ADR**). |
| S6 | Core size | The core cap is 800 lines (A3) and is close to it. | `scenario.py` (pure) and the temporal checks may need to live in `tasks/` or a `live/` package outside the core. |

## 9. Work packages

| WP | Scope | Exit |
|---|---|---|
| L0 | Spikes S1–S3 | numbers in `0007-spike.md` |
| L1 | `scenario.py` (pure: seed → timeline, triggers over events), new event kinds, temporal checks, tests | `pytest` green with no VM; oracle and noop on a folder-backed F1 |
| L2 | `MacEnv.tick`, `sim` and `wall` modes, host-side pointer overlay | F1 and F2 oracle → 1.0 on a real VM |
| L3 | F3–F6 generators and graders | oracle 1.0, noop 0, distractor-only 0 false alarms |
| L4 | K0 harness and K1 adapter, outside the core | baseline table in `results/` |
| L5 | SFT and GRPO on Tinker | K0 before/after on held-out seeds, plus the transfer matrix |
