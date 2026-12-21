# V11.2 — sealed market/account integrity audit (2026-12-21 Taipei)

Status: SEALED_ACCOUNT_RECONCILIATION_PASS; FORWARD_RECOVERY_BLOCKED, individual stock-price/corporate-action full certification not achieved.

## Immutable evidence
- Last successful V10 run: 49709885656, artifact 16958418395, SHA-256 `278924a9e0911662b5d44f4e4fe8af48413ddbc9f515e19adfbac7653309d7cd`.
- Latest failed V10 run: 50317460472, artifact 17237030122, SHA-256 `32857d385810b2a34dc19c1925bb4d83dff7147d1db21d8984e44a6f7c0bb220`.
- Compared uncompressed member bytes: 170 original files, 171 failed files, 0 changed, 0 removed. Sole addition `market_evidence/2026-12-16.json`. No unsealed account/benchmark events; last completed date remains 12/15. No artifact was modified or uploaded elsewhere.
- Last successful conclusion confirmed through GitHub Actions. Three subsequent runs 49874096659, 50080493553 and 50317460472 failed.

## Reconciliation results
Both ZIP stores passed the new read-only verifier: 18 account hash chains, benchmark hash chain, 49 sealed sessions, 882 account-day reconciliations, 4,321 account ledger events, 2,000 fills matched to sealed first tradable open, observation ID, target lineage and fee calculation. Daily balances, positions, equity, realized/unrealized PnL, daily/cumulative PnL, fees, returns and sealed report equality matched. Aggregate from exact Decimal values (not rounded dashboard rows):
- Initial paper capital: NT$18,000,000; equity NT$15,707,426.51153375; net loss NT$2,292,573.48846625; net return -12.7365193803680556%; 0/18 profitable.
- Cumulative transaction costs NT$255,303.38846625.
- Benchmark 49,712.04 on 10/05 to 36,102.06 on 12/15, -27.3776332655%. All 49 official closing levels and session dates matched an independently transcribed TWSE index reference. This validates the price index (not a dividend-adjusted total-return comparison).
- This is relative performance versus a falling index, not positive absolute PnL or proof of alpha.

## Official market interruption and sample quote
TWSE announcement 1151703676 (2026-12-15) confirms stock 6957 裕慶-KY was halted on 12/16; announcement 1151703691 (2026-12-16) confirms resumption 12/17. Daily TWSE table corroborates:
- 12/15: open 499, high 511, low 489, close 496, volume 547655; sealed row matches all fields. Additional 2330 sample: open 2000, high 2015, low 1995, close 2000, volume 36160506; all matched the official daily table.
- 12/16: zero volume and no OHLC, so absence from V10 tradable bar set is expected; not an API outage. Two affected accounts: H2 TOP20 WEEKLY and MONTHLY, 80 and 87 paper shares respectively.
- 12/17: actual open 525 and close 446.50, with volume 1244200. These are official market observations, not V10 simulated fills. No new day is sealed and no retrospective trading is authorized.
- Candidate preflight correctly blocks this case. Next candidate needs a separately labeled, verified non-tradable valuation policy for an official halt (no fabricated OHLC, no fills, no assumed new session), correct pending-order semantics on resumption and corporate-action/settlement checks. Do not blindly carry prices for unknown missing data. Retain historical records unchanged.

## Sources and methodology
Official TWSE closing index monthly HTML tables, accessed 2026-12-21; date/close pairs transcribed into `twse_index_reference_20261221.json` (not raw signed API payload; 49 sealed dates plus subsequent official dates for diagnostic context).
- https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date=20261001&response=html
- https://www.twse.com.tw/indicesReport/MI_5MINS_HIST?date=20261130&response=html
- https://www.twse.com.tw/indicesReport/MI_5MINS_HIST?date=20261201&response=html
- https://www.twse.com.tw/zh/announcement/announcement/detail.html?B70EE1EDF87211F19A80005056BE3760=
- https://www.twse.com.tw/zh/announcement/announcement/detail.html?C4841E53F93D11F19A80005056BE3760=
- https://www.twse.com.tw/exchangeReport/MI_INDEX?date=20261215&response=html&type=ALLBUT0999
- https://www.twse.com.tw/exchangeReport/MI_INDEX?date=20261216&response=html&type=ALLBUT0999
- https://www.twse.com.tw/exchangeReport/MI_INDEX?date=20261217&response=html&type=ALLBUT0999

Reproduce from extracted verified ZIP:
```
python -m automation.v11.integrity PATH_TO_EXTRACTED_STORE --index docs/v11/twse_index_reference_20261221.json
python -m unittest discover -s tests/v10 -p 'test_v10_*.py'
```

Local regression: 232/232 PASS, including 5 new validator tests. CI not triggered. No production write, forward execution, strategy parameter change, or website deployment. Full independent individual OHLCV checks, corporate-action entitlement, trading feasibility/odd-lot and costs beyond sealed fee formula remain uncertified. Genuine fresh forward evidence and promotion remain blocked.
