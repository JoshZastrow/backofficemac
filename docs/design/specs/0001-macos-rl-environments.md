# MacOS Computer-Use RL Environments

*Prototype Outline | Josh Zastrow | 2026-12-14*

> Source: [Google Doc](https://docs.google.com/document/d/1rGLhxkeveUIa3fkoh1OKQKqHybimJUjv5GUvDpsLxP8/edit) (first draft, converted to Markdown).

## 1. Customer Needs

The customer wants to train their computer use system to handle long-running, permission-aware, background work reflective of a MacOS native workflow.

Existing realistic MacOS environments have verifier issues; a reward provided for an improperly or incomplete task, lack of partial credit for correctly completed work, and decoupled, scale-friendly integration and infrastructure independent of the agent implementation.

How can a research lab source real macOS applications as grindable, verifiable, and realistic training environments that make computer-use agents more capable?

## 2. Prototype Deliverables

Hand off of the prototype gives the research engineer a training signal on valuable, realistic work:

- Two tasks, one with three seeded instances that each start from different files.
- Two graders with partial credit, tested on successful, partial, failed and reward-hacking outcomes.
- One end-to-end agent rollout, with an analysis of where it failed.

### Customer integration

The customer runs the environment on their own Macs and connects their harness from anywhere:

- **reset(task, seed)**: starts a fresh VM, sets up the task, and returns the instruction and a screenshot.
- **step(action)**: one click, keypress or `submit`. Returns a screenshot, and the reward once the episode ends.
- **close()**: stops the VM and deletes the clone.

## 3. Proposed options

I am considering three approaches that differ primarily in the decisions the agent needs to make and how the results are graded.

| | Invoice Reconciliation | Quarterly Fund Update | KYC Checklist |
| --- | --- | --- | --- |
| **Task** | Checks PDF in Finders against Spreadsheet Ledger | Read Q3 fund updates in mail. Enter contributions into Numbers, flag which moved more than Q2 | Find missing or expired documents and create a reminder for each gap |
| **Capability** | Reading docs in Preview, matching across apps, data entry clean-up | Moving numbers from email to spreadsheet, precise entry, threshold checks | Understanding missing information and working with Reminders |
| **Verification** | Exported ledger against seeded answer key | Confirm integrity of destination table, answer key match. | Read reminders and match per client coverage and confidence |
| **Advantage** | Partial credit by corrections, one correct answer | Matches portfolio monitoring workflow. Re-uses Numbers grader | Built-in apps only, no dependencies, regulated work, partial credit |
| **Limitation** | Shorter horizon | With the found figures, the task is data entry; may not be complex enough. | Task assets difficult to create, synthetic are too clean |
| **Scope risk** | Requires Numbers app in image or equivalent spreadsheet | Email dependency requires an account. | Complexity of setup for client entities, grader matching for reminders |

**Recommendation:** Invoice Reconciliation and Quarterly Fund Update. Both can re-use grader components for a Numbers app, cheap execution based verifiers that can be iterated on quickly.

## 4. Technical approach

**Sandbox:**

- Cua Lume, local only (Tart considered). macOS 26 base image: the App Store's Numbers needs macOS 26.
- Golden image: the person installs Numbers on the host from the App Store, and `bom install` copies it into the VM, because the App Store won't sign in inside a VM. The manual steps in the VM are clicking Allow for screen access and for control of Numbers, and Continue on Numbers' welcome screens (ADR0026).
- Every episode runs on a fresh clone of the golden image, deleted afterwards. Apple allows two macOS VMs per host.

**Environment interface:**

- An OpenEnv server runs on the macOS host. The customer's harness connects to it with the OpenEnv WebSocket client.
- The agent sees screenshots and acts with computer-use tools (click, type, key, scroll, submit), with no shell.
- Setup and grading use a separate channel the agent cannot reach.

**Task generation:**

- A seeded generator per task builds the files and the answer key together, so they always agree.
- Invoice Reconciliation: the seed changes the invoices, vendors, PDF layout and which ledger rows are wrong.
- Quarterly Fund Update: the seed changes the fund emails, saved as text files in the VM, including one correction email (ADR0025).

**Verification:**

- Graded once at the end, on the host, from the Numbers table exported as CSV. The answer key never enters the VM.
- Partial credit is correct changes minus wrong changes, out of the changes required, so editing everything does not pay. Rows are matched by key and values normalized, so any valid approach scores the same.
- Edited source files score 0 as tampered. A missing or unreadable output scores 0 as fail. Infrastructure failures are left out of training, not scored 0.

**Scaling:**

- The bottleneck is two macOS VMs per host, so 100 concurrent rollouts need 50+ Apple Silicon hosts (Mac minis or EC2 Mac, which has a 24-hour minimum).
- The golden image sits in a private registry and is pulled to each host ahead of time. Each VM slot gets its own OpenEnv server.
- Clone and boot time sets how many episodes a slot runs per hour. The prototype measures it.

**Reuse vs. build:**

- Reuse: Cua Lume for the VM, screen and input; OpenEnv for the interface; Numbers as the app, plus Finder, Preview, Quick Look and TextEdit, which ship with macOS.
- Build: the task generators, graders and their tests, the OpenEnv environment, and the golden-image script.
- Considered, not used: Tart (license, no built-in input), cua-bench (a second task framework), macOSWorld and OSWorld (benchmarks, not training environments).

## 5. Definition of done

| Deliverable | Acceptance criteria |
| :--- | :--- |
| Environment | Python MacEnv with calls to provision and run an episode end-to-end. |
| Tasks | Two original native macOS tasks; one with three instance configs. |
| Graders | Demonstrated successful, partial outcomes, with reward-hacking checks. |
| Rollout | At least one end-to-end agent trajectory with failure-mode analysis. |
| Scalability | Credible architecture for 100+ concurrent rollouts. |
| Handoff | Repo, README, results folder, write-up. |

**Out of scope:** rollout infrastructure, custom harness, task generation, model training and general-purpose macOS sandbox infrastructure.

Providing two task definitions, three configurations, two trustworthy graders, and one demonstrated rollout.

## 6. Open questions

Before proceeding, I'd like to confirm alignment on a few decisions.

1. **Task selection:** Are the suggested workflows relevant to what you are looking for?
   1. Invoice PDF reconciliation with reason against a populated table.
   2. Entering plus flagging fund figures from emails that moved substantially from the previous quarter.
2. **Customer integration:** What does the existing environment interface look like, and is demonstrating correctness and rollout enough?
3. **Priorities:** Is there an area where you would particularly value additional depth?

   Skipping the following:

   1. Custom virtualization
   2. Implementing / load testing concurrent rollouts
   3. Model fine-tuning / demonstrated learning improvement
   4. Custom agent / harness
   5. Multiple environment protocols and training frameworks
   6. Learned reward models and reward shaping
   7. Dashboards, monitoring
   8. Authentication
   9. Latency and throughput optimization
   10. Large scale benchmarking

   Prioritizing the following:

   1. A grader that distinguish valid, partial, invalid, and reward hacking
   2. A task that is realistic with initial state variation
   3. A customer can run an episode with minimal setup
