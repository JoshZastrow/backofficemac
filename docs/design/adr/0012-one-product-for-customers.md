# Customers see one product

A customer installs with one command and uses one command, `bom`. Text that a customer reads (the manual, the README, CLI output) does not name the vendors that we use. The VM account will be `backofficemac`, not the base image's `lume`.

**Why.** The customer must understand the product, not our supply chain. A short install is the first test of the product.

**Considered options**
- PyPI. We install from GitHub (`uv tool install git+…`) until the interface is stable. Then every install gets `main`, and we do not manage version numbers yet.
- A separate `bom doctor` command. `bom install` does the same checks, and it can run again.

**Trade-off.** A customer cannot easily see what runs below the product, so it is harder for them to find a fault.

**Mitigation.** The implementation spec names every provider in its Providers table. The manual's troubleshooting section names the commands that repair a failed install.
