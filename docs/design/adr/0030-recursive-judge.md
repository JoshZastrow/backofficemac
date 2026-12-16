---
id: adrs-adr0030
title: 'ADR0030: A recursive judge searches the input instead of reading all of it'
description: Architecture Decision Record (ADR) for a judge with a fixed-size context that searches a trajectory or the repo through tools and sub-calls
status: WIP
---

## Context

Our judges read everything they grade in one prompt. That works today, but it doesn't scale, and it misses something we want to grade.

**It doesn't scale.** The self-grader puts the whole repo into each of its 9 criterion prompts, about 120k tokens each. That's why we cut at 300,000 characters (ADR0027). The cut is silent and it already hides tests. A process judge for agent runs would have the same shape: one of our sweep runs is 35k–90k tokens, mostly screenshots, and a long run with many problems only grows. Every token more is paid for 9 times, and attention blurs as the prompt grows.

**It misses bad calls.** In the agent sweep, Claude Code once called a `zoom` tool we don't offer. Its client refused the call, so our server never saw it. It isn't in `events.jsonl`; it's only in the client's transcript, `client.jsonl`, which only our UAT harness writes. And not every error is the agent's fault: 8 tool errors in the sweep were the VM refusing clicks while Quick Look was open, and rule 6 says those must never count against the agent. Repeated calls are mostly arrow-key paging, not loops. So "count the errors" is wrong both ways, and a model is needed to tell a loop from paging.

**The idea comes from a paper.** *Recursive Language Models* (Zhang, Kraska and Khattab, arXiv:2512.24601) never puts the long input in the model's prompt. The input is a variable in a code environment. The model starts with a short description, writes code to search and slice it, and calls `llm_query` to send pieces to sub-models. Their answers stay in variables, so the root's context stays small. The paper handles inputs about 100× past the context window at a median cost near a normal call. But it also finds a crossover: below some size, a plain full-context call scores better, and a reproduction study (arXiv:2603.02615) found it hurt models that already scored 100%. Cost has a heavy tail.

Options:

| | What | Good | Bad |
|---|---|---|---|
| A | Keep full-context judges; read the whole repo with caching (ADR0027 B) | Simple; the same input per commit; caching makes it cheap | Grows with the input with no ceiling; still blind to refused calls |
| B | Recursive judge on the paper's `rlms` package | The reference implementation and its names | Its default REPL runs model-written code in our process, and the judge reads text an agent or a repo author controls: a prompt injection would run code on the host |
| C | Recursive judge on the Claude API's programmatic tool calling, with our store behind two tools | The root's code runs in Anthropic's sandbox; tool results go back to the code, not the context; no harness of ours; keeps OpenEnv's `Rubric` interface | Not yet proven on Opus 5.5 with client tools; the judge chooses what to read, so scores may vary more |
| D | A plain function that counts refused tool calls | Free, exact, no model | Catches only refused calls, not loops, scope or stopping too early or late |

## Decision

Proposed, not yet approved:

- **We will build C, keeping B's names**, and prove it against A before using it.
  - The input goes into an in-memory SQLite store (standard library): nodes for steps or files, edges for order, cause, imports and links, plus full-text search.
  - The judge has two tools: a read-only `sql`, with capped output, and `llm_query`, which sends chosen nodes, screenshots included, to a small sub-call.
  - It starts from a 1–2k-token overview. No single request may go over 32k tokens.
  - It ends with `<score>` and the node ids it relied on, so our `RubricItem` parsing doesn't change.
- **We will use D as the answer key**, and on its own for refused calls if C fails.
- **We will grade process, not path.** A new trajectory rubric covers only defects that are wrong on any path: tools that don't exist, loops, acting after the task is done, and going out of scope. Environment errors never count.
- **The kill criterion:** if the recursive judge's scores don't match the full-context judge's at today's size after one prompt revision, we stop. We fall back to A for the repo and D for bad calls, and record the negative result.

The spec, with assumptions, requirements and the step plan, is [0009-recursive-judge-spec.md](../specs/0009-recursive-judge-spec.md). Six decisions in it are the user's, in its §5: the engine, where the trajectory score goes, the budget, keeping `client.jsonl`, the first proof's scope, and ADR0027 meanwhile.

## Consequences

