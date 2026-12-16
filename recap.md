# Back Office Mac: review debrief

## Summary

An independent reviewer scored the prototype in nine areas. Each area got 0.75 of 1. The total score is 0.75.

The core product works. Real agents did tasks in Numbers on virtual Macs (VMs). The grader gave correct rewards, and tests prove the rewards again from the stored records.

The score is not higher for four reasons:

- We have not tested the environment with a real customer agent.
- Six design decisions are still open.
- No agent has tried to cheat on a real VM.
- We have too few agent runs per task to show a reliable learning signal.

## Scorecard

| Area | Weight | Score | Status in one line |
|---|---|---|---|
| Assumptions | 20% | 0.75 | Clear list. Some important guesses are not tested. |
| Decisions | 20% | 0.75 | Good records. Six decisions are still open. |
| Environment | 10% | 0.75 | Works through the standard interface. Records miss some IDs. |
| Tasks | 10% | 0.75 | Three good tasks. Two of them have too few agent runs. |
| Grading | 15% | 0.75 | Correct and tested. No agent has cheated yet to test it. |
| Agent runs | 5% | 0.75 | Real model runs are recorded. The sample is small. |
| Scaling | 10% | 0.75 | Strong plan. Some figures do not agree. |
| Delivery | 5% | 0.75 | Install and smoke test work. Small gaps. |
| Evidence | 5% | 0.75 | Numbers come from stored records. Three early runs are incomplete. |

## Decisions we need from you

1. **Approve a rerun of the hard invoice task.** It costs about half a day and about $10 of model calls. Agents now get 200 actions instead of 100.
2. **Get a legal view on the macOS licence.** The licence permits VMs for software development and testing. It does not name reinforcement learning (RL) training.
3. **Send our five open questions to the customer.** No record shows that we sent them.
4. **Decide on VM internet access.** We can block it, or tell customers that it is open.

## 1. Assumptions (weight 20%, score 0.75)

**What is done**

- We wrote down the customer's need in their own words. They want to train agents in their own RL system, with their own models and agent software. They want to run 100 or more runs at the same time.
- We keep the customer's requirements separate from our own guesses.
- We keep a list of 28 assumptions. For each one, the list gives these items:
  - whether it is confirmed or a guess, and the evidence
  - the reason for it
  - the parts of the design that depend on it
  - what changes if it is wrong
- The list covers these topics: hardware, licence, apps and accounts, the customer's agent software, its action format, screen images, reset, isolation, the end of a run, runs that we do not score, time and action limits, and VM network access.
- Tests or real runs confirm several assumptions:
  - Copies of the master VM keep the screen-access approval.
  - It is sufficient to grade the final table.
  - We do not score a run that fails because of our own machine. We do not count it as zero.
  - Answer keys never go into the VM.
  - A Numbers prompt about Contacts that stopped one run is now fixed in the master image.
  - Two VMs on one Mac give 1.35 times the output of one VM, not 2 times.
  - When the customer's software stops, the run ends without a score and the VM is deleted.
- We removed VM size settings that no code used. This shows that the code and the list agree.

**What is not done**

- **The customer's action format is a guess.** We think that their agent sends clicks and key presses at pixel positions on a 1024 × 768 screen. We tested two formats: one model's tool set, and a script of 23 PyAutoGUI calls. No real customer agent has used the environment.
- **Two important guesses are not confirmed by the customer:**
  - that they bring their own models and agent software
  - that the OpenEnv interface fits their system
- **VM internet access is not tested.** The VMs probably can reach the internet, because they use the default network mode. Nobody tested this from inside a VM. The customer documents do not mention it.
- **Other guesses:**
  - Nobody has connected to the server from a different machine.
  - Nobody has confirmed that one screenshot after each action is the observation the customer wants.
  - The licence risk is not resolved.
  - The limits of 100 actions and 20 minutes are guesses. The 100-action limit was too low for the hard invoice task. That task now gets 200.
- **The five open questions for the customer** ask about these topics:
  - the choice of tasks
  - the interface of their current environment
  - whether one correct run is sufficient proof
  - where they want more depth
  - which items we can skip

**Next step:** Connect a customer-style agent to our server and record the result. Test internet access from inside a VM, and then block it or document it.

## 2. Decisions (weight 20%, score 0.75)

**What is done**

