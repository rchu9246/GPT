# V11 Phase 1 — evidence-first paper-only optimization

Baseline: main `e87c21c5727d311a33a80b20f99a376ccaaa8098`. This isolated candidate does not activate scheduled validation, change the published site, alter frozen strategy weights, or use real funds.

## Findings (2026-12-21 Taipei)

Public V10 dashboard latest verified date 2026-12-15: 49 sessions, 18/18 negative strategies, NT$18M independent paper starting capital, NT$15,707,426.50 reported combined equity, -NT$2,292,573.50 (-12.7365%), NT$255,303.40 reported costs. H3 is least negative, not a qualified strategy. Displayed -27.38% benchmark has not been independently verified. No forward promotion.

GitHub Actions run 50317460472, job 155211190738: all 224 existing tests passed; runtime failed in mark_to_market on missing held symbol 6957. Prior per-account writes can leave unsealed events. Branch candidate blocks missing held quotes and unsealed account dates before new daily writes, stages all account calculations before ledger persistence, and does not manufacture marks, rewrite history or skip sessions. On unsealed data, preserve artifact bytes and investigate against last sealed store; no automatic rollback or re-execution. A crash during separate ledger appends remains a reconciliation blocker. Restoring authoritative prices and validating corporate actions is necessary before production repair.

## Prior research and V11 research plan

Existing isolated V10.1 branch `codex/v101-paper-challenger` / draft PR #22 documented cash-only walk-forward blocks, whole-lot affordability constraints, unmatched exposure, missing point-in-time corporate-action/payment/delisting evidence and 0/60 genuine forward observations. Do not promote it or regard staying in cash as alpha. Treat it as research input, not certified results.

1. Preserve last successful V10 artifact and failed artifact with SHA-256; compare append-only prefixes and identify any unsealed account/benchmark events. Obtain exact date/symbol official TWSE observation and corporate-action status. No fabricated price; no reclassification as complete until reconciled.
2. Independently reconstruct aligned TWSE benchmark and audit corporate actions, official trading dates, costs and exposure. Run `python -m automation.v11.audit <verified-manifest.json>` for arithmetic checks only; the auditor does not certify prices or ledger hashes.
3. Pre-register independent V11 challengers and matched controls before examining new holdout: H3 risk-adjusted unchanged control, H3 plus fixed market-regime cash allocation, H3 plus fixed turnover band. Evaluate odd-lot feasibility with realistic rules and costs, not assumed frictionless fills. No threshold fitting on the already seen V10 49 sessions or V101 holdout. Compare active sessions, cash opportunity cost, same exposure/cost controls, individual and aggregate net returns, drawdown, Sharpe, and 1x/2x cost stress.
4. Require complete point-in-time price/corporate-action evidence, disjoint walk-forward and untouched holdout, trading activity and matched exposure, positive net and stress returns, then a fresh independent 60-session paper-only forward gate. A failed or unavailable evidence gate remains BLOCKED. Never count historical backfill as fresh forward evidence. No broker or promotion authority.

## Scope

This checkpoint includes local safety changes and read-only arithmetic audit with regressions, not a recovered live run or tested profitable V11 strategy. No production workflow is added or changed. No credential, payment, or external service is required for local tests.
