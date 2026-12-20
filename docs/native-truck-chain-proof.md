# One SCO truck, from a revised estimate to local receiving

A [disposable clean-install test](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50640763396/job/156260236875) ran the whole chain on one seeded Cocoa Ridge truck (`d9882c88…`) with a 2 GiB limit. The warehouse clock was **14 Dec 2026, 08:00 UTC**. This is test evidence, not a claim about live warehouse or supplier activity.

1. **Amend the estimate.** A synthetic UBL 2.1 DespatchAdvice passed the official schema and went through the local SCO Production request/reply. This changed the existing estimate from Dec 8 to Dec 9, both at 09:00 UTC. It did not change the three shipment lines or record an arrival.
2. **Chase the same truck.** SCO refreshed the stale shortage issue. The operator took option 1 through Workflow for the same truck and Candy Canes shortage, then recorded a synthetic confirmation locally. A confirmation is not a receipt, and no message was sent.
3. **Reconcile what arrived.** The local operator recorded every line. The accepted units became one native inventory lot. Rejected or missing units did not enter stock and did not create a new PO or replacement shipment.

| Seeded item | Dispatched | Observed | Accepted into stock | Rejected | Short |
| --- | ---: | ---: | ---: | ---: | ---: |
| PART015 | 60 | 60 | 0 | 60 | 0 |
| PART002 | 370 | 0 | 0 | 0 | 370 |
| PART001 (Candy Canes) | 440 | 430 | 420 | 10 | 10 |

Eligible Candy Canes stock rose from **70 to 490** and the same truck contributed **zero future inbound**. Retrying the same receipt returned the original record without adding stock again. Both earlier Undo actions (the ETA amendment and the Workflow chase) refused after receipt, leaving arrival and stock intact.

[Open the measured JSON](native-truck-chain-receipt.v1.json) or compare it with the [original CI artifact](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50640763396/artifacts/17372052872). The public copy omits local operator and technical audit identifiers and records both source checksums. The [test](../examples/native-receiving/test_local_truck_chain.py) matches native IDs across separate records; the product does not save an automatic link between those workflows. There is **no external delivery or partner acknowledgement**: the SCO reply here is internal to the local Production. This test never used the public demo or a supplier system.
