# V11.2.2 liquidity factor audit — 2026-12-22 Taipei
Status: DIAGNOSTIC COMPLETE / HISTORICAL PROVENANCE BLOCKED / no V11.3.

Baseline 65390ffe72cd2870676923c34bc667932e65ee2d. Same verified historical cache receipts, same sealed 49-day archive, no new GitHub cache restore, no new trading or workflow. The exact current formula is median of the last 20 valid observations of close times volume, ranked ascending by (median, symbol). This is a proxy, not exchange-reported turnover.

## Actual findings
- 18 affected sessions, 41 direct primary-strategy rank discrepancies. Other primary factors match exactly. All 29 unresolved target score events (67 symbol-score differences including repeats across strategies) have a unique integer liquidity rank witness that reproduces the archived composite score exactly, holding reconstructed other factors unchanged. No conflicts with direct archived ranks or between strategy witnesses. Conditional witnesses do not prove historical raw inputs, full original universe membership, or actual historical scores of other factors for non-primary stocks.
- 46 unique affected symbol-session combinations, 28 symbols, 37 candidate observation dates from 09/08 through 11/04. No exact candidate median ties for affected combinations (0/46). Independent rank calculation from the 20 candidate close*volume observations agrees with the implementation across the eligible universe on all 18 affected dates.
- A single-symbol relocation is compatible with known rank constraints on only 6/18 dates, and only conditionally on unchanged universe membership. On 10/13, 6834 is the unique one-relocation hypothesis (candidate 0-based rank 279, archived 277). No single relocation fits other 12 dates. This does not identify the true causal symbol or corrected market data. No rank values are written back.
- 67 unique median-middle candidate observations across affected windows. We independently reviewed 10 numeric stock rows in the correctly dated official TWSE MI_INDEX HTML on 09/17, 09/29, 09/30, 10/12, 10/13; 10/10 candidate close and volume values match. All 10 close*volume proxies differ from reported turnover, an expected metric distinction, not a demonstrated bug in historical rank calculation. 09/14 and 09/18 official raw report URLs were unavailable; no substitution. Later published official rows do not certify historical as-used source. Receipt includes URLs and row references.
- 171 original archive files unchanged; production unchanged. 29 target events remain uncorrected; no new official fills/days, 4/08, 4/09 and 12/18 still missing, corporate actions uncertified. Previous 49-day replay still the latest full replay (not rerun unnecessarily). 307/307 local Python tests pass, 6 new tests.

## Evidence
The compact summary and spot-check receipt are retained in the branch. Full candidate per-observation windows, median pairs, neighboring ranks and single-relocation hypotheses are in the private evidence ZIP (SHA256 9e907764e20b01489b329dafc15b7ea80bee1d68e840ebb6c4b4bce5161645cc). Full JSON SHA256 6d059241df98c9c3e6e0747dceff1e40f412c7acbb8720347f1ff915e97912a9.

Next gate: seek original per-session point-in-time universe and quote/input snapshot for the 37-session window, compare immutable raw volumes, normalized symbol membership, median-driving dates and provider lineage. Do not fit inferred ranks as replacement data or silently replace the close*volume definition with actual turnover. For future isolated candidates, design immutable full-universe source snapshots with quote and actual-turnover metric version, lookback timestamps, rank/tie evidence and pre-signal receipt. No historical promotion until evidence supports it.

Reproduction:
```
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
python -m automation.v11.liquidity_audit /path/to/failed /path/to/official-html /path/to/prior-cache /path/to/supplement /path/to/supplement-receipt.json /path/to/june-reference.json docs/v11/final_history_replay_20261222.json --official-spots docs/v11/liquidity_official_spots_20261222.json
```
