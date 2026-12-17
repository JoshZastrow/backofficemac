# Viewer gate 3: implementation spec (Overview, Traces, Replay, Config, Logs on marimo)

Status: **built** (2026-12-16). Version 2: the viewer is a marimo app. Version 1 planned gate 3 on the hand-built
page of gates 1–2 (commits df80dc1, 9d28c13). That page and its server are removed; Replay is rebuilt in marimo.

## 1. Purpose

1. `bom view` shows Episodes in five views: Overview, Traces, Replay, Config and Logs.
2. A researcher starts on Overview. Overview shows where to look.
3. The researcher selects a group or a failed check. Traces then shows the Episodes in it.
4. The researcher selects one Episode. Replay shows each action on its screenshot, with the checks, the exported table and the task inputs. Logs shows its events in order.
5. The researcher can ask a new question in the same app: `bom view --edit` opens the app as a notebook, and new cells use the same data.
6. The viewer reads files only. It does not write to an Episode. It does not start a VM. It never reads an answer key.

## 2. Terms

| Term | Meaning |
|---|---|
| Run | A folder of episode folders, for example `results/2026-12-16-invoice-hard-agents/`. Loose folders in the runs folder make one run, named **Local episodes**. |
| Episode | One attempt at one instance. The UI also calls it a **rollout**. |
| Row | The summary of one episode, used by all four views. |
| Scored | The episode has `reward` in `reward.json`. |
| Not scored | Masked, open (no `ended` event), not graded (ended, no `reward.json`), or unreadable. |
| Group | Episodes with the same run, task digest, policy and model. |
| Filter | A condition on row fields. All views use the same filters. |

## 3. Architecture

```
browser ──(marimo's own server, 127.0.0.1 only)──▶ viewer/app.py   marimo notebook: layout only
                                                     ├─ viewer/runs.py      pure: rows, select, sort, groups,
                                                     │                      overview, config, logs (+ row cache)
                                                     └─ viewer/records.py   one Episode: frames, actions, checks
                                                                            evidence, task inputs
files: <root>/**/events.jsonl · reward.json · transcript.jsonl · out.csv · shots/ · instance/ · <run>/run.json
```

1. `runs.py` and `records.py` are plain Python. They have no marimo import. Tests call them directly.
2. The cells in `app.py` only call `runs` and `records` and lay out the result. Helper functions for display (`marker`, `frame`, `fields`, `compare`) are `@app.function`s, so tests can import them.
3. marimo is an optional extra: `pip install 'backofficemac[view]'`. The environment itself stays without it.

## 4. Transport

1. `bom view` starts `marimo run viewer/app.py --host 127.0.0.1` in a child process. `--edit` starts `marimo edit` on a copy.
2. We write no routes and no frontend code. The browser and the marimo kernel talk over marimo's own connection.
3. The arguments go after `--`: `--path`, `--runs` (the runs folder) and `--cache` (a temporary folder for inputs made again). The app reads them with `mo.cli_args()`.
4. `?episode=<id>&action=N` opens Replay at that Episode and action (`mo.query_params()`).
5. PDFs are shown with `mo.pdf`; marimo serves them from the same loopback address.

## 5. Storage

1. The file system is the store. An Episode folder is the record (design rule 1).
2. `runs.py` keeps one cache in its module: folder → (signature, row).
3. A signature is the `(mtime_ns, size)` of `events.jsonl`, `reward.json` and `transcript.jsonl`.
4. **Reload** finds the Episode folders again and reads a folder again only if its signature changed.
5. The cache is not persistent. A restart starts with an empty cache.
6. The viewer uses no database. The 100 local Episodes read in 0.15 s with no cache and in 0.03 s with the cache.
7. If one root holds more than 10,000 Episodes, measure again before you add an index.
8. Inputs made again for a trimmed copy go to the `--cache` folder. `bom view` removes that folder when it stops.

## 6. Data model

### 6.1 Row (one for each episode)

| Field | Type | Source |
|---|---|---|
| `id` | str | `runs.ident(folder)`, 12 hex characters |
| `run` | str | the parent folder name; **Local episodes** for the configured runs folder |
| `name` | str | the folder name, the full episode ID |
| `task`, `seed`, `digest` | str, int, str | `episode_started` data; `digest` is null if absent |
| `policy` | str | `episode_started.policy`, else `agent` |
| `model` | str \| null | the `init` model in `transcript.jsonl`. **Unknown model** for an agent with no transcript. Null for a scripted policy |
| `group` | str | the group ID (6.2) |
| `actions` | int | the number of `tool_call` events |
| `agent_s` | float \| null | the last `tool_result` or `submit` minus `episode_started.at` (the same rule as `report.py`) |
| `total_s` | float \| null | `ended.at` minus (`episode_started.at` − `provision_s` − `setup_s`) |
| `started_at`, `last_event_at` | float | epoch seconds |
| `stop` | str \| null | the `ended` reason; null while open |
| `label` | str | the `reward.json` label, `masked`, `open`, `not graded` or `unreadable` |
| `reward` | float \| null | `reward.json` `reward`, not rounded; null if not scored |
| `failed` | list[str] | the names of the failed checks |
| `version`, `build`, `max_steps`, `deadline_s` | str, str, int, int | `episode_started` |

