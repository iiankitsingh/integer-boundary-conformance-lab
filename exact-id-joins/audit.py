"""Independent group-product oracle based on exact integer strings or binary64 bits."""
from collections import defaultdict
from itertools import product
from pathlib import Path
import csv,json,struct,sys
def group(rows,floating,include_null):
    keys=defaultdict(list)
    for row,value in rows:
        if value is None:
            if include_null:keys[None].append(row)
            continue
        # Canonical bytes identify the actual binary64 bucket; these fixtures have no signed-zero ambiguity.
        k=struct.pack(">d",float(int(value))) if floating else str(int(value))
        keys[k].append(row)
    return keys
def cross(l,r,floating,include_null):
    a=group(l,floating,include_null);b=group(r,floating,include_null)
    return sorted([i,j] for key in set(a)&set(b) for i,j in product(a[key],b[key]))
def audit(out):
    doc=json.loads((out/"evidence.json").read_text());cases=doc["cases"]
    matrix=list(csv.DictReader((out/"matrix.csv").open()))
    assert len(cases)==len(matrix)==75 and len(doc["fixtures"])==5
    keys=set()
    for c,r in zip(cases,matrix):
        key=c["fixture"],c["engine"],c["mode"],c["kind"]
        assert key not in keys;keys.add(key)
        assert key==tuple(r[k] for k in ("fixture","engine","mode","key_kind")) and c["status"]==r["status"]=="pass"
        f=doc["fixtures"][key[0]];include=key[2]=="nullsafe" or (key[2]=="default" and key[1]=="pandas")
        exact=cross(f["left"],f["right"],False,include)
        declared=cross(f["left"],f["right"],key[3]=="float64",include)
        assert c["expected_exact"]==exact and c["expected_declared"]==c["actual"]==declared
        a={tuple(x) for x in declared};b={tuple(x) for x in exact}
        assert c["false_pairs"]==[list(x) for x in sorted(a-b)]
        assert c["missing_pairs"]==[list(x) for x in sorted(b-a)]
        assert [int(r[k]) for k in ("exact_pairs","declared_pairs","actual_pairs","false_vs_exact","missing_vs_exact")]==[len(b),len(a),len(a),len(a-b),len(b-a)]
        assert r["left_dtype"]==c["input_types"][0] and r["right_dtype"]==c["input_types"][1]
        assert all(t.lower() in ({"int64","bigint"} if key[3]=="int64" else {"float64","double"}) for t in c["input_types"])
    print(f"Independent grouped binary64/integer oracle verified {len(keys)} actual engine cases, with pair-level and dtype checks.")
if __name__=="__main__":audit(Path(sys.argv[1]))
