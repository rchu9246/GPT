import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from automation.v11.prospective_observation import (
    TAIPEI, _validate_window, _capture, _parse_capture, expected_url,
)
from automation.v11.independent_forward_epoch import RELATIVE_ROOT, RECEIPTS, initialize
import shutil


class ProspectiveObservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs/v11").mkdir(parents=True)
        source = Path(__file__).resolve().parents[2] / "docs/v11"
        for n in RECEIPTS:
            shutil.copyfile(source / n, self.root / "docs/v11" / n)
        initialize(self.root)
        self.session = "2026-12-23"
        self.now = datetime(2026,12,23,18,0,tzinfo=TAIPEI)
        self.raw = self.root / "source.html"
        self.raw.write_bytes(b"UNIT TEST ONLY not a market report")
        self.stage = self.root / RELATIVE_ROOT / "observations"

    def test_boundary_and_backdate(self):
        for s in ("2026-12-22", "2026-12-24"):
            with self.assertRaises(ValueError):
                _validate_window(s,self.now)
        self.assertFalse(self.stage.exists())

    def test_morning(self):
        with self.assertRaises(ValueError):
            _validate_window(self.session, self.now.replace(hour=9))

    def test_weekend_holiday(self):
        for day in (25,26,27):
            dt=self.now.replace(day=day)
            with self.assertRaises(ValueError):
                _validate_window(dt.date().isoformat(),dt)

    def test_naive_clock(self):
        with self.assertRaises(ValueError):
            _validate_window(self.session,self.now.replace(tzinfo=None))

    def test_wrong_source(self):
        with self.assertRaises(ValueError):
            _capture(self.root,self.session,self.raw,"OFFICIAL_HTML_BYTES","https://example.com",self.now)
        self.assertFalse(self.stage.exists())

    def test_bad_report_no_output(self):
        with self.assertRaises(ValueError):
            _capture(self.root,self.session,self.raw,"OFFICIAL_HTML_BYTES",expected_url(self.session),self.now)
        self.assertFalse(self.stage.exists())

    def test_cells_wrong_url(self):
        with self.assertRaises(ValueError):
            _parse_capture(json.dumps({"url":"https://example.com","tables":[]}).encode(),
                           self.session,"OFFICIAL_RENDERED_DOM_CELLS")

    def test_truncated_report(self):
        with patch("automation.v11.prospective_observation.parse_report",
                   return_value={"bars":{},"full_table_rows":5}):
            with self.assertRaises(ValueError):
                _parse_capture(b"x",self.session,"OFFICIAL_HTML_BYTES")

    def test_stage_and_replay_no_authority(self):
        # Mock only parser boundary within a temporary test directory.
        fake = {"date":self.session,"benchmark":"1","source_sha256":"TEST_ONLY",
                "bars":{"1000":{"symbol":"1000"}},"full_table_rows":1,
                "special_flags":{},"omitted":{}}
        with patch("automation.v11.prospective_observation._parse_capture",return_value=fake):
            args=(self.root,self.session,self.raw,"OFFICIAL_HTML_BYTES",expected_url(self.session))
            r=_capture(*args,self.now)
            self.assertEqual(r,_capture(*args,self.now.replace(hour=19)))
            self.assertEqual(r["qualification_days_added"],0)
            self.assertEqual(r["signals_created"],0)
            self.assertEqual(r["fills_created"],0)
            self.assertFalse(r["independent_timestamp_certified"])
            self.assertFalse(r["shadow_execution_authorized"])
            self.raw.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                _capture(*args,self.now)

    def test_symlink_stage(self):
        self.stage.symlink_to(self.root, target_is_directory=True)
        fake = {"date":self.session,"benchmark":"1","source_sha256":"TEST_ONLY",
                "bars":{},"full_table_rows":1,"special_flags":{},"omitted":{}}
        with patch("automation.v11.prospective_observation._parse_capture",return_value=fake):
            with self.assertRaises(ValueError):
                _capture(self.root,self.session,self.raw,"OFFICIAL_HTML_BYTES",expected_url(self.session),self.now)


if __name__ == "__main__":
    unittest.main()
