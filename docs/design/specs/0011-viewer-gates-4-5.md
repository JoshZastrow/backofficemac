# Back Office Mac viewer — Gates 4 and 5

**Status** — Implementation specification. Target release 0.2.1.
**Scope** — Compare two Episodes, follow a live Episode, verify a finding and measure a Run.
**Writing convention** — ASD-STE100 style. Product names, data fields and UI labels retain their original form.

## 1. Entry conditions and boundaries

Start with the viewer from Gates 1 to 3. Keep the existing CLI, reader, local server and replay controls. Check local commits `df80dc1` and `9d28c13` before implementation. The remote baseline for this specification is `prototype` at `afdd81b`. It does not contain those two commits.

The contracts below specify required behavior. The route names are proposals. Map them to the existing handlers first. Keep compatible routes. Do not create a second server or a second event parser.

| Term | Definition |
| --- | --- |
| Run | A set of Episodes. |
| Instance | One Task with one seed. The digest identifies the generated content. |
| Episode | One attempt on an Instance. Its folder contains the recorded evidence. |
| Action | One `tool_call` in event order. Action 1 is the first call. Position 0 is the initial screen. |
| Frame | One recorded screenshot. Its number can differ from the action number. |
| Cursor | The selected action position and screen side, `before` or `after`. |
| Check | One named Grade result with a Boolean outcome and a detail string. |
| Masked | The Episode has no score. Exclude it from reward calculations. |
| Revision | An opaque identifier for one consistent read of the source files. |

**Input boundary.** Read only the folders the operator selects. Use the existing local server on loopback. Allow only registered Episode IDs and artifact IDs. Reject absolute paths from clients, parent traversal, symlink escapes and unknown selectors.

**Output boundary.** Render data in the browser. Read report files from a separate report directory. Do not write into Episode folders. Keep cursor state in the browser. Do not expose answer keys, oracle files, raw client logs or shell access.

**System boundary.** Do not start a VM or execute a recorded action. Do not change the grader, collection procedure, training loop or event schema. Keep the existing core size test. Use local assets for all views.

## 2. Components and data contracts

| Component | Input | Output and responsibility |
| --- | --- | --- |
| CLI and local server | Zero, one or two paths | Register sources. Validate the pair. Open the correct view. Serve local assets and data. |
| Episode reader | Episode files and last accepted revision | Return ordered actions, frame references, transcript entries, end state and Grade. |
| Comparison and replay controls | One or two Episode snapshots | Maintain one cursor. Display differences, Transcript, Timeline and filmstrip. |
| Refresh controller | Timer, revision and cursor mode | Read changes. Retain a paused selection. Reject stale responses. |
| Report verifier | Markdown, citation index and source records | Return a status, a reason and an evidence target for each citation. |
| Metrics adapter | Current selection and completed records | Return counts, measurements, units and denominators. Reuse [report.py](../../../src/backofficemac/report.py). |
| Package and manual | CLI, static assets, example and usage page | Supply an offline wheel and a documented procedure. |

Use these as responsibility boundaries. A component can be a function in an existing module.

### 2.1 Source records

Use the [Episode contract](../../manual/records.mdx) and [event definitions](../../../src/backofficemac/episode.py).

