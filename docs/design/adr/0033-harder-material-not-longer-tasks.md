---
id: adrs-adr0033
title: "ADR0033: The harder variant gets harder material, not a longer task"
description: Architecture Decision Record (ADR) for invoice_hard, its document generator and its verifier
status: WIP
---

## Context

A frontier agent scored 1.0 on every `invoice` and `fund_update` run. A task that every sample passes
gives a policy no learning signal: with GRPO-style training the advantage of every sample is 0. The
invoices printed each ledger value as the ledger records it, so the work was finding and copying.

Real reconciliation is hard for another reason: the documents state facts, and the ledger records a
value derived from them. We looked at how others make this gap:

- **FinQA and TAT-QA** (CC BY 4.0): each answer is a small program over a report's numbers, with a scale
  ("in thousands"). Scale and derivation errors are the classic failure.
- **Augraphy and SynthDoG** (MIT): seeded scan degradation of a rendered document, so the answer stays
  exact while the reading gets hard.
- **OSWorld `compare_table_records`** (Apache-2.0): rows matched on a key, spurious rows subtracted,
  only cells that must change in the denominator, so doing nothing scores 0.
- **TaxCalcBench** in Prime Intellect's verifiers: a tolerant tier (within $5) beside an exact tier, and
  zero-weight diagnostic rewards that are logged but not trained on.

| Option | Good | Bad |
|---|---|---|
| A. More documents and more errors | Simple | Longer, not harder; more steps and cost for the same skill |
| B. Real documents (CORD, Kleister, DocILE) | Real noise | Licences unclear or gated; no answer key for our ledger; no seeds |
| C. Generated documents whose ledger value is derived, with scans | Exact answer key, seeded, any difficulty mix | We own a generator; synthetic look |
| D. An LLM judge of the agent's reasoning | Rich feedback | Not a pure function; can be argued with |

## Decision

We will take option C as a third task, `invoice_hard`, and leave `invoice` as it is: committed episodes
re-judge by the digest of their instance, so the old task can't change.

- **The same ledger, about the same number of documents (6–9 invoices, 1–3 credit notes).** Each ledger
  cell is a program over the document's facts: sum of lines plus tax rounded to cents, times the printed
  exchange rate, minus every credit note against the invoice; the invoice date is the due date minus the
  terms. Per document, the seed picks whether the total is printed, whether only the due date is given,
  the currency, two pages or one, and a scan (rotated, blurred, grainy, no text layer).
- **Injected errors are plausible misreadings:** the pre-tax amount, the unconverted total, a credit note
  not applied, the due date, a missing row, an orphan row. Correct rows include traps: converted amounts
  and a credit note already applied.
- **The verifier stays a pure function of the exported table.** One check per injected error, wrong
  changes subtract (as in `invoice`, after OSWorld), Amount matches within $0.01 (one tolerant tier,
  since rounding order can differ by a cent).
- **Each failed check names the misreading it matches** (`pretax`, `not converted`, `credit not applied`,
  `credit applied twice`, `due date`, `unchanged`, `row missing`). This is TaxCalcBench's zero-weight
  diagnostic: it never changes the reward, and `bom report` counts it as `failed_why`.

## Consequences

- A run's failures say what the agent misread, so a training team can see which skill is missing.
- Tests pin the difficulty: under 20% of invoices print the ledger amount as recorded, over 35% are
  scans, and each error kind needs the derivation it names (`tests/test_invoice_hard.py`).
- The scans and fonts come from Pillow, so the instance digest depends on Pillow's version (pinned
  below 14). A Pillow upgrade can change the digests of committed `invoice_hard` episodes.
- The documents still look generated. Real scans (Kleister-Charity, DocILE) would test transfer, but only
  for evaluation until their licences are clear.
- **Not proven yet:** that a frontier agent falls below 1.0. The agent runs are pre-registered in
  `results/expected.md` and wait for approval.
- **Revisit when:** agents saturate `invoice_hard` too (then add the "in thousands" scale and line items
  that must be filtered), or a customer supplies its own documents.
