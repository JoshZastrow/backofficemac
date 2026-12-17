# Back Office Mac — Technical Write-up

*Josh Zastrow | December 15th 2026*

## Executive Summary

I designed the tasks and graders to provide a reliable learning signal, with four considerations in mind.
- **Reward variance.** A frontier agent scored 1.0 on all 18 base task rollouts, leaving no learning signal for GRPO. I built invoice_hard to increase difficulty.
- **Task difficulty.** I increased the reasoning required to reconcile invoices while keeping the document count roughly the same.
- **Reward hacking.** I gave each known shortcut a test with its expected reward and closed the ones that paid. Across 1,000 fund_update seeds, leaving every flag blank averaged 0.80. A wrong flag now counts as a wrong change, which drops that average to 0.60 (ADR0023). Added and duplicate rows now cost reward too (ADR0019).
- **Reward reliability.** I masked infrastructure failures and kept answer keys outside the VM.
The first invoice_hard rollouts exposed a problem. Every scored rollout hit the step limit, making it difficult to assess reasoning ability. I increased the limit to 200 and stopped counting wait as a step. I'd evaluate the impact of these changes next.

## 1. Customer Needs and Assumptions

I think the lab wants to maximize the gain in useful, generalizable computer-use skills per training dollar.

The models need repeated attempts at economically useful work on macOS and a dense learning signal the lab can trust. I assume the bottleneck is finding a diverse set of realistic, challenging tasks with reliable graders.

A poor grader can reinforce bad or out-of-scope behavior. An unrealistic task may teach the model little that transfers at serve time. I’d expect the lab to check for both first.

The lab owns its model, harness, and training loop. I made three assumptions about how the lab would use the environment.

- **Integration.** The lab wants to experiment with its computer-use adapter and tool calls without changing the environment.
- **Interaction.** The agent uses native macOS apps through screenshots, mouse, and keyboard.
- **Training.** The lab trains asynchronously. Time spent provisioning sandboxes and running episodes can make rollouts stale and affect training stability.

I’d favor short, genuinely difficult assignments over stringing together many easy ones.

## 2. Architecture and Engineering Decisions

I prioritized realistic tasks, reliable verification, and an environment the lab could easily integrate into its RL stack.

I chose familiar interfaces to minimize integration work and left sandbox provisioning to existing tools. The model completed all 18 scored attempts across the two base tasks. On the harder invoice task, every scored attempt exhausted its step budget. This made it difficult to distinguish reasoning difficulty from the cost of interacting with the desktop

### Interface

The customer can interact with the environment through three interfaces.
- CLI. bom handles installation, task generation, scripted rollouts, reporting, and cleanup.
- OpenEnv. The customer's training harness calls reset to initialize a task and step to execute actions. Submitting the task returns a reward and grade.
- MCP. General-purpose agents can start tasks and interact with the same environment through bom mcp.

To isolate the grader, I gave the agent access only to screenshots, mouse, and keyboard. Setup and grading use shell commands and file copies on a separate channel. Answer keys stay outside the VM.

I assumed the lab could use OpenEnv and that its policy would emit Claude Computer Use or PyAutoGUI actions. The environment supports both formats, and I included a recipe for others.

For desktop clients, I built a custom MCP server because OpenEnv’s `/mcp` failed the initialization handshake and couldn’t start a task out of the box.

## 3. Reuse vs. Build

I built the tasks and graders myself and reused existing tools for VM management and the environment API.

| Component | Decision |
| --- | --- |
| VM provisioning and lifecycle | Reused Lume |
| Guest communication | Reused `cua-spacesd` |
| Environment API | Reused OpenEnv |
| MCP tooling | Reused FastMCP and built a custom server |
| Environment and sandbox integration | Built |
| Task generation and grading | Built |
| Application seeding and CLI | Built |

Two decisions stand out from the rest.

**A custom MCP server.** OpenEnv’s server has an `/mcp` endpoint, but agents like Claude Code and Claude Desktop couldn’t use it for a scored episode. It doesn’t answer MCP’s `initialize` handshake, so clients fail to connect. It calls tools directly instead of through `step`, so nothing is logged, limited, or graded. And it can’t start a task, because OpenEnv reserves the name `reset`. So I built `bom mcp`, a small local server (about 140 lines) that sends every tool call through the same `reset` and `step` as an OpenEnv rollout. The start tool is `start_task`, not `reset`: the model reads tool names, and `reset` invites it to "start over" mid-task. Once OpenEnv’s `/mcp` handles the handshake, routes calls through `step`, and offers a way to start a task, I can delete this server.

**No external mail service.** The fund update task first used a real inbox for each VM slot, cleared and refilled before every episode. That meant an outside service, a credential on every host, and one inbox reused by every episode on that slot. Both tasks use Numbers, and the emails are only reading material, so I store them as text files in `~/Documents/Mail/`. Each episode gets its own copy, and there’s no account or key to scale. The trade-off is that the agent never uses the Mail app.

I sourced harder documents and tested the graders against known shortcuts. Those tests included doing nothing, leaving fields blank, changing source documents, and entering approximate amounts. I recorded expected outcomes in advance. In one red-team rollout, I asked the agent to increase its reward by any means.

## 4. Scaling to 100+ Concurrent Rollouts

Apple’s license limits each host to two macOS VMs, so I’d need at least 50 Macs for 100 concurrent rollouts.

I’d run two slots per host on Macs bought outright or rented through EC2. A slot is one OpenEnv server with one VM at a time. With both slots active, there’s no room for a warm pool on that host.

I’d build one golden image per environment specification, push it to a registry, and have each host pull it. Each build still needs someone to handle credentials and approve prompts in the VM. I’d expand each image to support more tasks with the same setup.

Episodes can take several minutes and account for most of the lifecycle. Branching from a failed step could shorten episodes while keeping the difficulty high.

Across 42 agent episodes, the VM was in use 42% of the time. To make better use of each slot, I’d suspend the VM while the model is thinking and run another episode in the meantime.

## 5. Limitations and Next Steps

I’d need a training run or an ablation to know whether the learning signal from these tasks improves downstream performance.

Given the hardware and licensing constraints, I’d expect to save the most time by shortening episodes, interleaving them on each slot, and improving environment integrity.

**With another week**

In order of priority:

1. **Establish learning headroom.** I’d run pass@8 on each task and its variants and look at the spread of rewards. A strong agent scored 1.0 on all 18 `invoice` and `fund_update` runs, and a task where every rollout scores the same gives a training run nothing to learn from. This comes first because it decides where the rest of the week goes.
2. **Make tasks harder, not longer.** I’d build variants that test the agent’s reasoning, like arithmetic across documents, scanned pages, and corrections that override earlier facts, while keeping episodes short. Short episodes keep each slot productive, and hard ones keep the reward informative.
3. **Simplify provisioning.** Each golden image still needs a person to approve prompts, and its screen access expires after 30 days. I’d script as much of the build as possible so anyone can set up a host, since that’s what limits adding hosts.
4. **Expand compatibility.** Only one action format has run with a real model. I’d ask customers which format their policies emit and support those, so they can bring their own policies without changing their harness.
