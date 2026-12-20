# Native SCO proof: one decision and Undo

No sign-in or demo seat required. This receipt records a test on a fresh SCO install with contest sample data. Both packaged-input fingerprints from the same checked-out revision matched the live build record during an anonymous GET on **December 20, 2026 at 09:22 UTC**. That check did not run any cloud writes.

## What the clean-install test observed

The test chose **Chase Cocoa Ridge Chocolatiers' late truck** through native SCO Workflow. It read the same shipment through SCO's Data API before the decision, after the decision, and after Undo. The decision recorded a requested arrival. It did not contact the supplier, confirm receipt, or change the estimate.

Native record: `SC_Data.SupplyShipment` · `d9882c88-e199-4d8b-a7c6-42243814230c`. All times are UTC.

| Native field | Before | After deciding | After Undo |
| --- | --- | --- | --- |
| `requestedTimeOfArrival` | `2026-12-10T09:00:00Z` | `2026-12-14T08:00:00Z` | `2026-12-10T09:00:00Z` |
| `estimatedTimeOfArrival` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` |

Source: [exact tested checkout `5bff87b6f4a4ad5e10d379b10a385aa47f8fa8a3`](https://github.com/MuhammadIbrahimli/basketguard/commit/5bff87b6f4a4ad5e10d379b10a385aa47f8fa8a3) · [native readback test](https://github.com/MuhammadIbrahimli/basketguard/blob/5bff87b6f4a4ad5e10d379b10a385aa47f8fa8a3/tests/test_api.py) · [passing GitHub Actions run 50602798899](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50602798899). The [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50602798899/job/156141318862) recorded the before/after/Undo values and computed fingerprints; the [cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50602798899/job/156141318771) compared its freshly built image to the same checkout over HTTP. GitHub may require sign-in to view job logs.

## Check the deployment match yourself

Open the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) and compare it to the two fields below, or run this from a checkout containing the verifier:

```sh
python3 scripts/check_live_build_match.py \
  --app e3f8a12ff6e04e53601057d8e76b2cf5c757669af46b21c09897a5144a93efb4 \
  --seed b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2
```

A match means the live image reports the same **listed app inputs and bundled seed inputs** that the clean-install checkout tested. It does not identify the deployed Git commit, the whole image or the current database, or establish that someone exercised the workflow on the live demo. If you see a mismatch after another deploy, this page remains proof of the pinned checkout only. [Fingerprint scope and method](build-provenance.md) · [Read-only dashboard snapshot](https://muhammadibrahimli.github.io/basketguard/).
