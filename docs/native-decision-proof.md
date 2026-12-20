# Native SCO proof: one decision and Undo

No sign-in or demo seat required. This receipt records a test on a fresh SCO install with contest sample data. Both packaged-input fingerprints from the same checked-out revision matched the live build record during an anonymous GET on **December 20, 2026 at 10:29 UTC**. That check did not run any cloud writes.

## What the clean-install test observed

The test chose **Chase Cocoa Ridge Chocolatiers' late truck** through native SCO Workflow. It read the same shipment through SCO's Data API before the decision, after the decision, and after Undo. The decision recorded a requested arrival. It did not contact the supplier, confirm receipt, or change the estimate.

Native record: `SC_Data.SupplyShipment` · `d9882c88-e199-4d8b-a7c6-42243814230c`. All times are UTC.

| Native field | Before | After deciding | After Undo |
| --- | --- | --- | --- |
| `requestedTimeOfArrival` | `2026-12-10T09:00:00Z` | `2026-12-14T08:00:00Z` | `2026-12-10T09:00:00Z` |
| `estimatedTimeOfArrival` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` |

Source: [exact tested checkout `da2210e57dbe116705e7506656dafc1a98d12e65`](https://github.com/MuhammadIbrahimli/basketguard/commit/da2210e57dbe116705e7506656dafc1a98d12e65) · [native readback test](https://github.com/MuhammadIbrahimli/basketguard/blob/da2210e57dbe116705e7506656dafc1a98d12e65/tests/test_api.py) · [passing GitHub Actions run 50611527254](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50611527254). The [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50611527254/job/156168757041) recorded the before/after/Undo values and computed fingerprints; the [cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50611527254/job/156168757246) compared its freshly built image to the same checkout over HTTP. GitHub may require sign-in to view job logs.

## Check the deployment match yourself

Open the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) and compare it to the two fields below, or run this from a checkout containing the verifier:

```sh
python3 scripts/check_live_build_match.py \
  --app e6c3414935a1f4ec08fec771f20687e3003c7d077d5f1854db48643056daef2e \
  --seed b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2
```

A match means the live image reports the same **listed app inputs and bundled seed inputs** that the clean-install checkout tested. It does not identify the deployed Git commit, the whole image or the current database, or establish that someone exercised the workflow on the live demo. If you see a mismatch after another deploy, this page remains proof of the pinned checkout only. [Fingerprint scope and method](build-provenance.md) · [Read-only dashboard snapshot](https://muhammadibrahimli.github.io/basketguard/).
