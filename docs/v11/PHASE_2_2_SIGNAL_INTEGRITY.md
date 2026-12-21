# V11.2.2 final evidence gate — 2026-12-22 Taipei
Status: PARTIAL / candidate only / no V11.3 / production blocked.

## Verified correction
GitHub historic source `automation/v10/forward_validation.py`:
- 35f35bdf5c15cae662d307cf21ffd64578164757 (2026-10-05), blob b42848570b019c998a676fc7a6f7e9b3f3eb91b1: TARGETS contains signal_date, targets, spec_fingerprint, not signal_scores.
- c469a9db35de0476552a49bd85b83ebf7f1fd1c6 (2026-10-06), blob bd1454e45dfd5d39a37b09d39e46027ccc131422: adds signal_scores. Both use inclusive 180-calendar-day lookback.
- All 18 original first-day target events omit the field; no other target event omits it. A version-aware projection of the TEMPORARY replay candidate omits that field only on 10/05 and rebuilds its candidate event chain in memory. No recorded score is copied or fabricated, no historical hash is altered. Strict raw comparison remains 0/18 exact chains; after verified schema projection 3/18 exact chains, 97/126 target events compatible (79 raw exact plus 18 schema-only). The other 29 differ numerically, not merely by formatting.

## Point-in-time replay and evidence
Restored previous private export ZIP SHA256 b390adb9aa096c8c5e6f58575792cdc8a47cbde2f73489a1994e9078d557dcef and failed artifact 17237030122 SHA256 32857d385810b2a34dc19c1925bb4d83dff7147d1db21d8984e44a6f7c0bb220. Verified all 64 normalized cache files against immutable receipt. Replay now scopes every session to the same inclusive 180-calendar-day query as the old provider and excludes future observations. This corrects candidate input boundaries but does not recreate missing source data. Every original archive file remains unchanged (171). 
- 49/49 sealed days, 882/882 account-day equity, cash, fee, positions and fill lists match; 2,000 fills; 4,195/4,195 non-target semantic events; 126/126 target weights match. Aggregate equity 15,707,426.51153375 TWD.
- 10/05: original eligible 386, candidate 384. Candidate insufficient-history reason count 19 vs 7 original, liquidity/price counts unchanged. Of candidate excluded symbols, 6176 and 6949 alone are excluded solely by insufficient history (each 59 observations). They are plausible missing candidates, not confirmed historical membership. The original query starts 2026-04-08, recovered coverage 2026-07-01; full earliest window absent.
- Audit all 49 daily archived primary-strategy top-20 lists, 5,722/5,880 normalized factor values exact. 19 days have differences; except the first day, all observed primary-strategy factor mismatches are liquidity ranks. 29 actual target score event discrepancies: 10/12 (2), 10/19 (9), 10/27 (6), 11/02 (12). Source differences are not conclusively identified. 09/30 independently acquired HTML rather than the original normalized cache is worth checking; it is not established as the cause. Cannot use original target scores as replacement inputs.
- 12/18 remains missing from full-market evidence. Direct dated TWSE raw report returned an explicit access/security refusal again; official statistical reports confirm index close but not a complete certified quote file. No bypass or fake market row. 117/118 structural dates, 49 confirmed sealed days, 0 new official fills or days, corporate actions not certified.
- New tests verify 180-day boundary, future exclusion, missing input, cache receipt tamper/missing/extra, and isolated legacy projection. 297/297 Python regression tests passed. 
- Next evidence: exact historical normalized cache/authorized raw data for 04/08–06/30 and original 09/30, complete 12/18, corporate-action data. Prior authorization was a one-time export, now inactive; no further Actions workflow was activated in this turn. Any additional export must be separately scoped and approved. Do not change main, website, production, or V11.3.

Run:
```
PYTHONPATH=.:tests/v10 python -m unittest discover -s tests -p 'test*.py'
python -m automation.v11.signal_integrity /path/to/failed /path/to/official-html /path/to/cache
python -m automation.v11.sealed_replay /path/to/failed /path/to/official-html /path/to/cache
```