| Source | Required data | Rule for missing or incomplete data |
| --- | --- | --- |
| `events.jsonl` | `schema=bom.event/1`, integer `seq` from 0, Unix seconds `at`, `kind` and object `data` | Read complete lines in sequence order. Keep the valid prefix. Report the first invalid complete line. |
| `episode_started` | `task`, `seed`, `digest`, `deadline`, `max_steps`. Read optional `policy`, `version`, `build`, `provision_s` and `setup_s`. | A start failure can produce only `ended`. Show its reason. Disable comparison without an identity. |
| `tool_call` and `tool_result` | Call name and JSON arguments. Result `ok`, optional `shot` and `error`. | Keep a call without a result. Mark it pending until a result or an end event arrives. |
| `ended` | `reason` and optional `collect_s` | Preserve the end reason separately from the Grade. A missing end event does not prove activity. |
| `shots/0001.png` and referenced PNG files | Initial screen and available result images | Distinguish a missing file from a call that returned no image. |
| `transcript.jsonl` | Optional `init`, `text`, `call` and `end` records | Preserve source order. Show **Transcript unavailable** if absent. Keep event replay available. |
| `reward.json` | Scored form has `digest`, `reward` in [0, 1], `label` and `checks[]`. Each check has `name`, `ok` and `detail`. Masked form has `masked` and may include `digest`. | Require an identity match when both digests exist. Quarantine conflicts. Never convert an absent score to zero. |
| `out.csv` | Exported UTF-8 table with a header | Report an unreadable table separately. Do not infer absent rows from a failed read. |
| `run.json` | Optional archived summary | Label the scope **Archived Run**. Keep it separate from current selection metrics. |

### 2.2 Local API

Use read-only `GET` requests. Use JSON unless the response is an image. Encode times in seconds and cost in USD. Return `null` for an unknown quantity. Use stable IDs within the selected Run.

| Request | Successful response |
| --- | --- |
| `/api/episodes/{id}` | `{id, revision, task, seed, digest, version, build, phase, endReason, actions, frames, transcript, grade, warnings}` |
| `/api/episodes/{id}/frames/{frameId}` | A registered PNG. Return 404 if the file is absent. |
| `/api/compare?a={id}&b={id}` | `{a, b, revisions, digest, mixedVersions, maxPosition, firstAction, firstCheck}`. Return the pair of revisions in input order. |
| `/api/runs/{runId}/reports/{reportId}` | `{markdown, citations:[{id, status, reason, target}]}`. Use a null target if no safe target exists. |
| `/api/runs/{runId}/metrics` | `{scope, selected, scored, masked, pending, invalid, distribution, passAtK, timings, throughput, cost}`. Apply the same filters as Traces. |

For Metrics, accept optional repeated query keys `task`, `seed`, `model`, `policy`, `label`, `reason` and `failedCheck`. Match any value within one key. Match all supplied keys. Use the full Run if no filter exists. Reject unknown keys. Return the applied filters in `scope`.

Return an `ETag` for each Episode revision. Accept `If-None-Match`. Return 304 without a body when nothing changed. Include Grade, transcript, CSV and frame availability in revision checks. Do not use the last event number alone.

Each action contains `{position, callSeq, resultSeq, at, name, args, ok, error, beforeFrame, afterFrame}`. Each frame has an ID, source sequence, dimensions and a full-screen or crop indicator. Use null source sequence for the initial frame. A citation target contains `{episodeId, view, seq, side, selector}`. Use null for fields that do not apply.

Return `{error:{code,message}}` on request failure. Use 400 for malformed input, 404 for unknown IDs and 409 for incompatible identities or stale pairs. Use 503 for a transient read failure. Keep the last valid view during a retry. Do not return host paths or exception traces.

## 3. Gate 4 — Compare and follow live

### 3.1 Compare two Episodes

1. Run `bom view EPISODE_A EPISODE_B`.
2. Resolve both Episode roots and read both start records.
3. Require two different Episodes with equal, nonempty task digests.
4. Reject a missing or different digest before the comparison opens.
5. Print a short reason to standard error and return exit code 2 for invalid input.
6. Apply the same check to the comparison API and selection controls.
7. Display each version and build. Show **Mixed versions** if the recorded values differ.
8. Set the cursor range from 0 to the larger action count.
9. Apply each seek, key press or playback tick to both panes.
10. Update both screens, the selected actions and the URL together.

The cursor uses action order. It includes `wait` and `submit`. The environment can count budgeted steps differently. Never align the panes by PNG number, client turn or elapsed time.

