# V11.2.2: cache export and sealed-prefix replay — 2026-12-22 (Taipei)

Status: PARTIAL / no production recovery / no V11.3.

- One read-only cache restore run 50917049055, 9/9 jobs succeeded, exact key v10-twse-daily-v1-49709885656; 64 missing dates recovered with SHA-256 and structural checks, zero rejected. 117/118 market sessions structurally available; 2026-12-18 full-market file still missing. Cached normalized quotes are not independently certified original official source bytes. No corporate-action certification.
- Initial 60-session lookback recovered, 1033 symbols have all 60 observations on 2026-10-05. Final 2026-12-21 lookback still has 59/60 sessions. No false completion for the missing session.
- Reconstructed 49 existing sealed trading dates in a temporary store from 65 warmup and 49 forward market dates; 882/882 strategy-day equity, cash, fees, position and fill-list comparisons exact. Independent reconciliation: 2000 fills; aggregate candidate equity 15,707,426.51153375 TWD (initial 18,000,000 TWD).
- 4195/4195 non-target semantic events and 126/126 target weight maps identical. 79/126 complete target payloads identical; 47 differ solely in signal_scores (see JSON for dates). 0/18 entire hash chains identical, although both sets individually verify. 48/49 eligible-count matches; 2026-10-05 original 386, candidate 384. Do not replace the original ledger or infer signal provenance from identical trading performance.
- 171 original archive files unchanged. No new official trading days, fills or qualification days. No production writes, no cash trading, no cache save or paid artifact storage.
- 292 Python regression tests passed (including 3 comparison tests). One-time workflow source retained here in inert form; active workflow removed from candidate branch after the export.
- Remaining gate: independently sourced 12/18 full universe; point-in-time eligibility and signal-score provenance; corporate actions; subsequent sessions replay and reconciliation. Do not promote to V11.3 or change main.
