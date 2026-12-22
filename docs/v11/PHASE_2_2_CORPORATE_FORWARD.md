# V11.2.2 corporate actions and current-session capture — 2026-12-22 Taipei

Partial evidence acceptance; execution and production remain blocked. Starting
candidate 3f312a2bcf8eb9111b1eda8166f5f3470b5d78c6. No V11.3.

## Source review and historical diagnosis
- TWSE official 12/22 full market HTML report (rendered DOM cells, not raw HTTP
  bytes): https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261222&type=ALLBUT0999&response=html .
  Captured 58 index rows and 1,408 daily security table rows including title and
  header. 1,406 security rows; 1,088 valid four-digit stock OHLCV rows, 8 without
  usable OHLC, 8 four-digit X flags. Benchmark 38,667.49; prior 39,520.69 minus
  the report's 853.20 point difference reconciles. Independent FMTQIK search
  result ended 12/21; no independent 12/22 close certification claimed.
- TWSE official TWT49U query via visible date selectors:
  https://www.twse.com.tw/zh/announcement/ex-right/twt49u.html .
  Captured all 150 rows from 09/08 through 11/04 (first 11 columns, excluding
  links and latest financial statements that could reflect later information).
  One direct intersection with the 28 implicated symbols, 6834 天二科技 on
  10/02, ex-right reference 115.48 and pre-action close 119.50. 10/01 normalized
  close independently matches 119.50. Both 10/12 TOP20 weekly target events
  include this symbol. This establishes overlap only, not the cause of the
  original ranks, as-used input, adjustment ratio, or accounting entitlement.
  29 target-score differences remain, no historical rewrite. 04/08, 04/09
  dated full-market reports again inaccessible via public web retrieval; no
  access-control bypass or new cache export.
- TWSE TWT49U 12/22 official report
  https://www.twse.com.tw/exchangeReport/TWT49U?lang=en&response=html
  displayed 1727, 4562, 6924 as ex-right events, all three cross-matched to X
  flags. Five remaining four-digit X symbols have no verified event
  classification in this run. TWSE TWTAUU 12/21 official report
  https://www.twse.com.tw/zh/announcement/reduction/twtauu.html
  confirms 6141 capital-reduction resumption, 26.75 prior close and 33.69
  reference. Neither reference-price report proves cash/share change or
  full security-day corporate-action coverage; TWT49U specifically excludes
  some combined dividend/reduction or split-reduction events. Do not apply
  unverified corporate-action adjustments. No full split, reduction or
  stop/resume coverage, and no historical effective-date entitlement proof.
- 16 unique symbols are explicitly quarantined as risk evidence; this is
  advisory output in the isolated audit, not a production universe change.
  The 12/22 snapshot retains the original eligibility logic including any
  flagged symbol that was otherwise eligible. All prospective shadow orders
  remain blocked globally, not simply those 16 symbols.

## Current session candidate
- Previous two private evidence archives match expected SHA-256 and CRC;
  all previous 49 manifests and 170 normalized days verified, restored then
  cross-checked with the 12/16–21 extension (174 prior normalized days).
  The 12/21 manifest was independently rebuilt and its digest matches the
  previous anchor. Both original archive bytes remained unchanged.
- The 12/22 input snapshot was produced from 175 known distinct daily
  inputs, with 123 expected/lookback sessions and no missing expected
  sessions in that window. Eligible 353. Total candidates 54, sealed 49.
  Snapshot digest d7f3250761649b216e202f15f0d74ded2374730bdaf9c87e07ba10211e2c3115.
  Anchor contains input/audit/registry digests, not a forecast. This capture
  is from the current calendar session after close, before any new shadow
  signal issued by this audit. Commit identity is not independently trusted
  timestamp certification. No trades, signals, qualification days, or
  profit were created, and past sealed accounts were not overwritten.
- Private evidence ZIP 129 entries, CRC pass, 3,310,017 bytes,
  SHA256 c8832096c708907b46cf0555826b76e154561b993c5b8d72fa7b6a9adf3f1786.
- 332/332 local regression tests pass, including 10 new tests for partial
  coverage fail-closed, contradictions, gap, untrusted capture, temporal
  overlap, no score repair, and corrupt prior archive. Test data are test-only.
  No new workflow or action dispatch, no paid service. Only candidate code,
  tests, and compact receipts intended for designated branch.

## Next gate
Complete range-verified corporate-action coverage (ex-rights/dividends,
splits/face-value changes, capital reduction, suspension/resumption),
reconcile any affected strategy lookback and portfolio entitlement without
changing the historical records. Confirm independent capture time against a
future verified session before generating new shadow signals; if unavailable,
continue collecting non-trading evidence and keep the execution gate closed.
Historical 29 differences are not certified until original as-used input
evidence is recovered. No production or V11.3 authorization.
