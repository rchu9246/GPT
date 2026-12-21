# V11.2.2 continuation — 2026-12-22 Taipei

Status: HELD_POSITION_PREVIEW_ONLY / isolated transaction candidate tested / production blocked.

## Evidence recovery

Retrieved the previously reviewed 12/18 failed artifact (17237030122, SHA-256 32857d385810b2a34dc19c1925bb4d83dff7147d1db21d8984e44a6f7c0bb220) and original five official HTML files from the saved evidence archive (SHA-256 bcf637d085f7c115fe1476753d8970bc71c45ee19daf17ef51c0fc49674308aa). Latest workflow artifact 17461084819 (12/21 run 50858611167; ZIP SHA-256 3300b6832be9851e7ddca10c371e49c4234a19d1e1e0c8850ef460917a63e472) contains the exact same 171 file names and uncompressed bytes as the earlier failed artifact. It does not provide later market evidence.

The alternate official TWSE public report:
https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261218&response=html&type=ALLBUT0999
was readable as indexed web text. Its report heading and TAIEX close 38,437.38 match the known session; the direct raw download is still denied. An initially surfaced generic report resolved to 12/21 rather than 12/18 and was rejected. From the correctly dated official page, captured the numeric OHLCV fields of all 45 distinct held symbols with source line references. No missing or conflicting held rows. The receipt is hash-pinned and scoped to a held subset; this is not full-market/raw report authentication. No invented quotes. Independent official ex-right report for 12/18:
https://www.twse.com.tw/rwd/zh/exRight/TWT49U?endDate=20261218&response=html&startDate=20261218
lists only 00728 and 00918, not held symbols; that report does not cover all corporate actions. Full corporate-action certification remains false.

## Mark-only estimates

All 18 unchanged accounts were independently valued from the available quotes (no pending order as of sealed boundary; no rebalance on 12/16-18). 12/21 uses full official report but explicitly freezes existing positions; nine weekly strategy close signals require the unavailable point-in-time warmup. No signal or execution was run or inferred. All 171 original files remain unchanged. Repeat output is byte-identical.

| Session | Indicative equity NT$ | Indicative cumulative PnL NT$ | Scope |
| --- | ---: | ---: | --- |
| 12/15 | 15707426.51153375 | -2292573.48846625 | sealed |
| 12/16 | 15890603.01153375 | -2109396.98846625 | prior unsealed |
| 12/17 | 16226927.71153375 | -1773072.28846625 | prior unsealed |
| 12/18 | 16315524.61153375 | -1684475.38846625 | held-only mark |
| 12/21 | 16481234.41153375 | -1518765.58846625 | frozen position, no rebalance |

No fills created, no days added, 49 confirmed sealed days. 53 full-report/history dates remain (the 45-row subset is NOT a 54th full-market day). Initial cash NT$18m total across independent simulated accounts. No real execution.

## Isolated candidate

Added transaction_candidate.py, an intentionally disconnected candidate which stages all accounts and only emits an isolated result bundle. Tests cover calendar gaps, signal dates, invalid/missing quotes, contradiction with halts, deferral, first resumed open in explicit scenarios, pre-open caps, partial quantity, sell/buy fees, insufficient cash, oversell, atomic publication, identical retry and conflict rejection. The fixture caps/halts/order quantities are supplied inputs, not verified real market authority. No broker or V10 runtime changes; no claim that open volume or real fills are achievable. Candidate is quantity-based and does not implement full V10 rebalance weighting, cost-basis ledger or cross-day production orchestration. Those remain integration gates.

276/276 local tests PASS (14 new); no new GitHub Actions run requested.
Reproduce:
```
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
python -m automation.v11.held_replay /path/to/extracted/failed-artifact /path/to/official-html
```

## Remaining work

Acquire the full 12/18 dated official raw report and point-in-time pre-start warmup (at least 60 valid observations per candidate symbol). Verify corporate actions and as-of eligibility. Integrate and reconcile the original V10 weight/target rules and next-session execution in a staged copy, including position/cost-basis ledgers, pending-order lineage, retry across days and independent all-account reconciliation. Only then consider sealing forward recovery or dashboard deployment. No V11.3, no main or production mutation and no paid service.