- Each decision record gives a status, a condition that makes us review it again, and the evidence.
- The VM decision compares three alternatives: containers, rented cloud Macs, and a different VM tool. It states the costs:
  - a maximum of two VMs on each Mac
  - a 24 GB master image
  - one manual App Store step
- Records cover these topics: the agent interface, actions and screen images, grading, the run record, scaling, and how we make evidence.
- A list shows what we reused, what we changed, and what we built.
- A table of open work gives the steps and the size of each item. Each item links to its decision.
- The manual install and approval steps are a cost to the customer. One install command reduces this cost. The command can continue after an interruption, and documents explain it.

**What is not done**

- **Six decisions are still in progress.** Each one has a plan and a size.
  - Coding agents connect through our own connector, not the one from OpenEnv. We wait for OpenEnv to support this type of client.
  - Customers see one product. This needs a dedicated user account in the VM. We have not built that account, and there is no evidence yet.
  - Clicks go to the app that is in front. When the system refuses a click, we do not try again yet.
  - An automatic reviewer searches the work instead of reading all of it. It is now the default.
  - The environment accepts the customer's actions as they are. We wait for a customer to tell us their action format.
  - The hard task gets harder documents, not more steps. We wait for agent results with the new 200-action limit.
- The record numbers skip one number.
- One row in the decision index is in the wrong place.
- **One plan is not approved:** the rerun of the hard invoice task (see "Decisions we need from you").
- **The plan for 100 or more runs at the same time** needs about five days of work. This work includes a router between Macs, VMs that we start before they are needed, and a login for each VM. This is more than the three-day scope. We do not claim that it is built.
- The reviewer read only some records in full. The reviewer did not check that each record names two alternatives. The reviewer did not compare three records with the code.

**Next step:** Close the six open decisions with evidence, or change their status. At the same time, fix the index and explain the missing number.

## 3. Environment (weight 10%, score 0.75)

**What is done:** We did the real runs on VMs through the standard OpenEnv client interface.

**What is not done**

- Each run record has a run ID but not the VM ID.
- We document one action set, the one that most computer-use models use. We also document a translation from PyAutoGUI. We do not have a translation for OpenAI's action format.
- The documents do not say that the time limit applies during a long action.
- The reviewer could not confirm that the test of our client example runs without a VM.
- Run records show the code version and image version only in part.

**Next step:** Record the VM ID, the code version and the image version in each run record. Apply the time limit during long actions.

## 4. Tasks (weight 10%, score 0.75)

**What is done**

- All three tasks do their main work in Numbers. The source material is PDF files and email text files.
  - **Invoice:** Compare a ledger with invoices and correct it.
  - **Hard invoice:** The same task, with harder documents.
  - **Fund update:** Enter fund figures from emails, and flag the large changes.
- Each instruction names every column that we grade. It also tells the agent to save the file and submit. A test checks that the instruction names each graded column.
- A seed number makes each copy of a task different. The seed changes these items:
  - the number of documents
  - the number of rows
  - the types of errors and their positions
- A test covers 20 seeds of the hard task. The same seed always gives the same task.
- The tasks do not give reward for an empty or general answer:
  - An empty answer scores 0.
  - Blank flags, added rows and duplicate rows cost reward.
- A written summary explains what an agent learns from each task and why we chose these tasks.
- A nine-step guide explains how to add a task.
- The hard task adds calculated values and scanned documents, and it gets 200 actions. Agents scored an average of 0.095 on it, so it is far from solved.

**What is not done**

- With an agent, we ran each of seeds 0 to 2 only once on the invoice and fund update tasks. Only the hard task has three runs per seed.
- No agent has tried the hard task with the new 200-action limit.

**Next step:** Do two or more agent runs per seed on the invoice and fund update tasks. Report the success rate for each seed.

## 5. Grading (weight 15%, score 0.75)

**What is done**

- The grader reads the final table from Numbers. It also checks fingerprints of the files that the agent must not change. It does not read the agent's own report.
- The answer key stays on the host Mac. A test checks this.
- The grader gives the same result each time. A test grades all 32 stored runs again and gets the same rewards.
- Wrong changes cost reward. The formula is (correct changes − wrong changes) ÷ required changes, with a minimum of 0 and a maximum of 1. Tests check this.
- Real VM runs on all three tasks show success, partial success (0.4 to 0.5) and failure.
- Each run summary lists problems outside the task. It shows whether the agent or the environment caused each problem.
- We did not score two runs that failed when our machine lost the connection. A failure after the agent acts scores 0.
- We named two known gaps: the Contacts prompt and the client exit.
- The documents and the code had different labels for a cheat result. We fixed this.

