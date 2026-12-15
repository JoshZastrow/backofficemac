# Masked is not zero

A failure that the agent cannot cause is masked: not scored, and not used for training. Examples: a host error, or a failure before the agent's first action. A failure in the VM after the agent acted scores 0.

**Why.** A score of 0 for an infrastructure failure teaches the policy something false. A failure that the agent can cause must cost it.

**Trade-off.** A policy could learn to cause a masked result.

**Mitigation.** VM loss after the agent acted is `sandbox_lost` and scores 0, not masked. Each `reward.json` records the reason, so the mask rate can be monitored.
