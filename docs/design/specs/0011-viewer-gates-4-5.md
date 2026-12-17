# Back Office Mac viewer — Gates 4 and 5

**Status** — Implementation specification, revision 2 (marimo). Target release 0.4.0.
**Scope** — Compare two Episodes, follow a live Episode, verify a finding and measure a Run.
**Writing convention** — ASD-STE100 style. Product names, data fields and UI labels retain their original form.

Revision 1 targeted 0.2.1 and the hand-built local server. That server was removed when the viewer moved to marimo ([spec 0010](0010-viewer-gate3.md)). This revision keeps the goals, the data rules and the acceptance values. It replaces the routes, the HTTP contract and the browser refresh controller with functions and marimo cells.

## 1. Baseline and boundaries

Start from release 0.3.0. It is on `main` and `prototype` and is tagged `v0.3.0`. `bom view` runs one marimo app, [viewer/app.py](../../../src/backofficemac/viewer/app.py), on 127.0.0.1. Two readers supply its data: [viewer/runs.py](../../../src/backofficemac/viewer/runs.py) (one row per Episode, groups, filters, logs) and [viewer/records.py](../../../src/backofficemac/viewer/records.py) (one Episode: actions, frames, checks, export, task inputs). Gates 1 to 3 (Overview, Traces, Replay, Config, Logs) work and have tests.

| Term | Definition |
| --- | --- |
| Run | A set of Episodes. |
| Instance | One Task with one seed. The digest identifies the generated content. |
| Episode | One attempt on an Instance. Its folder contains the recorded evidence. |
| Action | One `tool_call` in event order. Action 1 is the first call. Position 0 is the initial screen. |
| Frame | One recorded screenshot. Its number can differ from the action number. |
| Cursor | The selected action position and screen side, **Before** or **After**. |
| Check | One named Grade result with a Boolean outcome and a detail string. |
| Masked | The Episode has no score. Exclude it from reward calculations. |
| Phase | The read state of one Episode: open, grade pending, complete or source error. |

**Input boundary.** Read only the folders the operator gives to `bom view`, and the full copy of a trimmed Episode in the runs folder. A report reads only its own Episode folder in its own Run. Reject an Episode name with a path separator, and a frame path that is not `shots/NNNN.png`.

**Output boundary.** Do not write into Episode folders. Write thumbnails and regenerated task inputs only to the cache folder that `bom view` makes. Do not show answer keys, oracle files, raw client logs or shell access.

**System boundary.** Do not start a VM or execute a recorded action. Do not change the grader, collection, training loop or event schema. Keep the core size test. Load all assets from this Mac.

## 2. Components

| Component | Function | Responsibility |
| --- | --- | --- |
| CLI | `cli.view(paths, …)` | Take zero, one or two paths. For two, check both digests before marimo starts. Pass `--compare`. |
| Episode reader | `records.read`, `records.load`, `records.phase` | Read a JSONL file that is being written. Return actions, frames, checks, end state and phase. |
| Transcript and Timeline | `records.transcript`, `records.timeline` | Link transcript calls to actions. Give the points to draw against elapsed time. |
| Comparison | `compare.pair`, `first_action`, `checks`, `first_check`, `mixed` | Refuse pairs that cannot be compared. Find the first difference. |
| Report verifier | `cite.find`, `cite.verify` | Give a status, a reason and an evidence target for each citation. |
| Metrics | `runs.metrics` | Wrap [report.py](../../../src/backofficemac/report.py)'s `report()` for the selection. Add the counts that each number uses. |
| App | `viewer/app.py` | Lay out the data. Keep the cursor in `mo.state`. Hold no data rule of its own. |

All functions above are pure apart from reading files. Tests call them without a browser and without a VM.

### 2.1 Source records

Use the [Episode contract](../../manual/records.mdx) and [event definitions](../../../src/backofficemac/episode.py).

