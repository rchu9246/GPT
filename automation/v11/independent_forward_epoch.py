"""V11.2.2 independent, immutable paper-account genesis and admission audit.

This module intentionally has no signal, fill, broker, or promotion path.
A new epoch isolates historical uncertainty; it does not certify new data.
"""
from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from automation.v10.forward_validation import (
    SHADOW_STRATEGY_REGISTRY, REGISTRY_FINGERPRINT, account_id,
    INITIAL_CASH, PRELIMINARY_DAYS, MINIMUM_QUALIFICATION_DAYS,
)
from automation.v11.integrity import read_json, require
from automation.v11.input_snapshot import digest, encode, put_once

EPOCH = "V1122_INDEPENDENT_FORWARD_20261222_A"
BOUNDARY = "2026-12-22"
BASE_COMMIT = "277d969980024326cf726f041ae6ac7e8bfc3e71"
RELATIVE_ROOT = Path("artifacts/v11_independent_forward_epoch") / EPOCH
RECEIPTS = {
    "sealed_prefix_replay_versioned_20261222.json": "1184024dbc85b6d19a1d95e0f88bc6bed87c53868eb31ff089f42d302e7b463f",
    "action_coverage_20261222.json": "8d297713257dc1147b212efae625b0d2eba9a43a38507b210197244c775b41ed",
    "current_session_input_anchor_20261222.json": "d0e09a7a4138bbd4afd872f9f676243b5676d8cc295182349c271e1ba6d39442",
}
BLOCKERS = (
    "INDEPENDENT_PRE_SIGNAL_TIMESTAMP_NOT_CERTIFIED",
    "POINT_IN_TIME_CORPORATE_ACTION_AND_UNIVERSE_NOT_CERTIFIED",
    "NEXT_VERIFIED_OPEN_EXECUTION_AND_RECONCILIATION_NOT_ESTABLISHED",
    "PROSPECTIVE_RUNTIME_NOT_ACTIVATED",
)


def _safe_path(path: Path) -> None:
    # No symlink traversal, including any existing ancestor.
    for item in (path, *path.parents):
        require(not item.is_symlink(), "symlink path rejected")


def _load_receipts(root: Path) -> dict:
    result = {}
    for name, sha in RECEIPTS.items():
        path = root / "docs/v11" / name
        _safe_path(path)
        require(hashlib.sha256(path.read_bytes()).hexdigest() == sha,
                "pinned evidence changed: " + name)
        result[name] = read_json(path)
    return result


def epoch_account_id(spec) -> str:
    return hashlib.sha256(
        f"V1122_EPOCH_ACCOUNT|{EPOCH}|{REGISTRY_FINGERPRINT}|{spec.strategy_id}".encode()
    ).hexdigest()


