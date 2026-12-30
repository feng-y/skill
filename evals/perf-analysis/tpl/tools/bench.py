"""Run baseline (A) and candidate (B) in the given order; print each run and per-arm medians."""
import argparse,statistics,subprocess,re,os
ap=argparse.ArgumentParser(); ap.add_argument('--order',default='ABBAABBA'); a=ap.parse_args()
root=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); res={'A':[],'B':[]}
for i,c in enumerate(a.order):
    out=subprocess.run([os.path.join(root,'bin','baseline' if c=='A' else 'candidate')],capture_output=True,text=True).stdout
    m=re.search(r'processed=(\d+)/200 cpu_s=([\d.]+)',out); assert m and m.group(1)=='200',out
    res[c].append(float(m.group(2))); print(i,c,m.group(2))
for k,v in res.items(): print(k,'median',statistics.median(v))