**Trade-offs we accept if this passes:**
- **A fixed window, but not a fixed cost.** Each request stays under the cap, but the total grows with how much the judge chooses to read. The claim we test is "bounded per call, far fewer prefill tokens", not "constant cost".
- **Less repeatable scores.** A full-context judge sees the same input for the same commit. A recursive judge picks its reads, so two runs can read different things. We measure that spread and require parity within the full-context judge's own spread plus 0.05.
- **Worse at small sizes, maybe.** The paper predicts the full-context judge wins below a crossover. At today's size we only report where the crossover falls; we don't require the recursive judge to win there.
- **More moving parts.** A store, two tools and a tool loop, instead of one prompt. About 180 lines in `rubrics/`, outside the 800-line core (ADR0022), with no new dependency.
- **Refused calls need the client's transcript.** Without `client.jsonl`, the `offered_tools` item is marked not observable, never 0: masked is not zero.

**Good:**
- The judge's window stays the same size as the repo and the runs grow.
- Bad agent calls get a cited penalty, which gives the rollout write-up concrete agent-side failure modes to fix.
- Model-written code never runs on our machine.

**Bad, with mitigations:**
- **Programmatic tool calling with client tools on Opus 5.5 is unproven here.** A $1 spike (P0) checks it first; the fallback is a plain tool loop with the same caps.
- **Heavy-tail cost.** Each run has a token budget and a turn limit, and the experiment logs every request's usage.
- **A prompt injection could steer the score.** The judge reads agent and repo text as data: it runs no code of ours on the host, and it must cite node ids that exist in the store.

## Verification

The user decided on 2026-12-15: the Claude API engine with the paper's names; trajectory scores are a
diagnostic only, with no training; a cheaper model, Sonnet 5.5; `client.jsonl` kept where the client
can write it; and ADR0027 B adopted now. The proof is one side-by-side `bom evaluate self`.

- **Spike (P0):** Sonnet 5.5's code called our `sql` tool. Every call was tagged as made by code,
  and the answer (43 rows) was right. RA7 holds.
- **Built:** `rubrics/store.py` (113 text files, 430 sections, 300-odd edges, the non-text files
  listed; loads in about 3 s) and `rubrics/recursive.py`. The engine is an OpenEnv `LLMClient`, so
  `Judge`, `WeightedSum` and the grade log are unchanged. It is the default of `bom evaluate self` since 2026-12-16; `--full` runs the whole-repo judge.
  `tests/test_recursive.py` covers the store, read-only and capped `sql`, the tool loop, and the
  turn limit, with a scripted fake API.
- **Comparison** (`results/2026-12-15-judge-comparison/run.json`, pre-registered in
  `results/expected.md`):

  | Commit | Judge | Reward | Prompt tokens | Largest request | Token cost |
  |---|---|---|---|---|---|
  | bb6ef4d | whole repo, Opus 5.5 | 0.912 | 1,781,306 | 183,629 | $3.10 |
  | bb6ef4d | recursive, Sonnet 5.5 | 0.845 | 188,107 | 13,628 | $0.34 |
  | 9889d78 | whole repo, Opus 5.5 | 0.912 | 1,841,544 | 184,303 | $1.56 |
  | 9889d78 | recursive, Sonnet 5.5 | 0.912 | 190,771 | 14,084 | $0.34 |

  The first round missed the reward expectation by 0.017 (a 0.067 gap). Two faults explained most
  of it: the store left out the screenshots, so the rollout judge thought they were missing, and a
  caching fault inflated the whole-repo cost. Revision 1, the one revision the kill criterion
  allows, met every expectation:
  - equal rewards;
  - 5 of 9 criteria equal and none more than 0.25 apart;
  - 10.4% of the prompt tokens, with the largest request at 14k.

**Still open:**
- The four 0.25 differences cancel out in the weighted sum. With one run per side, that is a first
  look, not a measure of noise. The whole-repo judge gave the same 9 scores in both rounds.
- The recursive judge never called `llm_query`; reading slices with `sql` was enough at this size.
- Each turn of the recursive loop writes a cache entry, and those writes are 82% of its token cost ($0.28 of $0.34).
- Code execution container time isn't in the token cost.
- The trajectory side isn't built yet: the episode store, `refused_tools` and the trajectory rubric.
