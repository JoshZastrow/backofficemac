# Control the VM through the image's CUA service

`sandbox.py` starts, clones and deletes VMs through the sandbox's local HTTP API. It sends screenshots, clicks, keys and shell commands through the CUA service in the base image, over a WebSocket.

**Why.** The CUA service runs in the VM's desktop session. It already has the macOS screen-recording and accessibility permissions, so no person must accept permission dialogs. Two small clients (HTTP and WebSocket) are enough.

**Considered options**
- The CUA Python SDK: a larger dependency and one more layer.
- The sandbox's command line in a subprocess: slower, and harder to test.

**Trade-off.** We depend on the service's JSON commands, which have no published version.

**Mitigation.** Only `sandbox.py` talks to the VM (contract C4). Tests use a fake sandbox that keeps files in a folder. The measured screen is 1024x768, and we do not scale coordinates.