| Source | Required data | Rule for missing or incomplete data |
| --- | --- | --- |
| `events.jsonl` | `schema=bom.event/1`, integer `seq` from 0, Unix seconds `at`, `kind` and object `data` | Read complete lines in order. Keep the records before the first invalid complete line. Report its line number as a source error. Leave a final line without a newline for later unless it is already whole JSON. |
| `episode_started` | `task`, `seed`, `digest`, `deadline`, `max_steps`. Read optional `policy`, `version`, `build`, `provision_s` and `setup_s`. | A start failure can produce only `ended`. Show its reason. Refuse comparison without a digest. |
| `tool_call` and `tool_result` | Call name and JSON arguments. Result `ok`, optional `shot` and `error`. | Keep a call without a result. Show **no result yet**. |
| `ended` | `reason` and optional `collect_s` | Keep the end reason separate from the Grade. |
| `shots/0001.png` and referenced PNG files | Initial screen and available result images | Tell a missing file (**not retained in this copy**) from a call that returned no image (**returned no screenshot**). |
| `transcript.jsonl` | Optional `init`, `text`, `call` and `end` records | Keep source order. Show **Transcript unavailable** if absent. Event replay stays available. |
| `reward.json` | Scored form has `digest`, `reward` in [0, 1], `label` and `checks[]`. Each check has `name`, `ok` and `detail`. Masked form has `masked` and may include `digest`. | A Grade whose digest differs from the Episode's is a source error. A half-written Grade is **Grade pending**. Never show an absent score as zero. |
| `out.csv` | Exported UTF-8 table with a header | Show the table. Do not infer absent rows from a failed read. |
| `run.json` | Optional archived summary | The viewer does not read it. Metrics come from the Episode folders. |

### 2.2 Functions

| Function | Returns |
| --- | --- |
| `records.read(path)` | `(records, partial, bad_line)`: the records before the first bad complete line, whether a final line waits for more bytes (a split UTF-8 character included), and the number of the first bad complete line or `None`. |
| `records.load(folder, src)` | The Episode: `header`, `actions` (each with `n`, `t`, `name`, `args`, `ok`, `error`, `before`, `after`, `crop`, `after_kept`, `result_t`), `frames`, `end` (with `collect_s`), `reward`, `output`, `task`, `evidence`, `partial_line` and `bad_line`. |
| `records.phase(ep)` | `open`, `grade pending`, `complete` or `source error`. |
| `records.transcript(folder, ep)` | Transcript entries in order, each with action number `n` or `None`. `None` when the file is absent. |
| `records.timeline(ep)` | `(points, backwards)`: one point per call, result, error, collection and end, each with its action number; and whether the clock ran backwards. |
| `compare.pair(a, b)` | `None`, or the reason the two Episodes cannot be compared. |
| `compare.first_action(a, b)` | The first action number where the two differ, or `None`. |
| `compare.checks(ra, rb)` / `first_check` | Each check in both Grades with `a`, `b` and `differ`; the name of the first difference. |
| `compare.mixed(a, b)` | The names of the fields that differ: `version`, `build`. |
| `cite.verify(md)` | `{title, markdown, run, episode, errors, citations: [{id, kind, status, reason, target}], totals}`. A target is `{episode, view, n, side}` (or `check` for a check), or `None`. |
| `runs.metrics(rows)` | `{scope, rewards, pass_at_k, phases, throughput, cost}`, each with its counts. |

## 3. Gate 4 — Compare and follow live

### 3.1 Compare two Episodes

1. Run `bom view EPISODE_A EPISODE_B`, or select an Episode and use **Compare with** on the Compare tab. The list shows only Episodes with the same digest.
2. The CLI reads both start records. It refuses the same Episode twice, a missing digest and different digests. It prints `bom view: cannot compare: <reason>` to standard error and exits with code 2.
3. Show each version and build. Show **Mixed version** or **Mixed build** if the recorded values differ.
4. Use one cursor from 0 to the larger action count. The slider, ←, →, **Last action**, Play and Before/After move both panes.
5. `?compare=idA,idB` opens a pair.

The cursor uses action order. It includes `wait` and `submit`. Never align the panes by PNG number, client turn or elapsed time.

| Condition | Required behavior |
| --- | --- |
| Cursor exceeds a finished Episode | Keep its last screen visible. Show **Ended after action N**. |
| Cursor exceeds an open Episode | Show **Waiting for action N**. Keep the shared cursor. |
| After image exists | Use the shot from the matching result. Use the prior observation for **Before**. |
| Missing image | Show **not retained in this copy** for a missing file. Show **returned no screenshot** for an absent observation. |
| Prior observation is a crop | Draw no pointer on it. Never place a full-screen coordinate on a crop. |

