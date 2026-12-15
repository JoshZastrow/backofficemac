# An episode is a folder, and its state is a fold over its log

Each episode writes `runs/<episode>/`: `events.jsonl`, screenshots, the exported table and `reward.json`. The step count, the deadline and the end reason come from a fold over `events.jsonl`. The objects keep no counters.

**Why.** The record is complete and easy to read. A person can analyze an episode offline, and a test can replay the log.

**Trade-off.** Each step reads the log again. The work grows with the square of the step count. At 100 steps this is small compared to VM and model time. A replay of the log cannot restore a live Mac.

**Mitigation.** The step limit is 100. If speed becomes a problem, keep the fold in memory and compare it to a replay in the tests.
