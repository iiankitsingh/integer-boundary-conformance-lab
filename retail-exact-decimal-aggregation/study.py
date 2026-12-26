import argparse,collections,csv,hashlib,json,math,sqlite3,zipfile
from decimal import Decimal as D,localcontext,ROUND_HALF_EVEN,ROUND_HALF_UP
from pathlib import Path
from lxml import etree
import numpy as np
import pandas as pd
import pyarrow as pa
import openpyxl

MAIN="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
XLSX_SHA="43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d"

def scaled_integer(p,scale):
    n,d=p.as_integer_ratio();value,r=divmod(n*scale,d)
    assert r==0
    return value

def cents(x,scale,away=False):
    q,r=divmod(abs(x)*100,scale)
    if 2*r>scale or (2*r==scale and (away or q%2==1)):q+=1
    return -q if x<0 else q

def within_half_cent(x,scale):
    return abs((2*abs(x)*100)%(2*scale)-scale)*10**9<=200*scale

def float_cents(v):
    return int(D.from_float(float(v)).quantize(D(".01"),rounding=ROUND_HALF_EVEN)*100)

def width_ok(vals,bound):return sum(abs(v) for v in vals)<=bound

def row_stream(path):
    with zipfile.ZipFile(path) as z:
        shared=[]
        if "xl/sharedStrings.xml" in z.namelist():
            root=etree.fromstring(z.read("xl/sharedStrings.xml"))
            shared=["".join(e.text or "" for e in si.iter(MAIN+"t")) for si in root]
        with z.open("xl/worksheets/sheet1.xml") as f:
            for event,row in etree.iterparse(f,events=("end",),tag=MAIN+"row"):
                vals={}
                for c in row.iterchildren(MAIN+"c"):
                    ref=c.attrib["r"];col=ref.rstrip("0123456789")
                    if col not in ("A","D","F"):continue
                    typ=c.attrib.get("t","n");v=c.find(MAIN+"v")
                    if typ=="inlineStr":value="".join(e.text or "" for e in c.iter(MAIN+"t"))
                    elif v is None:value=None
                    elif typ=="s":value=shared[int(v.text)]
                    else:value=v.text
                    vals[col]=value
                if row.attrib["r"]=="1":
                    assert vals=={"A":"InvoiceNo","D":"Quantity","F":"UnitPrice"},vals
                else:
                    assert vals.get("A") and vals.get("D") is not None and vals.get("F") is not None
                    quantity=D(vals["D"]);price=D(vals["F"])
                    assert quantity.is_finite() and quantity==quantity.to_integral_value() and price.is_finite()
                    yield vals["A"],int(quantity),price
                row.clear()
                while row.getprevious() is not None:del row.getparent()[0]

def load(path):
    keys={};groups=[];quant=[];prices=[]
    for inv,q,p in row_stream(path):
        if inv not in keys:keys[inv]=len(keys)
        groups.append(keys[inv]);quant.append(q);prices.append(p)
    assert len(groups)==541909
    return keys,groups,quant,prices

def independent_readback(path,keys,groups,quant,prices):
    wb=openpyxl.load_workbook(path,read_only=True,data_only=True)
    sheet=wb["Online Retail"];i=0
    for row in sheet.iter_rows(min_row=2,min_col=1,max_col=6,values_only=True):
        inv,q,p=row[0],row[3],row[5]
        assert keys[str(inv)]==groups[i] and q==quant[i] and float(p)==float(prices[i]),i
        i+=1
    wb.close();assert i==len(groups)
    return i

def policy_summary(expected,values):
    deltas=[values[i]-x for i,x in expected.items()]
    return dict(groups=len(deltas),changed=sum(x!=0 for x in deltas),signed_delta_pence=sum(deltas),
                total_absolute_delta_pence=sum(abs(x) for x in deltas),max_abs_delta_pence=max(map(abs,deltas),default=0))

