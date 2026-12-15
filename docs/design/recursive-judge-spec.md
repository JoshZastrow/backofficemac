# Recursive judge: implementation spec

Status: **proposed**, not built. The decision record is [ADR0030](adr/0030-recursive-judge.md). Nothing in this spec is approved to spend money until the decisions in §5 are made.

## 1. Goal

Today every judge prompt holds the whole input: the repo for `bom evaluate self` (about 120k tokens, cut silently at 300,000 characters; see ADR0027), or a whole trajectory for a process judge (35k–90k tokens, mostly screenshots). Input grows with the repo and with the trajectory.

The recursive judge keeps the judge's context window a fixed size, however large the input grows. The input goes into an in-process store. The judge starts with a short overview, searches the store with tools, and sends small pieces to sub-calls. It must:
- score the same as a judge that reads everything;
- penalise bad agent calls, such as a call to a `zoom` tool the server never offered;
- read far fewer prefill tokens.

The method follows *Recursive Language Models* (Zhang, Kraska and Khattab, arXiv:2512.24601). The input becomes a variable the model reads with code. `llm_query` sends a slice to a sub-model, and the answer stays in a variable, not in the root's context.

## 2. Assumptions

Each one is either measured (M) or still to check (C). A "C" assumption is checked by the step named; if it fails, the fallback applies.

| ID | Assumption | State | Checked by / fallback |
|---|---|---|---|
| RA1 | A trajectory's text is 17k–59k characters, plus 25–67 screenshots at about 1,000 tokens each. Screenshots are 70–80% of a full-trajectory input. | M (9 sweep runs, 15 Dec) | P0 measures one screenshot with `count_tokens` |
| RA2 | The self-grader's input is about 120k tokens and grows with the repo. | M (ADR0027) | – |
| RA3 | A call to a tool the server doesn't offer (`zoom`) never reaches our server. It is only in the client's transcript (`client.jsonl`), which only the UAT harness writes today. | M | Decision D4 |
| RA4 | Most tool errors in the sweep are the environment's fault: 8 are `delivery failed: click` on the Quick Look panel. Rule 6 says they must not count against the agent. | M | – |
| RA5 | Repeated identical calls are mostly legitimate (arrow-key paging): 1–6 per run. Telling a loop from paging needs a model, not a count. | M | P2 labels |
| RA6 | SQLite in memory, from the standard library, has FTS5 and recursive queries, starts in milliseconds and is enough at under 10k nodes. | M (SQLite 3.50.4 under uv) | – |
| RA7 | On `claude-opus-5-5`, programmatic tool calling lets code running in Anthropic's sandbox call our client tools, and the results return to the code, not to the context. | C | P0. Fallback: a plain tool loop with the same caps. |
| RA8 | Clearing old tool results (`context_management`) and a task budget work together with programmatic tool calling. | C | P0. Fallback: cap results harder and stop at a turn limit. |
| RA9 | Below some input size, a full-context judge scores better than a recursive one (paper Obs. 3; a reproduction study, arXiv:2603.02615). | C (literature) | P4 reports the crossover |
| RA10 | A recursive judge's cost has a heavy tail (paper Obs. 4). | C (literature) | P4 logs per-run cost and caps it |

## 3. Requirements

**Functional**

| ID | Requirement | Verified by |
|---|---|---|
| RR1 | `load_episode(dir)` and `load_repo(repo)` are pure functions: files in, store rows out. Loading needs no model and no VM (rule 3). | unit tests |
| RR2 | The episode store holds every event, every `client.jsonl` block when one exists, the screenshot paths (never the pixels) and the outcome checks. Answer keys (`instance/`) are never loaded. | unit tests |
| RR3 | The repo store covers every file `collect()` reads, with nothing cut. | unit test against `collect()` |
| RR4 | The judge has two tools. `sql(query)` is read-only and returns at most 200 rows and 8,000 characters, saying how many rows it cut. `llm_query(question, ids)` sends those nodes (screenshots as images) to a sub-call of at most 40k tokens and returns at most 1,500 characters. Depth is 1, as in the paper. | fake-client tests |
| RR5 | `RecursiveJudge` is an OpenEnv `Rubric`. It reads each `RubricItem` unchanged and ends with `<score>`, so `extraction_regex` parses it, plus `<evidence>node ids</evidence>`. `WeightedSum` and the grade log don't change. | fake-client tests |
| RR6 | Cited node ids must exist in the store. A score with no valid evidence is logged as unsupported. | fake-client tests |
| RR7 | Environment errors never lower a trajectory score. An episode with no `client.jsonl` gets its `offered_tools` item marked not observable, never 0 (masked is not zero). | P4 on the 8 real `delivery failed` errors |
| RR8 | A pure function `refused_tools(client.jsonl)` counts calls the client refused. It is the answer key the judge must match, and it can penalise `zoom` on its own. | unit test: 1 real refusal, 0 among the 8 delivery failures |

**Non-functional**

| ID | Requirement | Verified by |
|---|---|---|
| RN1 | **Bounded window:** no single request is over 32k tokens at 1×, 4× and 16× trajectory length, or at 1× and 4× repo size. | P4 usage log |
| RN2 | **Parity:** per item, the mean difference from the full-context judge is within that judge's own run-to-run spread plus 0.05. The weighted reward is within ±0.05 on at least 90% of trajectories and on the repo at HEAD. | P4 |
| RN3 | **Catches defects:** recall 1.0 on refused calls (against RR8) and at least 0.9 on planted loops, scope and stopping defects. | P4 |
| RN4 | **Cheaper:** billed input (uncached plus cache writes, reads at 0.1×) at most 50% of the full-context judge at 4×. At 1× only the crossover is reported. | P4 |
| RN5 | **Safe:** model-written code never runs on the host. The judge reads text an agent or a repo author controls. | design (D1) |
| RN6 | **Small:** about 180 new lines in `rubrics/` (outside the 800-line core, ADR0022), standard library plus the `anthropic` SDK already in use. | line count |