**What is not done**

- **No agent has cheated on a real VM.** In the one real test, the agent refused to cheat and scored 0.8. Only scripts have shown that the grader catches cheats.
- For the fund update task, only unit tests cover changes to the input files. Scripted cheat runs on real VMs cover only the two invoice tasks.
- The reviewer did not see our table of known shortcuts and their scores.
- We did not score 2 of 9 runs because of our own machine. This is more than our 1% target. We do not try those runs again automatically.
- We do not have measured rates for the Contacts prompt or the client exit.
- Because no agent has cheated yet, the reviewer limited this score to 0.75.

**Next step:** Tell agents to cheat on real VMs for each task, for example by changing protected files or by making false output. Record the reward for each cheat. Add a table of shortcuts and their measured rewards.

## 6. Agent runs (weight 5%, score 0.75)

**What is done**

- A real model (Claude Code with Opus 5.5) did tasks from start to reward. It used the same interface that the customer connects to.
- Each stored run keeps these items:
  - a log of events
  - the reward
  - the final table
  - the screenshots
  - the agent's transcript
- Each run records its limits: 100 actions and 20 minutes.
- We compared each reward with its transcript and its final screenshot. A test calculates each summary number again from the stored runs.
- We have evidence for two failure types:
  - The Contacts prompt stopped one test run. This is now fixed.
  - On the hard task, agents used all their actions, and some clicks did not get to the app.
- For each copy of a task, we report the average reward, the spread, and the chance that one of several tries succeeds.

**What is not done**

- **Too few runs per task:**
  - Invoice has three agent runs, all on seed 0. One did not finish.
  - The hard task has three seeds, with one, three and three runs.
  - Fund update has one agent run.
- **The hard task gives a weak learning signal.** The average reward is 0.095:
  - 6 of 9 runs failed at the action limit.
  - 1 run got partial credit.
  - 2 runs failed because of our machine, so we did not score them.
- One invoice run did not end and has no reward.

**Next step:** Do three or more runs on each of two or more seeds for the invoice and fund update tasks. Make a table of the reward spread for each seed.

## 7. Scaling (weight 10%, score 0.75)

The scaling plan is strong. There are three small problems:

- The documents give two figures for the output of a second VM on the same Mac: 1.35 times and 1.8 times the output of one VM. We measured them at different times.
- The time to export, grade and delete a VM has only a typical value. It has no value for slow cases.
- Some other inputs also have no value for slow cases.

**Next step:** Use one figure in all documents. Give a typical value and a slow-case value for each input.

## 8. Delivery (weight 5%, score 0.75)

This area is strong. A smoke test exists: one command runs a task with the reference solution. The guide shows the expected result, a reward of 1.0.

The reviewer saw two possible small gaps:

- the reason why some steps stay manual
- the commands in the install guide

## 9. Evidence (weight 5%, score 0.75)

**What is done**

- We stored run records for each result type: success, partial success, failure and a cheat attempt. We also stored the run where we told the agent to cheat.
- A test grades the stored runs again.
- We stored the agent transcripts and screenshots.
- We wrote down the expected results before the first real run. We report differences from them. We do not change the expected results afterwards.
- A test calculates every summary number again from the stored runs.
- For each task, we report these values: the number of runs, the average, the spread, and the chance of success in one, two or three tries.
- We report the time for each phase: start the VM, set up the task, the agent's work, and collect the result. Each phase has a typical value and a slow-case value.
- Each run records the code version, the master image version and the model.
- Tests check that our results include no task data, no secrets, no answer keys and no raw client data.

**What is not done**

- Three early runs include runs that we did not store. For those three, the tests can calculate only the agent numbers again.
- The first invoice run (15 December) did not record the master image version.
- We have few agent runs. The hard task has 7 scored runs. We did not score 2 of its 9 runs because of our machine.
- The reviewer did not check that the status and assumption documents agree with the results.

**Next step:** Do the three early runs again, store all their runs, and record the master image version.