### 6.2 Group (one for each run, digest, policy and model)

| Field | Meaning |
|---|---|
| `id` | 8 hex characters, a hash of the key |
| `task`, `seed`, `policy`, `model`, `run` | the key, made readable |
| `n`, `scored` | the episodes, and the scored episodes |
| `mean`, `std`, `min`, `max` | from the scored rewards, unrounded: mean, population SD, min and max (`runs.stats`) |
| `status` | the text from the table below |
| `versions` | the distinct `version` values. `mixed: true` if there is more than one |

| Scored rewards in the group | `status` |
|---|---|
| Fewer than 2 | Insufficient samples |
| All 0 | All zero |
| All 1 | All passed |
| All equal, between 0 and 1 | Same partial reward |
| Other | Mixed rewards |

Rules:
- Compare rewards as unrounded floats.
- An episode with no digest gets its own group, named **No digest**.
- An agent episode with no transcript gets the model **Unknown model**. Do not compare models when one is unknown.

### 6.3 Overview

- `headline`: total, scored, mean, std, min, max, success, partial, fail, masked, open, not graded and unreadable.
- `groups`: sorted by `std` (highest first), then by `mean` (lowest first). Groups with no scored Episode go last.
- `failed_checks`: the check name and the number of Episodes that failed it, highest first.
- `archived`: one entry for each run folder that holds a `run.json`. It gives the archived totals and the number of episodes present. If fewer episodes are present than archived, it has `subset: true`.

### 6.4 Config

Config answers one question: inside each group (same task inputs, policy and model, the Episodes you compare), did every Episode run on the same version, build and limits? A difference between groups does not matter; a difference inside a group can change a score for reasons other than the agent.

- `groups`: each group of two or more Episodes, with `n` and, for each of `version`, `build` and `limits` (`"100 steps, 1200 s"`), each value's Episode count and the count with no value. `mixed` lists the settings with more than one value. Mixed groups come first.
- `single`: the number of groups with one Episode. They have nothing to compare, so they are only counted.
- `mixed`, `missing`, `distinct`: per setting, the mixed groups, the Episodes with no value and the values across all Episodes.

### 6.5 Logs (one episode)

- `events`: for each event, `seq`, `at`, `t` (seconds from start), `kind`, `summary`, `ok`, `error` and `action` (the action number for `tool_call` and `tool_result`).
- Also `stop` and `partial_line`.

### 6.6 Filters and sorts

Filters:
- The keys are `run`, `task`, `seed`, `policy`, `model`, `label`, `stop`, `check` (a failed check name) and `group`.
- A key can have several values: the values are then OR. Different keys are AND.
- The values are compared as exact strings. They are never used as paths.
- An unknown key raises `ValueError`.

Sorts (`runs.sort`): `stream` (the default: `started_at`, newest first), `reward_asc`, `reward_desc`, `total_desc` and `group`. In the reward sorts, rows with no reward go last. The Traces table opens in `stream` order; its column headers sort it again.

## 7. Functions the app calls

| Function | Gives |
|---|---|
| `runs.rows(paths, runs_dir)` | one row (6.1) for each Episode folder at or under the paths |
| `runs.select(rows, filters)` | the rows that match (6.6) |
| `runs.sort(rows, key)` | the rows in order (6.6) |
| `runs.overview(rows)` | Overview (6.3), with `runs.groups` (6.2) and `runs.archived` |
| `runs.config(rows)` | Config (6.4) |
| `runs.logs(folder)` | Logs (6.5) |
| `records.sources(folder, runs_dir, cache)`, `records.load(folder, src)` | one Episode for Replay (section 8a) |
| `records.document(src, i)` | task input file i, only from `instance/guest/` |

## 8. Interface

1. **Header:** the title, "N of M Episodes from <folder>", and **Reload**.
2. **Filter bar:** one multiselect each for run, task, seed, policy, model, label, stop and failed check. All views use them.
3. **Navigation:** tabs for Overview, Traces, Replay, Config and Logs. The tab bar is made once, so a change in a view does not move you to another tab. The app opens on Replay when it has one Episode or an `?episode=` query; else on Overview.
4. **Overview:**
   - Tiles: Scored ("7 of 9"), Mean reward, SD (population), Success, Fail, and Partial, Masked and Open when not zero.
   - Groups table: group · task · seed · policy / model · scored · mean · SD · range · status · versions ("⚠ Mixed (3)"). Selecting groups narrows Traces.
   - Failed checks table: check · episodes. Selecting checks narrows Traces.
   - One box for each archived `run.json`: "9 archived, 9 present", with a warning when only a subset is present.
