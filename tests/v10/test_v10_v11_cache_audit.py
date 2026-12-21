import gzip
import json
import unittest
from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from automation.v11.cache_audit import normalize_day, read_cache, coverage, same_quotes, compare_held, load_calendar

SESSION="2026-12-18"
SHA="a"*64

def fixture():
    return {"date":SESSION,"benchmark":"38437.38","source_sha256":SHA,
            "bars":[{"symbol":str(i),"open":"10","high":"11","low":"9","close":"10",
                      "volume":1000,"observation_id":f"{SHA}:{i}"} for i in range(1000,1500)]}


class CacheAuditTest(unittest.TestCase):
    def test_calendar(self):
        d=load_calendar()
        self.assertEqual(len(d),118)
        self.assertEqual(d["2026-09-30"],"47940.13")
        self.assertEqual(d[SESSION],"38437.38")

    def test_valid_cache_file(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"20261218.json.gz"
            with gzip.open(p,"wt") as f:json.dump(fixture(),f)
            result=read_cache(p,{SESSION:"38437.38"})
            self.assertEqual(len(result["bars"]),500)
            self.assertEqual(len(result["cache_sha256"]),64)

    def test_wrong_date(self):
        obj=fixture();obj["date"]="2026-12-17"
        with self.assertRaisesRegex(ValueError,"wrong market date"):normalize_day(obj,SESSION,"38437.38")

    def test_wrong_index(self):
        with self.assertRaisesRegex(ValueError,"index mismatch"):normalize_day(fixture(),SESSION,"999")

    def test_duplicate(self):
        obj=fixture();obj["bars"].append(obj["bars"][0])
        with self.assertRaisesRegex(ValueError,"duplicate"):normalize_day(obj,SESSION,"38437.38")

    def test_scope(self):
        obj=fixture();obj["bars"]=obj["bars"][:45]
        with self.assertRaisesRegex(ValueError,"incomplete"):normalize_day(obj,SESSION,"38437.38")

    def test_lineage(self):
        obj=fixture();obj["bars"][0]["observation_id"]="forged"
        with self.assertRaisesRegex(ValueError,"lineage"):normalize_day(obj,SESSION,"38437.38")

    def test_digest(self):
        obj=fixture();obj["source_sha256"]="fake"
        with self.assertRaisesRegex(ValueError,"digest"):normalize_day(obj,SESSION,"38437.38")

    def test_overlap(self):
        a=normalize_day(fixture(),SESSION,"38437.38");b=normalize_day(fixture(),SESSION,"38437.38")
        self.assertEqual(same_quotes(a,b),500)
        b["bars"]["1000"]["close"]="10.5"
        with self.assertRaisesRegex(ValueError,"quote mismatch"):same_quotes(a,b)

    def test_held(self):
        a=normalize_day(fixture(),SESSION,"38437.38")
        compare_held(a,{"1000":a["bars"]["1000"]})
        with self.assertRaisesRegex(ValueError,"held symbol missing"):compare_held(a,{"9999":a["bars"]["1000"]})
        with self.assertRaisesRegex(ValueError,"held quote mismatch"):compare_held(a,{"1000":dict(a["bars"]["1000"],close="11")})

    def test_asof_excludes_future(self):
        dates=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(61)]
        calendar=dict.fromkeys(dates,"1")
        days={d:{"bars":{"1234":{}}} for d in dates[1:]}
        r=coverage(days,calendar,dates[59])
        self.assertEqual(r["available_market_days"],59)
        self.assertEqual(r["symbols_with_60_observations_within_window"],0)
        self.assertEqual(r["missing_sessions"],[dates[0]])

    def test_decompression_limit(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"20261218.json.gz"
            with gzip.open(p,"wb") as f:f.write(b" "*2000)
            with patch("automation.v11.cache_audit.MAX_BYTES",1000):
                with self.assertRaisesRegex(ValueError,"decompressed"):read_cache(p,{SESSION:"38437.38"})

    def test_symlink_rejected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"20261218.json.gz";q=Path(d)/"target"
            q.write_bytes(b"abc");p.symlink_to(q)
            with self.assertRaisesRegex(ValueError,"regular cache file"):read_cache(p,{SESSION:"38437.38"})
