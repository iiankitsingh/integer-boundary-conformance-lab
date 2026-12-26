import datetime as dt,unittest,calendar
from pathlib import Path
from tempfile import TemporaryDirectory
import zoneinfo
from study import ZONES,TRANSITIONS,ns_at,scan_transitions,make_values,utc_dt,classify,orig_table,write_file,read_file

class Tests(unittest.TestCase):
    def test_ns_around_epoch(self):
        self.assertEqual(ns_at("1969-12-31T23:59:59"),-10**9)
        self.assertEqual(ns_at("1970-01-01T00:00:00"),0)
        self.assertEqual(utc_dt(-1).isoformat(),"1969-12-31T23:59:59.999999+00:00")
    def test_actual_reference_transitions(self):
        for z in ZONES:self.assertEqual(scan_transitions(z),list(map(ns_at,TRANSITIONS[z])))
    def test_half_hour_fold(self):
        tz=zoneinfo.ZoneInfo("Australia/Lord_Howe")
        local=dt.datetime(2024,4,7,1,45,tzinfo=tz)
        first=calendar.timegm(local.replace(fold=0).utctimetuple())*10**9
        second=calendar.timegm(local.replace(fold=1).utctimetuple())*10**9
        self.assertEqual(second-first,1800*10**9)
        self.assertEqual(utc_dt(first).astimezone(tz).fold,0)
        self.assertEqual(utc_dt(second).astimezone(tz).fold,1)
        with TemporaryDirectory() as d:
            p=Path(d)/"fold.parquet"
            write_file(orig_table([first,second],"Australia/Lord_Howe"),"arrow",p)
            for engine in ("arrow","pandas","polars","duckdb"):
                ids,_,_,v,_=read_file(p,engine);self.assertEqual(v,[first,second]);self.assertEqual(ids,[0,1])
    def test_spring_gap_no_ambiguous_instant(self):
        t=ns_at("2024-03-10T07:00:00");tz=zoneinfo.ZoneInfo("America/New_York")
        before=utc_dt(t-10**9).astimezone(tz);after=utc_dt(t).astimezone(tz)
        self.assertEqual((before.hour,before.minute,before.second),(1,59,59))
        self.assertEqual((after.hour,after.minute,after.second),(3,0,0))
    def test_truncation_class(self):
        self.assertEqual(classify(-1,0),"micro_trunc")
        self.assertEqual(classify(-1,-1000),"micro_floor")
        self.assertEqual(classify(999,0),"micro_floor_or_trunc")
        self.assertEqual(classify(None,None),"exact")
        self.assertEqual(classify(None,0),"null_mismatch")
    def test_fixture_count_unique(self):
        for z in ZONES:
            v=make_values(z);self.assertEqual(len(v),len(set(v)))
            self.assertEqual(v.count(None),1)
        self.assertEqual(sum(len(make_values(z)) for z in ZONES),268)

if __name__=="__main__":unittest.main()