| Condition | Required behavior |
| --- | --- |
| Cursor exceeds a finished Episode | Keep its final position visible. Mark it **Ended**. Do not repeat its last action. |
| Cursor exceeds an open Episode | Show **Waiting for action**. Keep the shared cursor. |
| After image exists | Use the shot from the matching result. Use the prior observation for **Before**. |
| Missing image | Show **Frame not retained** for a broken reference. Show **No frame returned** for an absent observation. |
| Prior observation is a crop or has no valid coordinates | Suppress the pointer overlay. Never place a full-screen coordinate on a crop. |
| `submit` followed by `ended` | Retain the submission action. Do not wait for a result image. |

**First different action.** Compare the tool name and arguments at each position. Sort object keys recursively. Preserve array order, types, text and coordinates. Ignore timestamps, result text and frame paths. Return the first unequal position. If the shorter trace is a complete prefix, return the first extra action after it ends. If the shorter Episode is open, wait for more data. Return null for identical completed traces. Disable the button when no difference is available.

**First different check.** Match unique names. Scan the first Grade in recorded order. Append names unique to the second Grade in its recorded order. Compare presence, `ok` and `detail`. Treat a missing check separately from a failed check. Show duplicate names as ambiguous. Do not assume an order for duplicate matches. Disable this control until both Grades have checks.

Select the differing check in both panes. Keep the current action unless the evidence identifies a specific call. Do not infer causation from a text match.

**Pair consistency.** Reuse the Episode snapshots for both panes. Check both revisions against the comparison response. If either revision differs, request a new pair. Keep the last consistent pair visible during a retry. Preserve the cursor on a refresh.

### 3.2 Follow live

Use independent variables for data state and cursor mode. **Follow live** selects the newest action. **Paused** preserves the selection. **Play** advances through recorded actions. Only an explicit follow command can restore automatic seeking after a manual seek.

| Data state | Condition | Next operation |
| --- | --- | --- |
| Open | No complete `ended` event | Poll every 2 seconds. Show the last event time. |
| Grade pending | Complete `ended` event with no complete Grade | Keep the end reason visible. Continue polling every 2 seconds. |
| Complete | End event and valid scored or masked result | Refresh the final evidence. Stop the live timer. |
| Source error | Invalid complete record or conflicting identity | Keep the last good revision. Show the reason. Retry a changed source. |

1. Start one timer for the visible selection. Poll both open panes on the same tick.
2. Skip a tick if the previous request is still active.
3. Read bytes through the last newline. Retain the byte offset after that newline.
4. Defer an incomplete final line, including an incomplete UTF-8 character.
5. Validate each complete record before you advance the offset.
6. Read the Grade independently. Retry a partial JSON document.
7. Rebuild the snapshot after file replacement or truncation.
8. Discard responses for an earlier selection or request generation.
9. Apply the accepted revision before you evaluate the cursor mode.
10. In follow mode, select the latest position. In pause mode, keep the position, side and selected tab.
11. If a rewrite removes the selected action, show **Selection unavailable**. Do not seek silently.
12. On return from a hidden tab, refresh immediately. Stop timers when the view closes.

A Grade can arrive before the end record. Wait for both before you count the Episode as complete. A timer must never restart playback. A delayed Grade must update the checks even when the user pauses.

### 3.3 Transcript, Timeline and filmstrip

| View | Input and display | Selection rule |
| --- | --- | --- |
| Transcript | Show recorded model text, tool arguments, results and errors. Escape all text. | Use an explicit call ID or a unique shot reference with matching call data. Leave unmatched entries unlinked. |
| Timeline | Use `at` for elapsed time. Mark calls, errors, results, end and collection. Report clock reversal. | Select the nearest call. Break ties by sequence. Keep the other pane at the same action position. |
| Filmstrip | Show initial and retained frames in action order. Mark omitted intervals and cropped images. Load visible thumbnails on demand. | Select the associated action and **After**. Use position 0 for the initial frame. Keep missing actions accessible from the Timeline. |