**First different action.** Compare the tool name and the arguments at each position. Sort object keys at every level (`json.dumps(args, sort_keys=True)`). Keep array order, types, text and coordinates. Ignore times, result text and frame paths. Return the first unequal position. If the shorter trace is a whole prefix and has ended, return the first extra action. If the shorter Episode is open, return `None` and wait for more data. Return `None` for identical traces. The button is disabled while the answer is `None`.

**First different check.** Match checks by name. Use the first Grade's order, then names found only in the second. Compare presence, `ok` and `detail`. A missing check is different from a failed check. A repeated name is **ambiguous**. The button is disabled until both Grades have checks. It marks the check with ▶ in the check table and keeps the current action.

Both panes read their files again on the same change, so the pair is always from one read.

### 3.2 Follow live

**Follow live** is a switch. It shows while the open Episode, or either Compare pane, is not complete. While it is on, a 2-second `mo.ui.refresh` timer compares each open folder's `runs.signature` (size and modification time of `events.jsonl`, `reward.json` and `transcript.jsonl`). On a change it reads the folder again and selects the newest action.

| Phase | Condition | Viewer state |
| --- | --- | --- |
| Open | No complete `ended` event | **open: still running**. The timer runs. |
| Grade pending | `ended` and no whole Grade | **grade pending**. The end reason shows. The timer runs. |
| Complete | `ended` and a whole scored or masked Grade | Checks and score show. The timer stops. |
| Source error | An invalid complete line, or a Grade for other task inputs | The records before the error show, with the line number. |

1. `records.read` defers an incomplete final line, a split UTF-8 character included. It never shows a half record.
2. A Grade can arrive before `ended`. The phase stays open until both exist.
3. A move by the user (slider, buttons, Actions list, Transcript, Timeline, Filmstrip) turns following off. Only the switch turns it on again.
4. The timer never starts Play. With following off, the view reads files again only on **Reload**.

### 3.3 Transcript, Timeline and Filmstrip

These are tabs beside the screen in Replay.

| View | Display | Selection rule |
| --- | --- | --- |
| Transcript | Model text, calls with JSON arguments, results and errors, in source order. All text is escaped. | A call links to an action only if its result names exactly one frame, and exactly one action with the same tool returned that frame. Other entries have no link. |
| Timeline | A clickable chart of calls, results, errors, collection and end against seconds from the start. A note shows if the clock ran backwards. | A click selects the nearest point and shows its action on **After**. |
| Filmstrip | Thumbnails of the first screen and each retained frame in action order. A gap shows **… N not retained …**. A zoom frame shows **crop**. | A button shows that action on **After**. Position 0 is the first screen. |

Use the event log for the action count. A client can record a refused call or a final `submit` that the server never ran. Do not pair the two logs by line number.

## 4. Gate 5 — Report and Metrics

### 4.1 Report package

The pair below is in `results/2026-12-16-invoice-hard-agents/reports/`. This folder is beside the Episode folders. Episode discovery skips it because it has no `events.jsonl`.

- `inv-8364.md` contains the finding.
- `inv-8364.citations.json` contains its four references.

```markdown
# INV-8364 is absent from the export

The agent entered INV-8364 on action 100 [1].
The final screen shows a row for Foxglove Catering [2].
The exported table does not contain INV-8364 [3].
The grader marked the row missing and awarded 0.67 [4].

The Episode reached its action limit. The cause of the difference is unknown.
```

SHA-256 is over the original file bytes.

```json
{
  "schema": "bom.citations/1",
  "run": "2026-12-16-invoice-hard-agents",
  "episode": "invoice_hard-1-89452f33",
  "digest": "7319c128b6f1e0c3d526ce43543ca92826b445db585f01a501ceb22d08d5a94a",
  "citations": [
    {
      "id": "1", "kind": "call", "seq": 199,
      "name": "type", "field": "data.args.text", "contains": "INV-8364"
    },
    {
      "id": "2", "kind": "frame", "seq": 200,
      "shot": "shots/0100.png",
      "sha256": "323000ce95bd5f19430f123f32e3b177d95211462cff43d11d32f858fb878989"
    },
    {
      "id": "3", "kind": "export", "column": "Invoice #",
      "predicate": "absent", "value": "INV-8364",
      "sha256": "c91ceeac36030e329c6c28c26176d0d358b6fd2837f1f200c983e42493bc7df1"
    },
    {
      "id": "4", "kind": "check", "name": "fix missing INV-8364",
      "ok": false, "detail": "row missing", "reward": 0.6666666666666666
    }
  ]
}
```