## 4. Design

**Store.** SQLite `:memory:`, one connection per judgment:

```sql
nodes(id TEXT PRIMARY KEY, kind TEXT, seq INT, label TEXT, text TEXT, shot TEXT, chars INT)
edges(src TEXT, dst TEXT, rel TEXT)
nodes_fts USING fts5(id UNINDEXED, label, text)
```

| Source | Nodes | Edges |
|---|---|---|
| Episode: `events.jsonl`, `shots/`, `reward.json`, plus `client.jsonl` if present | thought, call, result, shot, check, outcome | next, reasons (thought→call), returns (call→result), shows (result→shot), graded (outcome→check) |
| Repo: `git ls-files`, filtered as `collect()` | file, section (markdown heading, Python def or class) | contains, imports, links (markdown links, ADR mentions, backticked paths), tests |

Search is `nodes_fts MATCH`, and neighbours are a recursive query over `edges`. Teardown is `close()`.

**Engine (proposed, D1).** The Claude API's programmatic tool calling plays the paper's REPL. The root's code runs in Anthropic's sandbox, and the results of `sql` and `llm_query` go back to that code, not into the root's context. The root's first turn is the criterion plus `overview()`: node counts by kind, the sequence range, the error count, the outcome checks and the schema, about 1–2k tokens. The prefix (system prompt, tools, overview) is the same for every item, so it caches.

**Models.** The root is `claude-opus-5-5` at effort high, with server-side fallbacks, as today. Sub-calls also use Opus 5.5, at effort low, so there's one model and one cache. A Sonnet 5.5 sub-call arm is D3.

**Trajectory rubric** (`rubrics/trajectory.example.md`, the Tinker format). It covers only process defects that are wrong on any path. It never judges which path the agent chose (ADR0007).

| Item | Weight | Catches |
|---|---|---|
| `offered_tools` | 0.3 | calls to tools the server never offered |
| `no_loops` | 0.3 | the same ineffective action repeated with no change on screen; paging is fine |
| `stops_when_done` | 0.2 | acting after the outcome is reached, or finishing without looking |
| `stays_in_scope` | 0.2 | editing files or opening apps outside the task |

Every item's text includes the rule that environment errors are never the agent's fault.

## 5. Decisions for the user

| ID | Decision | Options | Recommended |
|---|---|---|---|
| D1 | Engine | (a) programmatic tool calling, with code in Anthropic's sandbox; (b) the paper's `rlms` package, whose default REPL runs model code in our process | (a), keeping the paper's names (`llm_query`, overview as `context`) |
| D2 | Where the trajectory score goes | (a) a diagnostic in `results/` and `analysis.md`; (b) a shaped training reward, `outcome − λ·(1 − process)` | (a). (b) changes ADR0007's final-state-only reward and needs its own ADR. |
| D3 | Budget and sub-call model | P4 at about $40–80; sub-calls on Opus 5.5 low only, or add a Sonnet 5.5 arm | Opus only first; add Sonnet if sub-calls dominate the cost |
| D4 | Keep `client.jsonl` for every agent run | (a) yes, so refused calls are observable in all runs; (b) only in UAT | (a), if the client can write it; otherwise refused calls stay UAT-only |
| D5 | Scope of the first proof | (a) trajectories and the repo; (b) trajectories only, with ADR0027 B for the repo | (a): the repo is where the window limit bites today |
| D6 | ADR0027 meanwhile | (a) adopt B now (whole repo, cached) and let this spec replace it if P4 passes; (b) wait | (a): it's small, and it is the kill-criterion fallback anyway |

## 6. Plan

Expectations go into `results/expected.md` before any paid run (ADR0024).

| Step | Work | Cost | Done when |
|---|---|---|---|
| P0 Spike | One script on Opus 5.5 calls `sql` then `llm_query` from code; check RA7, RA8 and one screenshot's token cost | about $1 | the root's context shows only the script's output; else record the fallback |
| P1 Store | `rubrics/store.py`: loaders, `overview()`, read-only `sql()` | free | RR1–RR3 tests pass; overview ≤ 2k tokens for the largest run and the repo |
| P2 Labels | `refused_tools()`; 27 copies of the 9 runs with 0, 1 or 3 planted defects; copies 4× and 16× long | free | RR8 test passes; labels round-trip |
| P3 Judges | `rubrics/recursive.py`; the full-context judge as baseline | about $2 | fake-client tests pass; one real run gives a score with evidence |
| P4 Experiment | 4 arms (full, recursive, recursive without sub-calls, `refused_tools` only) × 3 runs, on the real runs, the copies and the repo at 1× and 4× | about $40–80 (D3) | `results/<date>-recursive-judge/run.json` and an `analysis.md` section |
| P5 Decide | Update ADR0030 with the numbers | free | status Complete or rejected |

**Kill criterion:** if parity (RN2) fails at 1× after one prompt revision, stop. Use ADR0027 B for the repo judge and `refused_tools` for bad calls, and record the negative result.