def incremental(values):
    total=0.
    for v in values:total+=v
    return total

def arrow_sum(groups,values,places):
    arr=pa.array([D(x).scaleb(-places) for x in values],type=pa.decimal128(38,places))
    table=pa.table({"g":pa.array(groups,type=pa.int32()),"a":arr})
    raw=table.group_by("g",use_threads=False).aggregate([("a","sum")]).to_pydict()
    return dict(zip(raw["g"],[scaled_integer(v,10**places) for v in raw["a_sum"]]))

def run(path,out):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==XLSX_SHA
    with localcontext() as ctx:
        ctx.prec=80
        keys,groups,quant,prices=load(path)
        readback=independent_readback(path,keys,groups,quant,prices)
        places=max(2,max(-p.as_tuple().exponent for p in prices));scale=10**places
        unit=[scaled_integer(p,scale) for p in prices]
        amounts=[q*u for q,u in zip(quant,unit)]
        raw=collections.defaultdict(int);line=collections.defaultdict(int);unitround=collections.defaultdict(int)
        dec=collections.defaultdict(D);strict=collections.defaultdict(int)
        sg=[];sc=[];idxs=collections.defaultdict(list)
        strict_rows=0;half_rows=0
        for i,(g,q,p,u,x) in enumerate(zip(groups,quant,prices,unit,amounts)):
            raw[g]+=x
            line[g]+=cents(x,scale)
            unitround[g]+=q*cents(u,scale)
            dec[g]+=p*q
            idxs[g].append(i)
            assert cents(x,scale)==int((p*q).quantize(D(".01"),rounding=ROUND_HALF_EVEN)*100)
            half_rows+=2*(abs(x)*100%scale)==scale
            if u*100%scale==0:
                v=q*(u*100//scale);strict[g]+=v;sg.append(g);sc.append(v);strict_rows+=1
        assert all(scaled_integer(v,scale)==raw[g] for g,v in dec.items())
        invoice={g:cents(x,scale) for g,x in raw.items()}
        away={g:cents(x,scale,True) for g,x in raw.items()}
        for g,x in raw.items():
            assert invoice[g]==int(dec[g].quantize(D(".01"),rounding=ROUND_HALF_EVEN)*100)
            assert away[g]==int(dec[g].quantize(D(".01"),rounding=ROUND_HALF_UP)*100)
        core_checks={}
        if places<=38 and width_ok(amounts,10**38-1):
            assert arrow_sum(groups,amounts,places)==raw;core_checks["pyarrow_decimal_raw"]=len(raw)
        else:core_checks["pyarrow_decimal_raw"]="not applicable: decimal128 width/scale bound"
        if width_ok(sc,2**63-1):
            g=np.array(sg,dtype=np.int64);v=np.array(sc,dtype=np.int64)
            accum=np.zeros(len(keys),dtype=np.int64)
            np.add.at(accum,g,v)
            assert {k:int(accum[k]) for k in strict}==strict
            frame=pd.DataFrame({"g":g,"v":v})
            pv={int(k):int(v) for k,v in frame.groupby("g",sort=True)["v"].sum().items()}
            assert pv==strict
            con=sqlite3.connect(":memory:")
            con.execute("create table x (g integer, v integer)");con.executemany("insert into x values (?,?)",zip(sg,sc))
            assert dict(con.execute("select g,sum(v) from x group by g"))==strict;con.close()
            assert arrow_sum(sg,sc,2)==strict
            for name in ("numpy_int64","pandas_int64","sqlite_int64","pyarrow_decimal_cents"):core_checks[name]=len(strict)
        else:
            for name in ("numpy_int64","pandas_int64","sqlite_int64","pyarrow_decimal_cents"):core_checks[name]="not applicable: int64 width bound"
        f64=np.array(quant,dtype=np.float64)*np.array([float(p) for p in prices],dtype=np.float64)
        f32=np.array(quant,dtype=np.float32)*np.array([float(p) for p in prices],dtype=np.float32)
        methodstats=collections.defaultdict(lambda:dict(max_abs_amount_error=D(0),cent_diffs=0,half_cent_diffs=0,near_half_cent_diffs=0,signed_delta_pence=0,total_abs_delta_pence=0,max_abs_delta_pence=0))
        ordergroups=collections.Counter()
        for g,indices in idxs.items():
            a=f64[indices].tolist();b=f32[indices]
            v={"float64_iter_source":incremental(a),"float64_iter_reverse":incremental(reversed(a)),
               "float64_iter_abs_ascending":incremental(sorted(a,key=abs)),
               "float64_iter_abs_descending":incremental(sorted(a,key=abs,reverse=True)),
               "float64_numpy_sum":float(np.sum(a,dtype=np.float64)),"float64_fsum":math.fsum(a),
               "float32_numpy_sum":float(np.sum(b,dtype=np.float32)),"float32_numpy_reverse":float(np.sum(b[::-1],dtype=np.float32))}
            for name,y in v.items():
                s=methodstats[name];error=abs(D.from_float(y)-dec[g])
                s["max_abs_amount_error"]=max(s["max_abs_amount_error"],error)
                delta=float_cents(y)-invoice[g]
                s["cent_diffs"]+=delta!=0;s["half_cent_diffs"]+=(delta!=0 and 2*(abs(raw[g])*100%scale)==scale)
                s["near_half_cent_diffs"]+=(delta!=0 and within_half_cent(raw[g],scale))
                s["signed_delta_pence"]+=delta;s["total_abs_delta_pence"]+=abs(delta)
                s["max_abs_delta_pence"]=max(s["max_abs_delta_pence"],abs(delta))
            ordergroups["float64_iter_any_amount_diff"]+=len({v[k] for k in v if k.startswith("float64_iter")})>1
            ordergroups["float64_iter_any_cent_diff"]+=len({float_cents(v[k]) for k in v if k.startswith("float64_iter")})>1
            ordergroups["float32_order_amount_diff"]+=v["float32_numpy_sum"]!=v["float32_numpy_reverse"]
            ordergroups["float32_order_cent_diff"]+=float_cents(v["float32_numpy_sum"])!=float_cents(v["float32_numpy_reverse"])
        report=dict(source_rows=len(groups),invoice_groups=len(keys),price_scale=places,
            source_readback_checks=readback,decimal_group_oracle_checks=len(raw),decimal_line_rounding_checks=len(groups),
            strict_cent_rows=strict_rows,strict_cent_groups=len(strict),negative_quantities=sum(q<0 for q in quant),
            zero_prices=sum(p==0 for p in prices),negative_prices=sum(p<0 for p in prices),half_cent_line_products=half_rows,
            half_cent_invoice_totals=sum(2*(abs(x)*100%scale)==scale for x in raw.values()),
            near_half_cent_invoice_totals=sum(within_half_cent(x,scale) for x in raw.values()),
            exact_scaled_total=str(sum(raw.values())),exact_invoice_rounded_total_pence=sum(invoice.values()),
            rounding={"line_half_even":policy_summary(invoice,line),"unit_half_even":policy_summary(invoice,unitround),
                      "invoice_half_away":policy_summary(invoice,away)},engine_checks=core_checks,
            float_order_groups=dict(ordergroups),floating={k:{**v,"max_abs_amount_error":str(v["max_abs_amount_error"])} for k,v in methodstats.items()},
            versions={"numpy":np.__version__,"pandas":pd.__version__,"pyarrow":pa.__version__,"openpyxl":openpyxl.__version__,"sqlite":sqlite3.sqlite_version})
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    with (out/"floating.csv").open("w",newline="") as f:
        rows=[dict(method=m,**v) for m,v in sorted(report["floating"].items())]
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("workbook",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();run(a.workbook,a.out)
