# Two planes: the agent sees pixels; grading uses a separate channel

The agent gets only screenshots and input: click, type, key, scroll, wait and submit. Setup and grading use shell commands and file copy, which the agent cannot call. The answer key stays on the host and never enters the VM.

**Why.** The agent cannot read or change the answer key, the grader or the setup.

**Trade-off.** The agent gets no accessibility tree. The agent can still open Terminal inside the VM, because macOS does not stop it.

**Mitigation.** Terminal in the VM cannot reach the answer key, because the key is not in the VM. The grade uses only the final table and the hashes of protected files (ADR 0007).
