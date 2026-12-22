# V11.2.2 final history replay — 2026-12-22 Taipei
Status: PARTIAL, remaining source provenance blocked. No production recovery or V11.3.

## Authorized export
Run 50960387420, 8/8 completed successfully. Cache restored read-only from exact key v10-twse-daily-v1-49709885656, same key as the 12/21 failed run. No save, no artifact storage, no external market fetch, no credentials or trading. Active workflow deleted in 3187fc997dd0ec3ea055d61ee85b05d083a18bba. 
62 requested weekdays/special dates; 57 valid normalized files, 2 legitimate empty holidays (5/1, 6/19), 3 missing (4/8, 4/9, 12/18), 0 rejects, 0 integrity errors. Exact scope checked. 56/58 early sessions recovered, 09/30 cache all symbols/numeric OHLCV match reviewed official HTML. 35 early sessions only cache-sourced index; all 21 June sessions checked independently against official report https://www.twse.com.tw/exchangeReport/FMTQIK?date=20260630&response=html. Holidays confirmed by TWSE notices https://www.twse.com.tw/zh/announcement/announcement/detail.html?3889E075395E11F199A2F6A8670AFEDB= and https://wwwc.twse.com.tw/zh/announcement/announcement/detail.html?028A15715FDE11F199A2F6A8670AFEDB=. The raw original official quote source and corporate actions remain uncertified. 
Private evidence ZIP contains 57 normalized files and receipts, SHA256 7d20261281ec168c65587ab0ce21e19c0ed922fb9e3e097b7e50068b075db9e9 (1,443,570 bytes).

## Actual replay
170 market sessions through the seal (121 warmup,49 forward). 121 (64 previous + 57 new) cache files individually SHA-256 verified. 10/05 eligible count 386/386 (6176 and 6949 now eligible), exclusion reasons and all 120 primary top factor values exact. 49/49 eligible-count matches, 882/882 account-day equity/cash/positions/fees/fill lists match, 2,000 fills, 4,195/4,195 non-target semantics, 126/126 target weights exact; equity 15,707,426.51153375 TWD. 
5,839/5,880 archived primary-strategy factor values exact, up from 5,722. Remaining 41 factor mismatches are all liquidity ranks across 18 dates; other factor types exact. The 29 target score event differences remain (10/12:2,10/19:9,10/27:6,11/02:12). 79 exact target events + 18 verified legacy-format compatible = 97/126; 3/18 chains match after legacy projection, 0/18 strict raw chains. No evidence that remaining rank discrepancy originates from 9/30 or prior insufficient warmup, both now resolved. Do not adjust scores to force match. Need compare source-date turnover/volume and rank input snapshots, preferably as originally used, especially the 20-observation rolling periods covering 10/07 through 11/04. 
171 original archive files unchanged. No additional official fills or days, no revised PnL or production change. 12/18 full market missing; do not seal subsequent sessions. 
301/301 Python tests (including scope/date reconciliation guard, holiday scope and quote conflict cases). All candidate-only. Full source provenance and corporate actions remain blocking. 
Reproduction:
```
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
python -m automation.v11.final_history /path/to/failed /path/to/official-html /path/to/prior-cache /path/to/supplement /path/to/supplement-receipt.json /path/to/june-reference.json
```
