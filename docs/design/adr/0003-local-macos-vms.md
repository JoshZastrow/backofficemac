# Local macOS VMs: one golden VM, one clone per episode

Each episode runs in a new clone of a golden VM on the customer's Apple Silicon Mac. The clone is deleted after the episode. The golden VM is the macOS base image plus Numbers.

**Considered options**
- Tart: licence terms, and no built-in screen and input service.
- Cloud Macs (EC2 Mac): a 24-hour minimum charge for each host.
- Containers: they cannot run macOS.

**Trade-offs**
- Apple's licence allows two macOS VMs on each host. So we scale by hosts, not by VMs.
- A person must sign in to the App Store once to install Numbers in the golden VM.
- The base image is a 24 GB download.

**Mitigations**
- `bom install` skips each step that is done, so an interrupted install continues.
- A sweep deletes leftover episode VMs. It never deletes the base or golden VM. (An early version deleted the base VM. A test now prevents this.)
- `bom prune` deletes leftovers. `bom prune --all` deletes everything, after a question.
