# V11.2.2 — official quote acquisition and safe sequential recovery

Checkpoint: PARTIAL_SAFE_REPLAY_UNSEALED. No production changes, real orders, promotion or qualification days.

## Sources and results

On 2026-12-21 the official TWSE MI_INDEX JSON endpoint returned a security-denial HTML document. The publicly accessible official HTML reports for 9/30, 12/15, 12/16, 12/17 and 12/21 were retrieved and parsed; the original bytes and hashes are reviewed and pinned in config/v11/recovery_report_receipts.json. Other requested dates, including 12/18, returned a denial or invalid/absent table; no alternate unverified price feed was substituted. 12/18's official daily market statistics separately confirm it is a session (TAIEX 38,437.38), not a holiday. Therefore the 12/21 report must not be replayed ahead of 12/18.

The parser enforces report date/type, exact quote table headers, named benchmark, all row widths, unique symbols, complete positive OHLCV, explicit nontradable rows, reviewed source bytes and expected coverage. Official raw HTML is distinct from historic JSON evidence, so quote comparisons use numeric OHLCV, symbol sets and index rather than pretending raw payload hashes match.

- 12/15: 1,080 tradable stock quotes, 10 no-OHLC rows; all archived tradable OHLCV and index values match.
- 12/16: 1,089 tradable quotes, one confirmed no-OHLC/zero-volume 6957; all archived tradable OHLCV and index values match.
- 12/17: 1,086 tradable quotes; 6957 actual first resumed open NT$525, close NT$446.50.
- 12/21: 1,091 tradable quotes, verified report but not replayed.
- 9/30: 1,087 quotes, only one pre-start warmup date retrieved. 53 unique evidence dates across the archived and newly validated reports (52 through 12/17); minimum 60 per symbol, and the original pre-start point-in-time warmup remains insufficient. This is a count of available evidence dates, not trading days of strategy qualification.

## Isolated read-only replay

Reconcile original prefix (49 sessions, 18 accounts, 882 account-days, 2,000 fills) and validate 2,169 actual archived quotes against independent official HTML reports. All 171 source snapshot files unchanged. No pending targets or rebalance on 12/16 and 12/17. Sequentially stage each account's marks and only emit a day result when all 18 pass. 12/16 carry of 6957 is indicative only; actual 12/17 marks are used. No missing ordinary held quote is allowed. No order/fill, account event, manifest or dashboard write. A failed day stops all later replay. The order preview proves the observed first resumed open without consuming a target.

| Date | Aggregate indicative equity NT$ | Aggregate indicative PnL NT$ | Status |
| --- | ---: | ---: | --- |
| 12/15 | 15707426.51153375 | -2292573.48846625 | prior sealed |
| 12/16 | 15890603.01153375 | -2109396.98846625 | unsealed preview |
| 12/17 | 16226927.71153375 | -1773072.28846625 | unsealed preview |
| 12/18 | n/a | n/a | missing complete official report |
| 12/21 | n/a | n/a | previous day missing; weekly rebalance also requires separate transaction engine |

All results are shadow account totals. No actual money or fill. Corporate action full coverage is NOT certified: the reviewed 12/17 official TWT49U report lists 3040 and 8070 among common stock ex-dividend events; neither is in 45 held symbols. 6957 has a special X flag on the 12/17 trade report. This flag is recorded, not assumed to mean a particular corporate action. The broader corporate-action/point-in-time eligibility reconciliation is still required.

## Test and reproduction

```
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
python -m automation.v11.recovery_replay /path/to/extracted/failed-artifact /path/to/official-html
```

262/262 local tests pass (14 new tests). The actual replay was repeated and output compared. Evidence and outputs are separate from the V10 production store.

## Completion blockers

1. Acquire the full 12/18 report and enough pre-start warmup from official accessible archives or user-authorized free data export. No repeated attempts to circumvent security denials.
2. Verify all per-symbol historical eligibility, price adjustment/corporate actions, publication timing and completeness.
3. Implement and independently validate a transactional candidate for pending orders or a rebalance (atomic all-account commit/rollback, partial execution and retry idempotence, actual next tradable open and fees). Current candidate deliberately does not execute any orders and rejects a rebalance.
4. Sequentially replay all remaining days on a copy; independently reconcile account and fee balances. Only then consider production deployment. V11.3 model optimization is not yet authorized by this checkpoint.

No GitHub Actions requested; no main or production files modified.
