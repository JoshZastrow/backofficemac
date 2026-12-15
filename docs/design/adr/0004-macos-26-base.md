# The base image is macOS 26

The VM runs macOS 26, because the App Store gives Numbers only to macOS 26 for a new Apple ID. A VM cannot run a newer macOS than its host, so the customer's Mac must have macOS 26 or later.

**Considered options**
- macOS 15. It matched the first development Mac. The App Store gives the macOS 15 version of Numbers only to an Apple ID that already owns it.
- macOS 27. No published base image with the CUA service exists yet.

**Trade-off.** A customer on an older macOS must upgrade first. A company that controls OS upgrades can stop this.

**Mitigation.** The manual and the hardware check on the site tell the customer before the install.
