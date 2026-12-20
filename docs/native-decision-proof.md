# Native SCO proof: one decision and Undo

No sign-in or demo seat required. This is a fixed record of a passing test on a fresh SCO install with contest sample data. It is not the current state or deployed commit of the cloud demo.

The test chose **Chase Cocoa Ridge Chocolatiers' late truck** through native SCO Workflow. It read the same shipment through SCO's Data API before deciding, after deciding, and after Undo. The decision recorded a requested arrival only: it did not contact the supplier, confirm receipt, or change the estimate.

Native record: `SC_Data.SupplyShipment` · `d9882c88-e199-4d8b-a7c6-42243814230c`. All times are UTC.

| Native field | Before | After deciding | After Undo |
| --- | --- | --- | --- |
| `requestedTimeOfArrival` | `2026-12-10T09:00:00Z` | `2026-12-14T08:00:00Z` | `2026-12-10T09:00:00Z` |
| `estimatedTimeOfArrival` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` |

Verified on December 20, 2026: [passing GitHub Actions run 50564325890](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50564325890) · [tested CI checkout `e17bfc78167290cf23053c811a5a35ecbca57b34`](https://github.com/MuhammadIbrahimli/basketguard/commit/e17bfc78167290cf23053c811a5a35ecbca57b34) · [PR head at the time `ad2657b450c756e4aedc9be42aed9c0721780e5c`](https://github.com/MuhammadIbrahimli/basketguard/commit/ad2657b450c756e4aedc9be42aed9c0721780e5c). The exact tested checkout was GitHub's temporary merge commit for the pull request, not the cloud build. GitHub may require sign-in for job logs; this page records the observed values for readers without an account.

[Read the test at that checkout](https://github.com/MuhammadIbrahimli/basketguard/blob/e17bfc78167290cf23053c811a5a35ecbca57b34/tests/test_api.py) · [Open the read-only dashboard snapshot](https://muhammadibrahimli.github.io/basketguard/)
