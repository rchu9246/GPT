"""Collect a same-day TWSE market observation for the independent V11.2.2 epoch.

Evidence staging only. No authorization, signal, orders, fills, account updates,
or retrospective qualification. Capture clock and caller-provided report bytes
are not independent timestamp/source certification.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from automation.v11.independent_forward_epoch import (
    BOUNDARY, EPOCH, RELATIVE_ROOT, REGISTRY_FINGERPRINT,
    admission_status, verify_genesis, _safe_path,
)
from automation.v11.integrity import require
from automation.v11.input_snapshot import digest, encode, put_once
from automation.v11.recovery_replay import parse_report

TAIPEI = ZoneInfo("Asia/Taipei")
EARLIEST_CAPTURE = time(16, 0)  # conservative delay, not exchange publication proof


def expected_url(session: str) -> str:
    day = date.fromisoformat(session)
    require(day.isoformat() == session, "noncanonical session")
    return ("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?"
            f"date={day:%Y%m%d}&type=ALLBUT0999&response=html")


def _validate_window(session: str, now: datetime) -> None:
    require(now.tzinfo is not None, "timezone required")
    local = now.astimezone(TAIPEI)
    day = date.fromisoformat(session)
    require(day.isoformat() == session, "noncanonical session")
    require(day > date.fromisoformat(BOUNDARY), "epoch boundary excluded")
    require(day == local.date(), "not same-day: no retrospective observation")
    require(local.time() >= EARLIEST_CAPTURE, "before observation window")
    require(day.weekday() < 5, "weekend excluded")
    # Official TWSE closure 1150207467 (115/12/11).
    require(session != "2026-12-25", "official exchange holiday")


def _parse_capture(data: bytes, session: str, capture_kind: str):
    if capture_kind == "OFFICIAL_HTML_BYTES":
        body = data
    elif capture_kind == "OFFICIAL_RENDERED_DOM_CELLS":
        capture = json.loads(data)
        require(capture["url"] == expected_url(session), "source URL mismatch")
        tables = capture["tables"]
        require(isinstance(tables, list) and len(tables) >= 2, "missing tables")
        require(all(isinstance(cell, str) for t in tables for row in t for cell in row),
                "non-text cell")
        body = "".join("<table>" + "".join("<tr>" + "".join(
            "<td>" + html.escape(c) + "</td>" for c in row) + "</tr>"
            for row in t) + "</table>" for t in tables).encode()
    else:
        raise ValueError("unsupported capture kind")
    report = parse_report(body, session)
    # Guard against truncated daily all-market security table: parser checks
    # headers, duplicates, quotes, index/date; historical reference 1088 valid.
    require(len(report["bars"]) >= 1000 and report["full_table_rows"] >= 1200,
            "market coverage needs review")
    return report


def _capture(root: Path, session: str, capture: Path, capture_kind: str,
             source_url: str, now: datetime) -> dict:
    """Internal timestamp injection for deterministic tests; CLI reads real clock."""
    _validate_window(session, now)
    root = root.absolute()
    genesis = verify_genesis(root)
    require(source_url == expected_url(session), "unexpected source URL")
    _safe_path(capture.absolute())
    raw = capture.read_bytes()
    require(0 < len(raw) <= 20_000_000, "capture size out of bounds")
    report = _parse_capture(raw, session, capture_kind)
    normal = {k: report[k] for k in ("date", "benchmark", "source_sha256")}
    normal["bars"] = [report["bars"][s] for s in sorted(report["bars"])]
    # Store actual capture and normalized bytes with content-addressed names.
    # A session receipt is write-once. Repeats must not silently replace it.
    raw_sha = hashlib.sha256(raw).hexdigest()
    normalized_sha = digest(normal)
    stage = root / RELATIVE_ROOT / "observations"
    receipt_path = stage / (session + ".json")
    raw_path = stage / "captures" / (raw_sha + ".bin")
    normalized_path = stage / "normalized" / (normalized_sha + ".json")
    for p in (receipt_path, raw_path, normalized_path):
        _safe_path(p)
    receipt = {
        "purpose": "SAME_DAY_MARKET_CAPTURE_ONLY_NOT_SIGNAL", "epoch_id": EPOCH,
        "genesis_sha256": genesis, "registry_fingerprint": REGISTRY_FINGERPRINT,
        "session": session, "reported_source_url": source_url, "capture_kind": capture_kind,
        "capture_sha256": raw_sha, "normalized_sha256": normalized_sha,
        "capture_clock_taipei": now.astimezone(TAIPEI).isoformat(),
        "independent_timestamp_certified": False, "source_authenticity_certified": False,
        "official_exchange_session_certified": False,
        "benchmark": report["benchmark"], "valid_quotes": len(report["bars"]),
        "market_rows": report["full_table_rows"], "special_flags": report["special_flags"],
        "nontradable_without_ohlc": report["omitted"],
        "status": "OBSERVATION_STAGED_UNCERTIFIED",
        "blockers": admission_status(root, session)["blockers"],
        "signals_created": 0, "fills_created": 0, "qualification_days_added": 0,
        "production_recovery_authorized": False, "shadow_execution_authorized": False,
    }
    if receipt_path.exists():
        prior = json.loads(receipt_path.read_bytes())
        # Retain original clock, require all other fields and underlying bytes.
        receipt["capture_clock_taipei"] = prior["capture_clock_taipei"]
        require(receipt == prior and raw_path.read_bytes() == raw
                and normalized_path.read_bytes() == encode(normal),
                "existing observation conflicts or is incomplete")
        return prior
    put_once(raw_path, raw)
    put_once(normalized_path, encode(normal))
    put_once(receipt_path, encode(receipt))
    return receipt


def capture_today(root: Path, session: str, capture: Path, capture_kind: str,
                  source_url: str) -> dict:
    return _capture(root, session, capture, capture_kind, source_url, datetime.now(TAIPEI))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--session", required=True)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--capture-kind", choices=("OFFICIAL_HTML_BYTES", "OFFICIAL_RENDERED_DOM_CELLS"), required=True)
    parser.add_argument("--source-url", required=True)
    args = parser.parse_args()
    print(json.dumps(capture_today(args.root, args.session, args.capture,
                                   args.capture_kind, args.source_url), sort_keys=True))