5. **Traces:** a table, newest first, with search and column sort: episode · kind · task · seed · group · model · actions · agent time · stop (`open` while running) · label · reward. Selecting one row opens it in Replay and Logs.
6. **Replay:** see 8a.
7. **Config:** one verdict (⚠ *k of n groups mixed settings inside the group*, or ✓ *Comparable*); one line with the values across all Episodes and what was not recorded; one table with a row per group and a column per setting. A cell shows the one value, **⚠ N versions** on a tinted background, or **not recorded** in gray. Selecting a group lists its Episodes with their settings.
8. **Logs:** "N events · stopped: <reason>", then a table: seq · t (s) · kind · action · result (✓ or ✗ error) · summary. The action number is the number to choose on Replay's slider.
9. **Accessibility:** every status has text and a symbol (✓, ✗, ⚠, ✎), not color only.

## 8a. Replay

The marimo Replay must do everything the gates 1–2 page did.

1. A header: the Episode, task, seed, model, package version, where its frames come from ("Full record from the runs folder", or "N of M frames in this copy"), the label and reward, why it stopped, and a note when a partial last line was skipped.
2. An **Action** slider (0 is the first screen) and a **Before / After** switch (After first, as before). Arrow keys, Home and End move the slider after you select it.
3. **Play** shows one frame every 1.5 s (Speed: 0.5 s to 3 s). It skips frames that the copy does not hold, and it stops at the last action. **←** and **→** step one action. **‹ Previous frame** and **Next frame ›** go to the nearest frame the copy holds. **Last action** goes to the end.
4. The action line: "Action n of N · `name` arguments", then ✓ ok or ✗ error with its first line, the time and the frame file.
5. The screenshot takes 70% of the width. On **Before**, an SVG marks where the action acted: a dot for a click, a line for a drag, an arrow for a scroll, a box for a zoom. Select the screenshot to see it at full size; Esc closes it. A frame that the copy does not hold says "not retained"; an action with no screenshot says so.
6. Beside it, in the other 30%, tabs made once for each Episode:
   - **Actions (N):** every action with its time, arguments, ✓ or ✗ error, and ▣ when the copy holds its frame. Select one to show it.
   - **Checks (k of n):** the label and reward; then each check, failed checks first: ✓ Pass or ✗ Fail, its name, the grader's detail, the record's starting row beside its exported row (changed values marked ✎), notes for a missing row, and the input documents named after the record (PDFs shown in the page).
   - **Output:** the rows missing from the export, then `out.csv` as a table.
   - **Task:** task and seed, where the inputs come from, the instruction, the task digest, package version, image, the action count, step limit and frame count, and every input file.
7. Expected values from the answer key are never shown.
8. Not kept from the gates 1–2 page: the address does not follow the slider (`?episode=&action=` opens a position but is not updated), and the arrow keys work on the selected slider, not on the whole page.

## 9. How a user uses the viewer

1. **Start.** Run `bom view results/2026-12-16-invoice-hard-agents`. The browser opens on Overview.
2. **Headline.** The tiles show "7 of 9" scored, mean 0.095, SD 0.233, 1 partial, 6 fail and 2 masked.
3. **Groups.** The table puts seed 1 first: "Mixed rewards", 0.00 – 0.67, "⚠ Mixed (3)". Seed 0 says "Insufficient samples", 1 of 3 scored, "⚠ Mixed (2)". Seed 2 says "All zero".
4. **Open a group.** Select seed 1's group, then open **Traces**. It shows the 3 seed 1 Episodes.
5. **Sort.** Select the **reward** column header. The partial Episode (0.667) comes first or last.
6. **Replay.** Select that Episode and open **Replay**. It shows the first screen, 100 actions, and "Full record from the runs folder".
7. **Step.** Select the slider and push →. Action 1 is `left_click [865, 737]`, with a dot at that point.
8. **Check.** In Checks, `fix credit INV-5179` shows Amount 7256.87 → 6531.19 ✎. `fix missing INV-8364` says "not in the starting table; row missing from the export"; open **INV-8364.pdf** to read the scanned invoice.
9. **Config.** Open Config. It flags seed 1's group with **⚠ 3 versions** and shows one limit: 100 steps, 1200 s.
10. **Logs.** Open Logs. Seq 48 is "✗ error" for action 24.
11. **Ask a new question.** Run `bom view results/2026-12-16-invoice-hard-agents --edit`, press Run all, and add a cell, for example `[r["agent_s"] for r in shown]`.

