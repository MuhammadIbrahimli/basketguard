# What is running in the online demo?

[Read the demo's packaged build fingerprints](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info). No login or warehouse seat is needed. This read-only endpoint reports:

- **App inputs:** the packaged BasketGuard application classes, selected setup and cloud configuration, Python logic, KPI and SCO definitions and dashboard assets.
- **Seed inputs:** the bundled contest CSVs, additional demonstration CSVs and XML notices, and the cached demonstration weather file. This is not a checksum of the current warehouse. Decisions, visitors, and weather can change that state without changing the packaged inputs.

These are SHA-256 fingerprints of a named set of input files, not a deployed Git commit or the digest of the complete image. The endpoint reads a small record generated when the image is built. It sends `Cache-Control: no-store`; compare the endpoint before and after reloading the dashboard if a rollout is underway. A match verifies the listed build inputs across the two observations, not that every tab, proxy cache or running database is on the same revision. A normal local or IPM install can report `unavailable` because it has no Developer Cloud build record.

## Reproduce the comparison

From an exact checkout on a system with Python 3, run:

```sh
python3 cloud/build_info.py
curl --fail https://basketguard.developer.iris-cloud.app/api/basketguard/build-info
```

Compare both digest fields. For exact inputs, use a checkout from a successful [Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/workflows/install-and-test.yml) run, not a moving branch name. The clean-install job writes the expected fingerprint from the same checkout as its new native decision and Undo receipt; the image job checks that the freshly built container serves those exact fingerprints. The older [published native receipt](native-decision-proof.md) remains evidence of its own checkout, not of a later one.