Use the event log for the action count. A client can record a refused call or a final `submit` that the server never executed. Do not pair the two logs by line number.

## 4. Gate 5 — Report and Metrics

### 4.1 Report package

Add the following pair under `results/2026-12-16-invoice-hard-agents/reports/`. This directory is a sibling of the Episode folders. Exclude it from Episode discovery.

- `inv-8364.md` contains the finding.
- `inv-8364.citations.json` contains its four references.

Open the Report tab from the Run. Resolve each marker exactly once. Disable raw HTML, external media and executable links. Do not edit the evidence or refresh the stored hashes during verification.

Use this example text.

```markdown
# INV-8364 is absent from the export

The agent entered INV-8364 on action 100 [1].
The final screen shows a row for Foxglove Catering [2].
The exported table does not contain INV-8364 [3].
The grader marked the row missing and awarded 0.67 [4].

The Episode reached its action limit. The cause of the difference is unknown.
```

Use this index for the committed sample. Calculate SHA-256 over the original file bytes. Preserve the CSV line endings.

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

**Verification procedure**

1. Validate the schema, unique citation IDs and exact marker set.
2. Resolve the registered Run and Episode. Compare the task digest.
3. Select only the permitted source for each citation kind.
4. Check the call field, frame reference and hash, CSV hash and predicate, or Grade fields.
5. Count exact CSV field matches. Require a readable table and one matching column header.
6. Show a status and reason beside each marker. Show the totals above the finding.
7. Recheck a citation when the source revision changes or the user selects it.

| Status | Decision | Destination |
| --- | --- | --- |
| **Verified** | The identity and all required tests agree. | Open the call, result image, filtered table or named check. |
| **Changed** | A readable source contradicts a stored value, hash or identity. | Show the discrepancy. Open current evidence only if the Episode identity still matches. |
| **Unavailable** | A required source is missing, unreadable, ambiguous or unsafe. | Open the diagnostic at the citation. Do not substitute different evidence. |

Check source identity before content. A different readable digest gives **Changed**. A missing digest gives **Unavailable**. A valid image hash proves file identity. A reviewer must confirm what the image shows.

### 4.2 Metrics and denominators

Use the same selection as Traces. Preserve the filters and display the scope. Count each Episode once. Display eligible and excluded counts for each metric. Use an em dash and a reason for an empty denominator.

| Measurement | Calculation and required display |
| --- | --- |
| Reward distribution | Count valid completed scores in each bin. Divide by scored Episodes. Separate zero, partial and one. Include scored zeroes for tampering and lost sandboxes. |
| Mean and spread | Use the arithmetic mean and population standard deviation of raw scores. Show scored `n`. Round only for display. |
| pass@k | Use agent attempts with one task digest and model per group. Count `n` scored attempts and `c` scores equal to 1. Show `k`, `c` and `n`. Exclude scripted policies. |
| Phase times | Show p50 and p95 in seconds with one count per phase. Use nearest rank `ceil(p × n)`, starting at 1. Exclude missing measurements only from their phase. |
| Episodes per hour | Use the concurrency rule below. Show eligible Episode count, busy seconds and excluded count. |
| Cost | Sum recorded `end.cost_usd` values from completed transcripts. Include an explicit zero. Show USD total, known count and selected count. Divide by known count for mean cost. |

Use `1 − C(n − c, k) / C(n, k)` for pass@k. Use 1 when `n − c < k`. Accept only `1 ≤ k ≤ n`. Hide pass@k for an unknown model cohort or an ambiguous identity. Keep mixed-version warnings visible.

Read provision and setup times from the start record. Measure agent time from start to the final tool result or submitted call. Read collection time from `ended.collect_s`. A masked Episode can have valid phase times or cost.