**Verification (`cite.verify`)**

1. Check the schema, unique citation IDs and that each citation has exactly one marker.
2. Find the Episode in the report's own Run. Compare the task digest before any content.
3. Check each citation with its own source: the call field at that sequence number, the frame reference and hash, the table hash and predicate (exact field matches, one matching column header), or the Grade fields.
4. Show a status beside each marker (`[1 ✓]`) and the totals above the finding.
5. Check again when the user selects the Report tab or presses **Reload**. Never change the evidence or the stored hashes.

| Status | Decision | Evidence shown |
| --- | --- | --- |
| **Verified** | The identity and all tests agree. | The call (**Before**), the result frame (**After**), the exported table or the named check. |
| **Changed** | A readable source contradicts a stored value, hash or identity. | The difference in the reason. |
| **Unavailable** | A source is missing, unreadable, ambiguous or unsafe. | The reason only. No other evidence takes its place. |

A different digest gives **Changed**. A missing digest gives **Unavailable**. A matching image hash proves the file. A person must confirm what the image shows.

The Report tab escapes the markdown, so raw HTML shows as text. Links and images show only their words. Selecting a citation shows its evidence on the same tab. **Open in Replay** moves Replay's cursor to that evidence.

### 4.2 Metrics and denominators

The Metrics tab uses the same filters as Traces. Each number shows the count it uses. An empty number shows **—** and the reason.

| Measurement | Calculation and display |
| --- | --- |
| Reward distribution | Scored Episodes in three bins: zero, partial and one, each with its share. A tampered or lost-sandbox zero is a score. |
| Mean and spread | Arithmetic mean and population standard deviation of raw scores, with scored `n`. |
| pass@k | `bom report`'s groups: agent attempts per task and seed. Show `n` scored attempts, `c` scores equal to 1 and pass@k for each `k` from 1 to `n`. Scripted policies are not in it. |
| Phase times | p50 and p95 in seconds with the count for each phase. Nearest rank. A missing measurement leaves only its own phase. |
| Episodes per hour | Merge overlapping spans (start minus provision and setup, to `ended`). Leave out isolated spans and gaps. 3600 × overlapping Episodes ÷ merged busy seconds. Show the busy seconds and the isolated count. With no overlap, show **No overlapping Episodes**. |
| Cost | Sum of transcript `end.cost_usd`. Show USD total, known count and selected count. No known cost is not $0 known. |

`pass@k = 1 − C(n − c, k) / C(n, k)`, and 1 when `n − c < k`.

Episodes that are still open, or whose files cannot be read, are counted as excluded and left out of `report()`.

## 5. Build sequence and tests

| ID | Built | Test |
| --- | --- | --- |
| 4.1 | CLI two-path check, exit code 2 | `test_viewer_compare.py::test_bom_view_refuses_…` |
| 4.2 | `compare.py` | Key order, unequal coordinates, missing and repeated checks, identical traces, uneven lengths, open against ended, the seed 1 pair. |
| 4.3 | Compare tab, one cursor | Notebook run with `--compare`; browser walkthrough. |
| 4.4 | Transcript, Timeline, Filmstrip | `test_viewer_live.py` (links, timeline points); browser walkthrough. |
| 4.5 | `records.read`, `records.phase`, Follow live | The timed procedure below; a split UTF-8 character, a bad complete line, a Grade for other inputs, a Grade before `ended`. |
| 5.1 | `cite.py` and the report package | `test_viewer_cite.py`: all four Verified, a changed byte, a removed frame, a changed table, a different and a missing digest, marker errors, unsafe paths. |
| 5.2 | `runs.metrics` and the Metrics tab | The values in 5.2; no scores, unknown cost, an Episode on its own, an empty selection. |
| 5.3 | Usage page | Given to the documentation session (section 6.1). |
| 5.4 | Clean install | Section 6.2. |

### 5.1 Timed Gate 4 test

`test_viewer_live.py` copies an Episode and writes its files step by step. It calls the reader after each step.

