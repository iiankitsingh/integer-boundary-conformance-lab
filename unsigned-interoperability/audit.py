"""Independent exact-value oracle from recorded typed representations."""
import csv,json,math,sys
from pathlib import Path
from decimal import Decimal
def raw_equal(actual,expected):
    if actual is None:return expected is None
    if expected is None:return False
    tag,value=actual["type"],actual["value"]
    if tag=="float":
        n,d=float.fromhex(value).as_integer_ratio();return n==int(expected)*d
    if tag in ("int","decimal"):return Decimal(value)==Decimal(expected)
    if tag=="text":return value==str(expected)
    raise ValueError(tag)
def audit(out):
    payload=json.loads((out/"evidence.json").read_text())
    # Independent literal reconstruction in decimal text, not study imports.
    L=["0","1","9007199254740991","9007199254740992","9007199254740993","9007199254740994","9223372036854775807","9223372036854775808","9223372036854775809","18446744073709551614","18446744073709551615","9223372036854775808",None,None]
    M=["-9223372036854775808","-1","0","9223372036854775807","0","9007199254740993","9223372036854775808","18446744073709551615"]
    cases=payload["parquet_cases"];seen=set()
    with (out/"parquet_matrix.csv").open() as f:matrix=list(csv.DictReader(f))
    assert len(cases)==len(matrix)==32
    for c,r in zip(cases,matrix):
        key=(c["fixture"],c["writer"],c["reader"]);assert key not in seen;seen.add(key)
        assert key==tuple(r[k] for k in ("fixture","writer","reader"))
        values=L if key[0]=="nullable" else L[:-2]
        assert c["status"]==r["status"]=="pass" and c["stored_type"]==r["stored_type"]=="uint64"
        assert c["read_type"]==r["read_type"] and c["read_type"].lower() in ("uint64","ubigint")
        assert c["row_ids"]==list(range(len(values))) and int(r["rows"])==len(values)
        assert len(c["actual"])==len(c["expected"])==len(values)
        for expected,actual,reported in zip(values,c["actual"],c["expected"]):
            assert reported==({"type":"int","value":expected} if expected is not None else None)
            assert actual==reported and raw_equal(actual,expected)
    with (out/"mixed_matrix.csv").open() as f:matrix=list(csv.DictReader(f))
    assert len(matrix)==len(payload["mixed_cases"])==8
    for c,r in zip(payload["mixed_cases"],matrix):
        assert all(c[k]==r[k] for k in ("engine","mode","status"))
        if c["status"]=="rejected":
            assert c["mode"]=="native" and c["engine"]=="pyarrow" and r["exact_count"]==""
            continue
        assert c["expected"]==M and len(c["actual"])==8 and r["dtype"]==c["dtype"]
        eq=[raw_equal(v,e) for v,e in zip(c["actual"],M)]
        assert c["equal"]==eq and sum(eq)==c["exact_count"]==int(r["exact_count"])
        assert sum(v["type"]=="int" for v in c["actual"])==int(r["integer_type_count"])
        if c["mode"]=="text":assert all(eq) and all(v["type"]=="text" for v in c["actual"])
    print("Independent decimal and exact binary-ratio audit verified all 32 Parquet and 8 mixed-schema cases.")
if __name__=="__main__":audit(Path(sys.argv[1]))