For throughput, reconstruct each complete span from start time minus provision and setup through end time. Merge strictly overlapping spans. Exclude isolated spans and gaps. Divide 3600 times the eligible Episode count by total merged busy seconds. Use full precision before rounding. If no spans overlap, show **No overlapping Episodes**. Retain the existing CLI output format.

Return counts with the data. For example, a cost response has `{usd, known, selected}`. A time response has `{phase, n, p50_s, p95_s}`. A throughput response has `{episodes, busy_s, per_hour}`. Do not estimate missing observations from archived totals.

## 5. Build sequence and acceptance tests

Complete each row before you start the next row. Use temporary copies for mutation tests.

| ID | Build operation | Pass condition |
| --- | --- | --- |
| 4.1 | Map the existing CLI, reader and routes. Add fixture tests. | Preserve the current zero-path and one-path commands. The existing test suite passes. |
| 4.2 | Add digest validation, action pairing and comparison. | Reject unequal or missing digests in both entry points. Permit equal digests across versions. |
| 4.3 | Add the shared cursor and difference controls. | Test key order, unequal coordinates, missing checks, repeated names, identical runs and unequal lengths. The shorter completed pane shows **Ended**. |
| 4.4 | Add Transcript, Timeline and filmstrip. | Select one action from each view. The position and URL agree. The trimmed partial Episode retains 100 actions and four images. |
| 4.5 | Add the timer and revision checks. | Pass the timed procedure below. Test a split UTF-8 character, stale response, replacement, truncation and Grade-first order. |
| 4.6 | Test both seed groups. | Meet the Gate 4 reference values below. Keep source file hashes unchanged. |
| 5.1 | Add the report reader, index and example. | All four references resolve. Each opens the specified evidence. A changed byte gives **Changed**. A removed image gives **Unavailable**. |
| 5.2 | Add filtered metrics. | Meet the Gate 5 reference values. Test missing cost, zero cost, no scores, singleton spans and `k > n`. |
| 5.3 | Add the manual and navigation entry. | Reach the page from Guides. Test every example against the candidate CLI. |
| 5.4 | Build and test the wheel. | Complete the offline procedure below. Record package version, wheel hash and test results. |

### 5.1 Timed Gate 4 test

Use a controlled clock. Keep the tab visible. Start with two complete actions.

| Time | Test input | Required output |
| --- | --- | --- |
| 0 s | Enable Follow live. | Select action 2. |
| 2 s | Write half of call 3. | Keep two actions. Show no parse error. |
| 4 s | Complete the line. Append result 3. | Show three actions exactly once. Select action 3. |
| 5 s | Seek to action 1. | Pause follow mode. |
| 6 s | Append call 4, result 4 and `ended`. | Show four actions and **Grade pending**. Keep action 1. |
| 8 s | Write half of the Grade. | Preserve the pending state. Do not display zero. |
| 10 s | Complete the Grade without changing the log. | Show the score and checks. Keep action 1. Stop the timer. |

### 5.2 Recorded acceptance data

Use [the committed Run](../../../results/2026-12-16-invoice-hard-agents/run.json). Check the group totals separately from the two-pane comparison.

| Test | Expected result |
| --- | --- |
| Gate 4, seed 1 | Same digest. Sorted scores 0, 0, 2/3. Mean 0.222. Population standard deviation 0.314. Show **Mixed versions**. |
| Gate 4, seed 1 pair | Compare suffixes `89452f33` and `cb2fcea1` in that order. First different action 1. First different check `fix credit INV-5179`. Two checks differ. |
| Gate 4, seed 2 | Same digest within the seed. Scores 0, 0, 0. Mean and spread are zero. |
| Gate 4, cross-seed pair | Reject seed 1 versus seed 2. Return no comparison data. |
| Gate 5, whole Run | Nine Episodes. Seven scored. Two masked. Six zeroes. One partial. Mean 0.095. Population standard deviation 0.233. |
| Gate 5, pass@k | Seed 0 has one scored attempt. Seeds 1 and 2 each have three. All valid pass@k values are zero. |
| Gate 5, phase p50 / p95 | Provision 48.747 / 75.219 s (9). Setup 31.537 / 46.617 s (9). Agent 342.202 / 558.656 s (9). Collection 6.412 / 9.040 s (7). |
| Gate 5, throughput | Seven overlapping Episodes in 1550.2 busy seconds. Two isolated Episodes. Display 16.3 Episodes/hour. |
| Gate 5, cost | USD 6.0932 recorded for 7 of 9 Episodes. Two costs are unknown. |

