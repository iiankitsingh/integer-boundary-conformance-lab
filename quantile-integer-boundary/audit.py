"""Independent, stdlib-only rank and binary64 oracle for the saved report."""
from collections import Counter
import argparse
import csv
from fractions import Fraction as F
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
STARTS={"small":10,"above_2p53":9007199254740984,"below_minus_2p53":-9007199254741000,
        "int64_max":9223372036854775776,"int64_min":-9223372036854775808}
MULTISETS={"nine":{0:1,1:2,2:1,5:1,9:1,11:1,16:1,31:1},
           "twelve":{0:2,1:2,2:1,4:1,7:2,12:1,15:1,24:1,31:1}}
QUANTILES=("0","1/8","1/4","1/2","3/4","1")
VERSIONS={"numpy":"2.2.6","pandas":"2.2.3","polars":"1.31.0","pyarrow":"19.0.1","duckdb":"1.3.2"}
FIELDS=("fixture","multiset","engine","nullable","order","q","method")


def rank_value(counts,rank):
    for val,count in sorted(counts.items()):
        if rank<count:
            return val
        rank-=count
    raise ValueError("Rank outside sample")


def reference(counts,q,mode):
    n=sum(counts.values())
    if mode=="disc":
        num,den=(n*q).numerator,(n*q).denominator
        return F(rank_value(counts,max(0,(num+den-1)//den-1)))
    t=(n-1)*q
    lo,rem=divmod(t.numerator,t.denominator)
    low=rank_value(counts,lo)
    if mode in ("lower","direct_lower"):
        return F(low)
    high=rank_value(counts,lo+(rem>0))
    if mode=="higher":
        return F(high)
    if mode in ("linear","cont"):
        return F(low*(t.denominator-rem)+high*rem,t.denominator)
    raise ValueError(mode)


def rounded_binary64(x):
    if not x: return F(0)
    sign=1 if x>0 else -1
    magnitude=abs(x)
    exponent=magnitude.numerator.bit_length()-magnitude.denominator.bit_length()
    if magnitude<F(2)**exponent: exponent-=1
    step=F(2)**(exponent-52)
    return sign*round(magnitude/step)*step


def audit(path, platform="linux"):
    data=json.loads((path/"evidence.json").read_text())
    assert data["versions"]==VERSIONS
    expected_keys=set()
    for f,start in STARTS.items():
        for m,counts in MULTISETS.items():
            assert data["fixtures"][f][m]==[str(start+x) for x,n in sorted(counts.items(),reverse=True) for _ in range(n)]
            for e in VERSIONS:
                for nullable in ([False] if e=="numpy" else [False,True]):
                    for order in (["descending","ascending"] if f=="small" and m=="nine" else ["descending"]):
                        for q in QUANTILES:
                            modes=["disc","cont"] if e=="duckdb" else ["lower","higher","linear"]
                            if not nullable and order=="descending":modes+=["direct_lower"]
                            for mode in modes:
                                expected_keys.add((f,m,e,nullable,order,q,mode))
    rows=data["rows"]
    assert len(rows)==len(expected_keys)==1950
    assert {tuple(x[k] for k in FIELDS) for x in rows}==expected_keys
    lookup={}
    for row in rows:
        f,m,e,null,order,q,mode=(row[k] for k in FIELDS)
        lookup[f,m,e,null,order,q,mode]=row
        counts={STARTS[f]+v:n for v,n in MULTISETS[m].items()}
        ref=reference(counts,F(q),mode)
        assert F(row["expected"])==ref
        actual=F(row["actual"]); nearest=rounded_binary64(ref)
        assert F(row["numeric_error"])==actual-ref
        assert row["exact_match"]==(actual==ref)
        kind=row["representation"]
        assert kind in ("integer","float")
        if kind=="integer":
            assert actual.denominator==1 and row["binary64_match"] is None
            expected_status="exact" if actual==ref else ("integer_equal_to_rounded_binary64" if actual==nearest else "different")
        else:
            assert row["binary64_match"]==(actual==nearest)
            expected_status="exact" if actual==ref else ("rounded_binary64" if actual==nearest else "different")
        assert row["status"]==expected_status
        # The Mac arm64 replay exposed a platform-specific nullable upper-bound
        # cast. Check the exact observation, not merely a looser status count.
        arm_case = (platform=="macos-arm64" and e=="pandas" and null
                    and f=="int64_max" and mode=="linear")
        if arm_case:
            assert kind=="integer" and actual==2**63-1
            assert row["status"]==("exact" if q=="1" else "different")
        else:
            assert row["status"]!="different"
        if mode=="direct_lower": assert kind=="integer" and actual==ref
    compared=0
    fields=("expected","actual","representation","status","warning_categories")
    for key,asc in lookup.items():
        if key[4]=="ascending":
            desc=lookup[(*key[:4],"descending",*key[5:])]
            assert all(asc[k]==desc[k] for k in fields)
            compared+=1
    assert compared==150
    warnings=[r for r in rows if r["warning_categories"]]
    warning_label = ("RuntimeWarning;RuntimeWarning" if platform=="macos-arm64"
                     else "RuntimeWarning")
    assert len(warnings)==12 and all((r["engine"],r["nullable"],r["fixture"],r["method"],r["warning_categories"])==("pandas",True,"int64_max","linear",warning_label) for r in warnings)
    if platform=="macos-arm64":
        assert Counter(r["status"] for r in rows)=={
            "exact":1517,"rounded_binary64":400,
            "integer_equal_to_rounded_binary64":23,"different":10}
    else:
        assert Counter(r["status"] for r in rows)=={
            "exact":1515,"rounded_binary64":412,
            "integer_equal_to_rounded_binary64":23}
    sums=json.loads((path/"summary.json").read_text())
    assert len(sums)==19
    for s in sums:
        sub=[r for r in rows if r["engine"]==s["engine"] and r["method"]==s["method"] and r["order"]=="descending"]
        c=Counter(r["status"] for r in sub)
        assert s==dict(engine=s["engine"],method=s["method"],total=len(sub),exact=c["exact"],
            rounded=c["rounded_binary64"],integer_equal_to_rounded=c["integer_equal_to_rounded_binary64"],
            different=c["different"],other=0,integer=sum(r["representation"]=="integer" for r in sub),
            warning_cases=sum(bool(r["warning_categories"]) for r in sub))
    with (path/"matrix.csv").open(newline="") as f:
        matrix=list(csv.DictReader(f))
    assert len(matrix)==len(rows)
    for actual,raw in zip(matrix,rows):
        assert actual=={k:"" if v is None else str(v) for k,v in raw.items()}
    return dict(cases=len(rows),order_controls=compared,summary_groups=len(sums),direct_controls=sum(r["method"]=="direct_lower" for r in rows),warnings=len(warnings))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--results",type=Path,default=ROOT/"results")
    parser.add_argument("--platform",choices=("linux","macos-arm64"),default="linux")
    args=parser.parse_args()
    print(audit(args.results,args.platform))
