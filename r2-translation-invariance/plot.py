"""Create a metadata-free SVG directly from the summary CSV."""
import csv, math
from pathlib import Path
r=[a for a in csv.DictReader(open('results/summary.csv')) if a['n']=='all' and a['method']=='sklearn_r2']
offsets=sorted({int(a['offset']) for a in r})
labels=['0']+[f'2^{int(math.log2(o))}' for o in offsets[1:]]
W,H=1040,500
s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="R squared precision failures as numerical offsets increase">','<rect width="1040" height="500" fill="white"/>','<g font-family="Arial, sans-serif" fill="#152b45">','<text x="35" y="37" font-size="24" font-weight="bold">R² precision: computation error vs input loss</text>','<text x="35" y="61" font-size="14">90 paired synthetic fixtures per dtype/offset; scikit-learn 1.8.0; threshold |error| &gt; 1e−8</text>']
for d,x0 in [('float32',64),('float64',578)]:
    y0=111;width=413;height=275
    s.append(f'<text x="{x0}" y="91" font-size="17" font-weight="bold">{d}</text>')
    for val in (0,25,50,75,100):
        yy=y0+height*(1-val/100)
        s.append(f'<line x1="{x0}" y1="{yy}" x2="{x0+width}" y2="{yy}" stroke="#dce5ed"/>')
        s.append(f'<text x="{x0-8}" y="{yy+4}" font-size="12" text-anchor="end">{val}%</text>')
    for j,o in enumerate(offsets):
        a=next(v for v in r if v['dtype']==d and int(v['offset'])==o)
        xx=x0+j*width/10+5
        loss=int(a['input_loss'])/90
        # Computing error count out of all 90, not valid-only denominator.
        err=int(a['error_gt_1e_8'])/90
        const=int(a['represented_constant'])/90
        for dx,frac,color in [(0,err,'#0072B5'),(12,loss,'#E60012'),(24,const,'#8695a2')]:
            h=frac*height
            s.append(f'<rect x="{xx+dx}" y="{y0+height-h}" width="10" height="{h}" fill="{color}"/>')
        s.append(f'<text transform="translate({xx+17},{y0+height+15}) rotate(-45)" text-anchor="end" font-size="11">{labels[j]}</text>')
    s.append(f'<text x="{x0+width/2}" y="435" font-size="13" text-anchor="middle">Numerical offset</text>')
for pos,color,txt in [(55,'#0072B5','Computation error (valid oracle)'),(365,'#E60012','Input quantized'),(655,'#8695a2','Reference became constant')]:
    s.append(f'<rect x="{pos}" y="459" width="12" height="12" fill="{color}"/><text x="{pos+18}" y="470" font-size="13">{txt}</text>')
s.append('</g></svg>')
Path('results/precision.svg').write_text('\n'.join(s)+'\n')
