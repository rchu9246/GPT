# V11.2.2 range-based corporate-action completeness — 2026-12-22 Taipei

Starting candidate 2ba9f72f9b66f2400960e0a9a2c76dba5e83dbdf.
Partial evidence acceptance; do not unlock shadow execution or V11.3.

## Official records
The range 2026-04-08 through 2026-12-22 was explicitly selected and verified
in the public TWSE report UI. All displayed rows captured and hashed; these
are rendered cells, not original HTTP bytes. No latest financial statements
were used. Five report receipts: ex-right/dividend 1,313 rows (878 four-digit
codes >=1000); reduction resumption 19; face-value resumption 1; news-related
halt/resume 411 (14 four-digit codes >=1000); current financial-abnormality
stop list 0 on 12/22. The last is a current limited-purpose list, not proof of
absence of other prior trading stops. TWSE TWT49U excludes combined dividend
with cash-refund/split reduction; organizational stops require issuer filings.
ETFs/warrants outside historical four-digit filter are not strategy candidates.
The report's returned rows are complete for the observed query, not a claim
that all corporate action classes, entitlements or effective dates are complete.

Cross-reconciled 353 eligible stock symbols from the unchanged anchored 12/22
snapshot with reported actions in its full 123-session lookback: 248 have
one or more report events. Of the 45 reference held symbols on 12/18, 32
overlap the lookback event inventory. These are risk leads, NOT 248 invalid
prices or evidence that all 32 were held on the relevant entitlement date.
28 symbols implicated in the 29 prior score differences have 26 report events
over the broad range. Exact per-symbol 20-observation windows of the affected
target events overlap 2 signals, both 10/12 involving 6834 on 10/02; no causal
proof, no score replacement. Five current X flags remain unclassified
(1418,1516,5906,6921,7874); three 12/22 ex-right events match the prior receipt.
No repeat of unchanged replay or historical cache export.

## Targeted issuer detail
TWSE 6834 10/02 detail confirms PAID subscription rights: 90.42502724
subscription shares per 1,000 held at NT$80, zero free shares and zero cash
dividend, not an automatic free-share entitlement. Using total capital issue
and old shareholder subscription figures, diagnostic reference 115.48867
is within NT$0.01 of official 115.48; rounding convention not certified.
TWSE 6141 detail confirms stop 12/10, exchange ratio 793.97283000 new shares
per 1,000 old, zero cash refund, and diagnostic reference 33.691329 versus
33.69 official 12/21. No assumption of share rounding, account eligibility,
exercise decision, payment date or fractional settlement. No account values
changed. These reference calculations are diagnostic, not fills.

## Safety and acceptance
- 345/345 local tests passed, including 13 additional tests (scope, count,
  sequence, return dates, capture hashes, bounded empty current list, negative
  values, separate reference/entitlement, no authorization).
- Two independent audit invocations agree exactly with the compact receipt;
  original historical manifests verified against prior receipt hashes on each
  invocation. 12/22 candidate digest still equals anchored receipt.
- Private ZIP 8 entries, CRC pass, 50,184 bytes, SHA-256
  8df7ebc324de49f4291dece027338b91aac83a7171f06b460edea0bf54391015.
- Candidate 54 / originally sealed 49 unchanged, 29 differences unchanged,
  new forecasts/fills/qualification days 0. No paid service, no workflow
  dispatch. Only candidate branch code, test and compact receipt changes.
- Restore gate remains blocked on per-issuer rights/entitlement evidence,
  combined and organizational actions, five X flags, original as-used
  historical inputs and independent pre-signal time. Candidate audit does
  not implement a production account adjustment or integrate with live site.

Next: first prioritize historical exact-window overlaps and actual held-on-event
dates; distinguish optional subscription from mandatory corporate action.
For new independent observation, define a separately identified forward-only
account epoch and validate pre-signal anchoring and next-open accounting, without
retroactive qualification or overriding existing gates. Any separation of
unprovable historical replay from future observation must preserve the explicit
historical block and not silently change the existing strategy universe.
