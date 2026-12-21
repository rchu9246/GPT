# V11.2.2 — warmup calendar and cache intake gate (2026-12-22 Taipei)

Status: CACHE_AUDIT_ONLY_NOT_CERTIFIED. No new trades, no qualification days, no production change.

## Existing GitHub cache evidence (read-only)

Public repository rchu9246/GPT. Existing V10 forward workflow on main restores `v10-twse-daily-v1-` to runner temporary directory. Prior job 156974142447 (run 50858611167, 2026-12-21) explicitly reported cache hit / restore success for key `v10-twse-daily-v1-49709885656`, size 4,284,156 bytes. This proves the runner found a cache at that time, NOT its exact file list, coverage, freshness or present retention. The post-cache save step was skipped due to the failed run. The existing GitHub connector disallows the Actions cache-list API; direct cache byte retrieval is not exposed. Recursive candidate branch tree (1,442 entries, untruncated) contains no tracked V10 TWSE cache. Latest forward artifact already compared to baseline is identical in uncompressed files, so it cannot provide pre-start history.

Do NOT rerun the existing production-oriented V10 workflow to export cache; that would also run forward processing. There are numerous legacy workflows in this repository (some may trigger on push). No new workflow created or triggered by this checkpoint. A separate cache-only export would need a verified safe trigger, read-only permissions, no repository writes, no production store, no secrets, no extra charges, and authorization of any artifact retention/export. Existing GitHub connector does not expose a dispatch operation. A user-provided authorized cache copy can be inspected offline; no access circumvention.

## Independent calendar

July, August, September, and October reports from official TWSE index history, cited URLs and closes in config/v11/warmup_calendar_20261222.json. 65 actual pre-start sessions from 7/1 to 10/2, 53 forward sessions from 10/5 to 12/21 (including unsealed), 118 total calendar sessions. This is INDEX evidence, NOT the individual stock OHLCV history. 9/30 official full-market data agrees with the independent calendar close.

Current 53 full-market evidence days in archive and HTML overlap combined; 65 calendar dates lack full-market files (64 pre-start, 12/18). The 45 held-symbol web extract is not accepted as full-market coverage.

- 10/5 latest 60-session window: 7/9–10/5, 2 available, 58 missing.
- 12/21 latest 60-session window: 9/22–12/21, 53 available, 7 missing (9/22, 9/23, 9/24, 9/29, 10/1, 10/2, 12/18).

These are exact calendar-window counts, not a final per-symbol eligibility decision. V10's last 60 valid observations may require a longer lookback for individual stocks with suspensions or missing prices. Corporate actions and point-in-time data provenance still require independent validation.

## Safe intake and test

New module automation/v11/cache_audit.py reads optional V10 normalized gzip cache offline. Rejects wrong session/index, malformed source digest or observation identity, duplicate symbol, incomplete quote data and excessive compressed/decompressed size; verifies exact OHLCV and symbol set on existing overlap, plus all 45 known held-symbol 12/18 quotes when a candidate supplemental day is supplied. Unknown-calendar files are excluded. A valid normalized cache still does not prove raw report bytes or full market coverage. Cache-only dates remain uncertified; production flag permanently false. The tool does not write the source store or trigger any market fetch.

Actual audit repeated over prior recovered 171 source files; 49 sealed days unchanged. Original 12/15 official archive OHLCV overlap test repackaged existing evidence into a gzip file, and 1,080 quotes matched. This is a test of intake, not acquisition of the actual GitHub Actions cache. 289/289 local tests pass (13 new tests).

```
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
python -m automation.v11.cache_audit /path/to/previous-artifact /path/to/official-html
python -m automation.v11.cache_audit /path/to/previous-artifact /path/to/official-html --cache-dir /path/to/authorized-cache
```

Next: obtain cache bytes through an authorized export route, obtain complete 12/18 official report (cache key predates 12/18 and may not contain it), validate point-in-time history and corporate actions, integrate and independently reconcile V10 candidate weight/order and ledger replay. Do not enter V11.3 or deploy beforehand. No new GitHub Actions run or fee incurred by this checkpoint.
