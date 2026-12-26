import csv,argparse,collections
from pathlib import Path
def run(old,new):
    def load(path):return list(csv.DictReader(path.open()))
    assert (old/"fixtures.csv").read_bytes()==(new/"fixtures.csv").read_bytes()
    assert (old/"timezone_hashes.csv").read_bytes()==(new/"timezone_hashes.csv").read_bytes()
    def grouped(path):
        d=collections.defaultdict(list)
        for r in load(path/"matrix.csv"):
            d[r["writer"],r["reader"]].append(r)
        return d
    a,b=grouped(old),grouped(new);assert a.keys()==b.keys()
    rows=[]
    for key in sorted(a):
        x,y=a[key],b[key]
        assert [(r["zone"],r["rows"]) for r in x]==[(r["zone"],r["rows"]) for r in y]
        assert [(r["label_literal_equal"],r["offset_checked"],r["offset_pass"]) for r in x]==[(r["label_literal_equal"],r["offset_checked"],r["offset_pass"]) for r in y]
        rows.append(dict(writer=key[0],reader=key[1],rows=sum(int(r["rows"]) for r in x),
                         old_exact=sum(int(r["exact"]) for r in x),new_exact=sum(int(r["exact"]) for r in y),
                         old_max_ns=max(int(r["max_abs_ns_diff"]) for r in x),new_max_ns=max(int(r["max_abs_ns_diff"]) for r in y),
                         zones_label_preserved=sum(r["label_literal_equal"]=="True" for r in x)))
    assert len(rows)==16 and all(r["new_exact"]==r["rows"] for r in rows)
    with (new/"version-comparison.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)
    oldnative=load(new/"native-old.csv");newnative=load(new/"native-new.csv")
    assert len(oldnative)==len(newnative)==18
    assert all(r["sql_type"]=="TIMESTAMP WITH TIME ZONE" for r in oldnative)
    assert all(r["sql_type"]=="TIMESTAMPTZ_NS" and r["rows"]==r["exact"] for r in newnative)
    assert all(a["first_rendered"]==b["first_rendered"] and a["zone"]==b["zone"] and a["session"]==b["session"] and a["source"]==b["source"] for a,b in zip(oldnative,newnative))
    print("Old exact",sum(r["old_exact"] for r in rows),"new exact",sum(r["new_exact"] for r in rows),"both 18 native type/session comparisons verified.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("old",type=Path);p.add_argument("new",type=Path);a=p.parse_args();run(a.old,a.new)
