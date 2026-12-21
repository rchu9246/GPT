# V11.2.1 — Confirmed halt and safe recovery candidate

Status: HALT_RECOVERY_PREVIEW_PASS_NOT_SEALED. Paper only, no deployment or production ledger writes.

## Incident and authority

The existing V11.2 independently reviewed official TWSE announcement 1151703676 (published 2026-12-15) confirms 6957 halted on 2026-12-16. Announcement 1151703691 (published 2026-12-16) confirms resumption on 2026-12-17. URLs and quote references are pinned in config/v11/halt_recovery_receipt.json. The receipt is a manually reviewed, incident-specific reference, not a signed data feed, and not a general halt registry. The announcement effective dates were independently rechecked on 2026-12-21.

The prior actual close was 496; no OHLC on the halt day; the independently reviewed resume report showed an actual open of 525 and close of 446.5. The preview never manufactures a halt-day OHLC bar. Only this confirmed symbol/session can use the previous close as an explicitly indicative mark. Other missing held marks, contradictory quotes, missing intermediate sessions, untrusted receipt or changed evidence are rejected. Orders are only hypothetically deferred, and the following observed open is not a fill. No claim about achievable execution or liquidity is made.

## Evidence and result

Reproduction:
```
python -m automation.v11.halt_recovery /path/to/extracted/failed-artifact
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
```

Actual archived artifacts: successful run 49709885656 artifact 16958418395; failed run 50317460472 artifact 17237030122. SHA-256 and complete preview are recorded in halt_recovery_preview_20261221.json. Failed archive differs only by an additional 2026-12-16 market evidence file. All 171 files rehashed after preview; no differences. The preceding reconciliation verifies 49 sealed sessions, 18 accounts, 882 account-days, 4321 ledger events, 2000 paper fills and 49 official index closes. No pending targets and no scheduled rebalance on the incident day.

- Affected positions: weekly H2 TOP20 80 shares; monthly H2 TOP20 87 shares; total 167, indicative valuation NT$82,832.
- Confirmed sealed equity through 2026-12-15: NT$15,707,426.51153375; net PnL -NT$2,292,573.48846625.
- Unsealed 2026-12-16 indicative equity NT$15,890,603.01153375; indicative net PnL -NT$2,109,396.98846625 (-11.7188721581%); day change +NT$183,176.50. These are independent shadow account totals, not real invested funds or certified account performance.
- No fills generated, no targets consumed, no new qualification days, no existing manifest rewritten.

## Remaining gates (V11.2.2 recommended)

The artifact contains 50 evidence sessions; full signal engine requires 60 valid history observations, with enough per-symbol warmup and point-in-time eligibility. Full timestamped market coverage through subsequent sessions has not been acquired; the manually reviewed 6957 resume quote alone cannot validate whole-portfolio accounting. Corporate actions and execution assumptions remain unverified.

Acquire official source evidence for the necessary pre-start warmup and all subsequent sessions (12/17 onward), verify trading session calendar, timestamps, corporate actions, eligibility and per-symbol history, then build a separate transactional engine candidate for holding valuation and deferred paper orders. Validate missing/contradictory data and exact first tradable open, partial execution, idempotent retries, rollback, and no-lookahead. Replay sequentially in a copy, compare all historical sealed data and independently reconcile all accounts before considering production recovery. Do not use this preview for the official dashboard, qualify strategies, modify main, or enable live trading.

No GitHub Actions run requested. No workflow or production files modified.