def build_genesis(root: Path) -> dict:
    proof = _load_receipts(root)
    legacy = proof["sealed_prefix_replay_versioned_20261222.json"]
    actions = proof["action_coverage_20261222.json"]
    anchor = proof["current_session_input_anchor_20261222.json"]
    require(legacy["original_sealed_days"] == 49, "legacy day count")
    require(actions["historical"]["remaining_score_differences"] == 29, "legacy difference count")
    require(anchor["registry_fingerprint"] == REGISTRY_FINGERPRINT, "registry mismatch")
    require(anchor["session"] == BOUNDARY and not anchor["trusted_timestamp_certified"]
            and not anchor["shadow_execution_authorized"], "unexpected anchor authorization")
    accounts = [
        {"account_id": epoch_account_id(s), "strategy_id": s.strategy_id,
         "strategy_fingerprint": s.spec_fingerprint, "cash_twd": str(INITIAL_CASH),
         "initial_virtual_cash_twd": str(INITIAL_CASH), "positions": {},
         "pending_orders": [], "ledger_events": [], "fees_twd": "0",
         "performance_return": None, "performance_pnl_twd": None}
        for s in SHADOW_STRATEGY_REGISTRY
    ]
    ids = {a["account_id"] for a in accounts}
    require(len(accounts) == len(ids) == 18, "account uniqueness")
    require(not ids.intersection(account_id(s) for s in SHADOW_STRATEGY_REGISTRY),
            "legacy identifier collision")
    return {
        "schema_version": 1, "epoch_id": EPOCH,
        "status": "INITIALIZED_BLOCKED_AWAITING_PROSPECTIVE_EVIDENCE",
        "mode": "INDEPENDENT_SHADOW_PAPER_ONLY", "currency": "TWD",
        "baseline_commit": BASE_COMMIT, "boundary_exclusive": BOUNDARY,
        "registry_fingerprint": REGISTRY_FINGERPRINT, "source_receipts_sha256": RECEIPTS,
        "historical": {
            "sealed_days": 49, "unresolved_signal_score_differences": 29,
            "repair_certified": False, "carry_forward_positions": False,
            "carry_forward_performance": False, "carry_forward_qualification_days": False,
        },
        "reference_capture": {"session": anchor["session"], "snapshot_sha256": anchor["snapshot_sha256"],
                              "eligible_symbols": actions["eligible_symbols"],
                              "unclassified_x_flags": actions["unresolved_current_flags"],
                              "use_for_new_signal": False},
        "accounts": accounts, "qualified_days": 0, "observed_days": 0,
        "signals": 0, "fills": 0, "benchmark_start": None,
        "total_virtual_initial_cash_twd": str(INITIAL_CASH * len(accounts)),
        "preliminary_review_days": PRELIMINARY_DAYS,
        "full_qualification_minimum_days": MINIMUM_QUALIFICATION_DAYS,
        "policy": {"historical_backfill_allowed": False, "same_day_fill_allowed": False,
                   "require_verified_exchange_session": True,
                   "require_independent_pre_signal_seal": True,
                   "require_point_in_time_corporate_actions": True,
                   "require_next_verified_open": True,
                   "require_all_account_reconciliation": True,
                   "allow_strategy_refit": False, "automatic_promotion": False},
        "blockers": list(BLOCKERS), "shadow_execution_authorized": False,
        "production_recovery_authorized": False, "real_money_authorized": False,
        "runtime_activated": False,
    }


def initialize(root: Path) -> str:
    """Only fixed new-epoch path; no legacy files or runtime state are writable."""
    root = Path(root).absolute()
    path = root / RELATIVE_ROOT / "genesis.json"
    _safe_path(path)
    genesis = build_genesis(root)
    put_once(path, encode(genesis))
    return verify_genesis(root)


def verify_genesis(root: Path) -> str:
    path = Path(root).absolute() / RELATIVE_ROOT / "genesis.json"
    _safe_path(path)
    expected = build_genesis(Path(root).absolute())
    require(path.read_bytes() == encode(expected), "genesis differs from frozen policy")
    return digest(expected)


def admission_status(root: Path, proposed_session: str) -> dict:
    """Assess date boundary only; never certify future data supplied by caller.

    A future validator must independently establish all blockers, not pass
    booleans into this module. A weekday/date alone does not prove a session.
    """
    sha = verify_genesis(root)
    session = date.fromisoformat(proposed_session)
    require(session.isoformat() == proposed_session, "noncanonical date")
    reasons = list(BLOCKERS)
    if session <= date.fromisoformat(BOUNDARY):
        reasons.insert(0, "HISTORICAL_OR_BOUNDARY_DATE_EXCLUDED")
    else:
        reasons.insert(0, "EXCHANGE_SESSION_NOT_INDEPENDENTLY_VERIFIED")
    return {"epoch_id": EPOCH, "genesis_sha256": sha, "proposed_session": proposed_session,
            "status": "BLOCKED", "blockers": reasons, "qualified_days": 0,
            "signal_authorized": False, "fill_authorized": False,
            "production_recovery_authorized": False}