| Step | Write | Required result |
| --- | --- | --- |
| 1 | Events through result 3. | Phase **open**. No partial line. The file signature is recorded. |
| 2 | The first 25 bytes of call 4. | The signature changes. Phase **open**. The action count does not change. The partial line is reported. |
| 3 | The rest of call 4, and result 4. | One more action, exactly once. Its result is ok. |
| 4 | `ended` with `collect_s`. | Phase **grade pending**. `collect_s` is read. |
| 5 | The first 30 bytes of the Grade. | Still **grade pending**. No reward. Never zero. |
| 6 | The whole Grade. | Phase **complete**. The reward agrees with the file. |

The browser check does the same on a running app: Follow live shows the newest action, a half line does not show, ← pauses following, the switch resumes it, `ended` shows **grade pending**, and the Grade shows the score and stops the timer.

### 5.2 Recorded acceptance data

Use [the committed Run](../../../results/2026-12-16-invoice-hard-agents/run.json).

| Test | Expected result |
| --- | --- |
| Gate 4, seed 1 | Same digest. Sorted scores 0, 0, 2/3. Mean 0.222. Population standard deviation 0.314. **Mixed version** shows. |
| Gate 4, seed 1 pair | `89452f33` and `cb2fcea1` in that order. First different action 1. First different check `fix credit INV-5179`. Two checks differ. |
| Gate 4, seed 2 | Same digest within the seed. Scores 0, 0, 0. Mean and spread are zero. |
| Gate 4, cross-seed pair | Seed 1 against seed 2 is refused. |
| Gate 5, whole Run | Nine Episodes. Seven scored. Two masked. Six zeroes. One partial. Mean 0.095. Population standard deviation 0.233. |
| Gate 5, pass@k | Seed 0 has one scored attempt. Seeds 1 and 2 each have three. All pass@k values are zero. |
| Gate 5, phase p50 / p95 | Provision 48.747 / 75.219 s (9). Setup 31.537 / 46.617 s (9). Agent 342.202 / 558.656 s (9). Collection 6.412 / 9.040 s (7). |
| Gate 5, throughput | Seven overlapping Episodes in 1550.2 busy seconds. Two isolated Episodes. 16.3 Episodes/hour. |
| Gate 5, cost | USD 6.0932 known for 7 of 9 Episodes. |

## 6. Documentation, distribution and release

### 6.1 Usage page

1. The page is `docs/manual/viewer.mdx`, title **View Episodes**.
2. Add `manual/viewer` after `manual/records` in the **Guides** group of [docs.json](../../docs.json).
3. Use generic product terms. Name no vendors in text, examples or images.
4. Document opening, comparison, following and pausing, evidence verification and metric denominators.
5. Explain missing frames, partial scores, masked Episodes and delayed Grades.
6. The documentation session owns these files. Give it the page and the navigation change.

### 6.2 Clean install test

1. Build the candidate with `uv build --wheel` from the release commit.
2. Download the candidate's runtime dependencies into a local wheel folder.
3. Copy the example Run and its report package outside the checkout. Record their hashes.
4. Make a new virtual environment. Install from the wheel folder only (`--no-index`), with an empty cache.
5. Start the installed `bom view` on the copy, outside the checkout, with `--no-open`.
6. In a new headless browser, play frames, compare the seed 1 pair, open the four citations and the Metrics tab.
7. Record every request in the browser. Fail the test for a request to a host other than 127.0.0.1 or a missing asset.
8. Stop the server. Compare the hashes of the copy with the recorded hashes.

### 6.3 Release v0.4.0

Publication is separate from the gates. Ask before each step that leaves this Mac.

1. Set `project.version` to `0.4.0` in [pyproject.toml](../../../pyproject.toml).
2. Set the default `BOM_REF` to `v0.4.0` in [install.sh](../../../install.sh). Keep the override.
3. Update the version badge in [README.md](../../../README.md).
4. Update the extension manifest version and repack its bundle, so that `test_extension_bundle_matches_its_source` passes.
5. Run the repository tests and the clean install test on the candidate.
6. Commit. Check `git log origin/main..HEAD` for commits that are not yours. Push to `main` and `prototype`.
7. Tag the tested commit `v0.4.0` and push the tag. The default installer points to the tag only after it exists.
8. Confirm `bom view --help` from the public installer.

Do not move an existing tag or force a branch update. If a check fails, stop publication at that step.
