# V11.2.2 — Prospective observation startup

2026-12-22 Asia/Taipei. Candidate branch only. Epoch
V1122_INDEPENDENT_FORWARD_20261222_A, genesis SHA-256
22181c4246b7c63114baeda44b7d9e7b6cc7eb369e7f98bc2e9029deec75d9e0.

The first eligible observation is strictly later than 12/22. 12/23 is the
earliest calendar candidate, not a guaranteed market session or trade. TWSE
announcement 1150207467 dated 115/12/11 confirms 12/25 closure:
https://www.twse.com.tw/zh/announcement/announcement/detail.html?1406F680F50611F19A80005056BE3760=

## Stage 1: Daily capture
Use TWSE official date-specific MI_INDEX ALLBUT0999 HTML (or explicitly
labelled complete rendered DOM table cells). Obtain the official exchange
calendar and daily corporate-action, reduction, organizational change and
halt reports separately. Do not infer a closure from a failed download.
Only a same-day Taipei capture from 16:00 onward is accepted by the staging
CLI; this is a conservative monitoring window, not an official publication
timestamp. The parser validates the report date, type, index, rows and
OHLC, with conservative minimum coverage checks. Missing/partial tables
fail closed. Existing receipt and byte content must match; no overwrites.
The production store is never used.

Example (only with actual same-day official source capture):
```sh
python -m automation.v11.prospective_observation --session YYYY-MM-DD \
  --capture /path/to/real/capture.html --capture-kind OFFICIAL_HTML_BYTES \
  --source-url 'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=YYYYMMDD&type=ALLBUT0999&response=html'
```

The collector validates structure, not authenticity of caller-supplied bytes,
nor an independently verified calendar, publication or pre-signal timestamp.
Stage capture bytes, normalized bytes and the immutable receipt together;
if a scheduler uses ephemeral scratch, preserve exact bytes privately,
with SHA-256 and readback, before reporting evidence persisted.
No historical backfill for missed days. The 12/22 reference is not a new
epoch observation.

## Stage 2: Admission remains blocked
A future complete qualification transition must independently verify the
calendar, point-in-time 180-day source/ranking evidence, all relevant
corporate-action/entitlement and halt coverage, and independently verifiable
pre-signal time. Then and only then may a separately tested implementation
emit signals. It must seal targets before the next verified open; simulate
only, reconcile 18 independent accounts, include costs and account for
corporate actions, and count a qualifying day only after complete immutable
evidence. No user-supplied boolean unlock or self-declared timestamp.
No runtime for signal or fill authorization is installed by this change.

Local regression: 366/366 PASS (10 additional tests). Boundary date rejected
with zero observations, signals, fills or qualifying days. No GitHub Action workflow changes,
no paid services, no production/main changes, no real trades, no V11.3.