Facts checked against the run files on 2026-12-16:
- 9 Episodes: seeds 0, 1 and 2, three each, all `claude-opus-5-5`.
- One limit: `max_steps 100, deadline_s 1200`. One build: build 2.
- Seed 1 has 3 versions (`v0.2.0`, `-1-g3728410`, `-dirty`); seed 0 has 2; seed 2 has 1.
- Rewards: seed 1 is 0.667, 0 and 0; seed 0 is 0 plus 2 masked; seed 2 is 0, 0 and 0.
- The archived `run.json` gives n 7, mean 0.095, SD 0.233.

## 10. Rules for numbers

1. Compute every aggregate from the selected scored episodes. Do not average averages.
2. Use the population SD and unrounded values. Round to 3 decimals only for display.
3. Show each denominator, for example "7 of 9 scored".
4. Keep masked, open, not-graded and unreadable episodes out of reward denominators.
5. Keep scored zeros in them, including `tampered` and `sandbox_lost`.
6. pass@k, time by phase and episodes per hour are gate 5 (Metrics).

## 11. Tests

`tests/test_viewer_runs.py`:

| Test | Checks |
|---|---|
| `test_overview_matches_run_json_for_the_nine_episode_run` | 9 Episodes, 7 scored, 2 masked, 6 fail, 1 partial, mean 0.095, SD 0.233, the same as `run.json` |
| `test_group_status_text_for_each_case` | the 5 statuses, with unrounded equality (0.1 + 0.2 is not 0.3) |
| `test_groups_key_by_run_digest_policy_and_model` | seed 1 is first, 3 of 3 scored, mixed versions; no digest gives its own group; no transcript gives Unknown model; a scripted policy has no model |
| `test_filters_recompute_from_the_selected_episodes` | seed=1 gives 3 scored, mean 0.222, SD 0.314; one key is OR, two keys are AND; an unknown key fails |
| `test_not_scored_episodes_stay_out_of_denominators` | masked, open, not graded and unreadable are out; tampered 0 and sandbox_lost 0 are in |
| `test_traces_sorts` | stream, reward ↑ and ↓ (no reward last), total time ↓, group; an unknown sort fails |
| `test_open_episode_has_no_stop_and_a_last_event_time` | no `ended` gives stop null, label `open`, and the last event time |
| `test_archived_run_json_is_reported_apart_for_a_subset` | 3 of 9 folders with `run.json` give `subset` and 9 archived, 3 present |
| `test_config_flags_settings_that_differ_inside_a_group` | seed 1: one group of 3, mixed versions only, 1 limit; flagged groups first |
| `test_logs_number_actions_and_mark_errors` | seed 1: 202 events; seq 48 is the only error, action 24, the same as seq 47's call; `ended` is last |
| `test_row_cache_reads_a_folder_again_only_when_it_changes` | a second call reads no file; after a line is added, the row is read again |
| `test_filter_values_are_never_paths` | `run=../..` matches no row |
| `test_marker_draws_where_the_action_acted` | dot, line and box in screenshot pixels; nothing for typing |
| `test_previous_and_next_frame_skip_frames_the_copy_does_not_hold` | the frame buttons and Play skip frames a trimmed copy does not hold, both ways, and stop at the ends |
| `test_the_notebook_runs_every_cell` | the app runs as a script on seed 1: the Episode opens with 100 actions, on Replay, at the first screen, After, not playing |

Also: `tests/test_viewer.py` (the reader: pairing, frames, evidence, inputs, answer keys never read) stays green, and the 800-line core test stays green (`viewer/` is outside the core).

## 12. Implementation

| File | Job |
|---|---|
| `src/backofficemac/viewer/runs.py` | new, pure: sections 5–7 |
| `src/backofficemac/viewer/app.py` | new, the marimo app: section 8 |
| `src/backofficemac/viewer/records.py` | unchanged |
| `src/backofficemac/viewer/server.py`, `viewer/static/` | removed |
| `src/backofficemac/cli.py` | `bom view [PATH] [--port N] [--no-open] [--edit]` starts marimo; it says how to install marimo when it is missing |
| `pyproject.toml` | optional extra `view = ["marimo"]`; marimo in the dev group for tests |

## 13. Verification

1. `uv run pytest` passes.
2. `bom view results/2026-12-16-invoice-hard-agents --no-open`: section 9, steps 1–10, in a browser. The server listens on 127.0.0.1 only.
3. `bom view <one episode>` opens on Replay.
4. `bom view --edit` writes `./bom_view.py` (once) and opens it in marimo's editor on 127.0.0.1, with marimo's access token.

## 14. Not in gate 3

These come later:
- **Gate 4:** Compare two Episodes, follow a running Episode live, Transcript and Timeline views.
- **Gate 5:** Metrics (pass@k, phases, Episodes per hour, cost), Report, the usage page and a test from a clean install.
