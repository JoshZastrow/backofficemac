# Grade the final table, with partial credit

The grader reads the Numbers table that the VM exports as CSV at the end. It matches rows by key and normalizes amounts, dates and text. The score is (correct changes − wrong changes) / required changes, limited to 0–1. A changed source file or a missing output gives 0, label `tampered`.

**Why.** Equal results get equal scores, whatever path the agent took. A change to every row does not pay, because wrong changes subtract.

**Considered options**
- Grade the trajectory: it rewards one path and penalizes valid other paths.
- An LLM judge: not deterministic, and it costs money for each episode.
- Pass or fail only: no training signal from partial work.

**Trade-off.** The grader gives no credit for good steps that do not change the final table.

**Open fixes.** A review found two gaps: the invoice grader does not penalize added rows, and it does not reject two rows with the same key.