## 6. Documentation, distribution and release

### 6.1 Usage page

1. Create `docs/manual/viewer.mdx`. Use the title **View Episodes**.
2. Add `manual/viewer` after `manual/records` in the **Guides** group of [docs.json](../../docs.json).
3. Use generic product terms. Omit vendor names from text, examples and images.
4. Document opening, comparison, pausing, resuming, evidence verification and metric denominators.
5. Explain missing frames, partial scores, masked Episodes and delayed Grades.
6. Check the navigation and relative links in the documentation preview.
7. If a separate documentation session owns these files, give it the page path and navigation change.
8. Check that the release revision contains both changes.

### 6.2 Clean wheel test

Set absolute paths for `TEST_ROOT`, `WHEEL_DIR`, `CANDIDATE_WHEEL` and `SAMPLE_RUN`. Use a new test directory.

1. Build the candidate wheel with `uv build --wheel` from a clean checkout.
2. Prepare a local wheel directory with the candidate and all runtime dependencies.
3. Copy the example Run and its report package outside the checkout.
4. Start a clean test environment with a supported Python version. Permit loopback. Block all external network traffic.
5. Verify that an external connection fails. Keep the block active through installation and playback.
6. Create a new virtual environment without inherited packages. Clear `PYTHONPATH`.
7. Install the wheel from the local directory. Use an empty cache.
8. Start the installed executable outside the checkout. Keep VM services stopped.

```sh
python3 -m venv "$TEST_ROOT/venv"
"$TEST_ROOT/venv/bin/python" -m pip install --no-index --no-cache-dir \
  --find-links "$WHEEL_DIR" "$CANDIDATE_WHEEL"
cd "$TEST_ROOT"
"$TEST_ROOT/venv/bin/bom" view "$SAMPLE_RUN" --no-open
```

Keep the server process active during the browser test.

9. Open the printed URL in a clean browser profile.
10. Play the retained frames. Seek to action 100. Check the exported table.
11. Compare two seed 1 Episodes. Open the four report citations and the Metrics tab.
12. Check that all viewer requests use loopback. Fail the test for missing assets or external requests.
13. Stop the server. Compare the source hashes with the initial hashes.

### 6.3 Release handoff

Gates 4 and 5 cover implementation and verification. Publication is a separate operation. Version 0.2.0 does not provide `bom view`.

1. Identify the local viewer changes in `df80dc1` and `9d28c13` on `prototype`.
2. Check the remote branch before you push. Preserve unrelated local and remote commits.
3. Include both viewer commits, both gates and the manual in the release candidate.
4. Set `project.version` to `0.2.1` in [pyproject.toml](../../../pyproject.toml).
5. Set the default `BOM_REF` to `v0.2.1` in [install.sh](../../../install.sh). Preserve the override.
6. Update the version badge URL and alternative text in [README.md](../../../README.md).
7. Repeat the offline wheel test on the exact candidate. Run the repository tests.
8. After release approval, push the reviewed commits. Confirm both viewer changes exist on the remote.
9. Tag the tested commit `v0.2.1`. Publish the tag before the default installer points to it.
10. Integrate the tested changes into `main`. The public installer reads `main/install.sh`.
11. Test the public install path on a clean supported host. Confirm `bom view --help` works.
12. Record the tag, commit, wheel hash, documentation URL and test evidence.

Do not move an existing tag or force a branch update. If a check fails, stop publication at that step.
