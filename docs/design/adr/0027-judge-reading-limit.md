---
id: adrs-adr0027
title: 'ADR0027: The self-grader reads the whole repo, not the first 300,000 characters'
description: Architecture Decision Record (ADR) for how much of the repo the self-grading judge reads, and how
status: Complete
---

## Context

`bom evaluate self` grades this repo against a private rubric with 9 criteria. Here's what actually happens:

1. `collect()` (`rubrics/submission.py`) turns the repo into one string. It starts with the list of tracked files. Then it adds each tracked file's text: docs first, then `results/`, then everything else, in path order. It skips `rubrics/` and `.png/.jpg/.pdf/.numbers/.lock` files. Each file is cut at 20,000 characters and the whole string at 300,000.
2. For each criterion, one prompt goes to `claude-opus-5-5` at high effort. The prompt is the rubric's rules, the task, the whole string and then that criterion. That makes 9 calls in parallel (OpenEnv's `LLMJudge` + `WeightedSum`), each with the same 300,000 characters.
3. Each judge replies with its reasoning and a score. The weighted sum is logged to `rubrics/self.grades.jsonl`.

**Where 300,000 came from:** nowhere, honestly. It's the default in the first draft of `collect()` (commit 758e705, 14 December), written without measuring anything. It isn't a model limit. We measured it on 15 December: 300,000 characters is 119,816 tokens (2.5 characters per token, because code and tables tokenize densely). That's 12% of the model's 1M-token window.

The cost is the real number. 9 calls × about 120,000 input tokens is about 1.1M tokens, so about $4.30 per grading before thinking output.

**Why one big prompt, not a judge that searches:** it wasn't weighed at the time. A text-in, text-out judge was simply the shape OpenEnv's `LLMJudge` takes. Looking at it now, it has real strengths:
- The same commit gives the same input, so scores from different commits can be compared. That matters while we hill-climb.
- It's one call per criterion with no tool loop to build.
- Every criterion sees every file.

**What went wrong:** the repo outgrew the limit, and the cut is silent.
- Today the judge's input would be 301,213 characters, so the last part of `tests/test_vm.py` is never read.
- Committing `results/` (about 36,000 characters, which the judge reads before code) would push about 37,000 characters of tests out of view, including `test_results.py`. That's the very test that proves the results re-judge.
- The judge gets no sign that anything was dropped.
- So we started trimming docs to fit, but the reviewers of this take-home don't have our limit. Shaping the repo to fit our own proxy is grading to the test.

Options:

| | What | Good | Bad |
|---|---|---|---|
| A | Keep 300,000 and trim the repo to fit | No code change | Grades to our proxy; deletes useful docs |
| B | Read the whole repo; cache the shared prompt | Nothing is dropped; same input per commit; caching makes 8 of the 9 calls about 20× cheaper on input | Input grows with the repo; longer prompts may blur attention |
| C | A judge with read-only search tools (headless Claude Code with Read, Grep and Glob over a clean checkout) | Reads like a real reviewer; no limit | The judge chooses what to read, so scores vary more; slower; needs repeat runs to compare commits |
| D | A fixed file list per criterion | Small, focused prompts | We choose what the judge sees, which is a bias |

## Decision

Proposed:
- **We will adopt B for the hill-climb.**
  - `collect()` gets no total limit. The per-file limit stays at 20,000 characters, because it stops one runaway file, such as a log, from crowding out the rest.
  - The submission already comes before the criterion in each prompt, so the shared part can be cached. One call writes the cache, then the other 8 read it.
  - `bom evaluate self` prints the input size in tokens and names any file cut at 20,000 characters.
  - A test fails if the input passes 200,000 tokens. Past that point we think again; we don't trim quietly.
- **We will use C once, as a second opinion before we submit.** The question there is whether a judge free to search finds anything the whole-repo judge misses.

## Consequences

- At today's size, a grading costs about $0.80 in input instead of $4.30: one cache write plus 8 cache reads. Scores before and after this change aren't comparable, so the grade log should mark the switch.
- Committed results no longer hide tests. No doc gets trimmed to fit a budget.
- Size still matters, but now it's a visible number with a test, not a silent cut.

## Verification

The user chose B on 2026-12-15 (commits 7933227 and 54bef70).
- `collect()` has no total limit. A file over 20,000 characters is cut with a visible note: 2 files today.
- `ClaudeClient` sends one zero-output request that writes the cache, then the 9 criteria read it.
  The first try split the prompt at the first `</submission>`. The repo quotes that tag in its own
  code, so 28% of the prompt went uncached. It now splits at the last one, and a test covers a
  repo that quotes the tag.
- `test_this_repo_fits_the_judge` fails past 200,000 tokens (2.5 characters each). Today the
  repo is 424k characters, about 184k tokens measured.
- The grade log now records token usage. At commit 9889d78 a grading took 4,054 uncached input
  tokens, 183,749 written to the cache and 1,653,741 read from it: about $1.56 at list prices,
  where the uncached 300k-character version cost about $4.30 in input.
- The one-time search-tool judge (C) became ADR0030's recursive judge, compared in
  `results/2026-12-15-judge-comparison/run.json`.

## Revisited (2026-12-16)

The repo crossed the 200,000-token line: 511k characters, about 205k tokens. We thought again, as the
decision says, and raised the line to 250,000 tokens. Here's why:
- The growth is evidence the new rubric asks for: committed agent trajectories, the harness recipe
  in the manual, and tests that run the manual's snippets. Trimming any of it would grade a proxy.
- Event logs and transcripts (`.jsonl`) are now listed by name only, like images, so the
  whole-repo judge doesn't read 200k characters of logs. The recursive judge (ADR0030) still reads them.
- A grading costs roughly 10% more (more cache written and read).
- Past 250,000 tokens, the default should become the recursive judge, which scored the same reward
  at 10% of the tokens. That's the next rethink, not another raise.

## Revisited again (2026-12-16)

The repo crossed 250,000 tokens: 668k characters, about 267k tokens, after the manual's restyle and the
`invoice_hard` agent records. The rethink named above was already done: the recursive judge (ADR0030) is the
default of `bom evaluate self`, and it reads by query, so the repo's size does not bound it. Its overview
stays short because each run's Episode folders are one line (`store.py`, under 8,000 characters, tested).
`--full` stays for comparison. Its test now checks only that the repo fits the model's 1M-token context with
room for the rubric and the answer. `--full` cuts any file over 20,000 characters with a visible note;
`results/analysis.md` is now one of them.
