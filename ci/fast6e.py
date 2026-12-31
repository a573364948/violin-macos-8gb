"""Run the host lab. Use --search for a fresh C++ sweep, --deep for stress."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile
import time
import cache6e
import edge6f
import read6f
import contract6e
import early6e
import stream6e
import transfer6e
import fault6e
import sim6e
from lab6e import check

HERE=Path(__file__).resolve().parent


def search():
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/('bench.exe' if os.name=='nt' else 'bench')
        cmd=[os.environ.get('CXX','c++'),'-O2','-std=c++20','-pthread',
             HERE/'search6e.cpp','-o',exe]
        subprocess.run(cmd,check=True,timeout=100)
        text=subprocess.check_output([exe],text=True,timeout=120)
    groups={}
    for line in text.splitlines():
        workers,rows,policy,r,ms=line.split()
        key=tuple(map(int,(workers,rows,policy)))
        sample=groups.setdefault(key,{})
        check(r not in sample and math.isfinite(float(ms)) and float(ms)>0,'timing data')
        sample[r]=float(ms)
    expected={(n,b,p) for n in (2,4) for b in (32,64,128,256) for p in (0,1)}
    expected.update((n,2136//n,0) for n in (2,4))
    check(set(groups)==expected and all(set(v)==set('12345') for v in groups.values()),'incomplete sweep')
    result=[]
    for (n,b,p),times in groups.items():
        ref=groups[n,2136//n,0]
        result.append(dict(workers=n,rows=b,policy='queue' if p else 'static',
                           median_ms=round(median(times.values()),4),max_ms=round(max(times.values()),4),
                           paired_wins=sum(v<ref[r] for r,v in times.items()),
                           relative=round(median(v/ref[r] for r,v in times.items()),4)))
    result.sort(key=lambda a:(a['median_ms'],a['max_ms']))
    print('SEARCH_PASS',platform.system(),platform.machine(),'18 configs, 108 exact frames, host only')
    print('HOST_RANKING',json.dumps(result,separators=(',',':')))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            print('### CPU host only · 3200 × 2136 · five measured rounds\n',file=f)
            print('|Workers|Rows|Policy|Median ms|Worst ms|Wins vs same-thread baseline|',file=f)
            print('|--:|--:|:--|--:|--:|--:|',file=f)
            for x in result:
                print('|{workers}|{rows}|{policy}|{median_ms}|{max_ms}|{paired_wins}/5|'.format(**x),file=f)


def summary(cache, transfer):
    if not os.getenv('GITHUB_STEP_SUMMARY') or not cache['boots']:
        return
    def fmt(v):
        return '—' if v is None else f'{v:.2f}'
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
        print('### 6D → 6E · same-slot replay ·',cache['boots'],'boots\n',file=f)
        print('|Task|Slot|Workers|Valid groups|OK|Failed|Forecast ms|Observed ms|MdAPE %|Worst %|',file=f)
        print('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',file=f)
        for key, rows in transfer.items():
            for row in rows:
                fields=[key,row['slot'],row['workers'],row['test_n'],row['ok'],row['failed']]
                fields.extend(fmt(row[k]) for k in ('predicted_ms','observed_ms','mdape','worst_ape'))
                print('|'+ '|'.join(map(str, fields))+'|',file=f)
        print('\nSuccessful job times only. No physical FPS or cross-slot speed claim.\n',file=f)
        print('|Cache path|Groups from boot 5|Calls WAPE %|Objects WAPE %|Requested bytes WAPE %|',file=f)
        print('|---|---:|---:|---:|---:|',file=f)
        for i,path in enumerate(cache.get('paths',[])):
            values=path.get('from_boot5_wape') or [None]*3
            print(f"|{i}|{path.get('from_boot5_n',0)}|"+'|'.join(map(fmt,values))+'|',file=f)
        print(file=f)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--search',action='store_true')
    ap.add_argument('--deep',action='store_true')
    args=ap.parse_args()
    start=time.perf_counter()
    subprocess.run([sys.executable,'-B',HERE/'history.py'],check=True,timeout=30)
    fault6e.run(count=10000 if args.deep else 1024)
    stream6e.tests()
    contract6e.tests()
    read6f.tests()
    for name in ('writer6f.py','budget6f.py','replay6f.py','review6f.py','early6f.py','order6f.py','test_preview6f.py','gategrid6f.py','gatelag6f.py','repeat6f.py','test_timing6f.py','replay6g.py','limits6g.py','incidents6g.py','notice6g.py','window6g.py','test_outside6g.py','test_host6h.py','batch6h.py','archive6h.py','archive6i.py','window6j.py','search6j.py','test_journal6j.py','archive6j.py','deadlines6j.py','bounds6j.py','test_budget6k.py','phase6k.py','schedule6k.py','calibrate6k.py'):
        subprocess.run([sys.executable,'-B',HERE/name],check=True,timeout=20)
    edge6f.run()
    subprocess.run([sys.executable,'-B',HERE/'motion6e.py'],check=True,timeout=20)
    early6e.main()
    sim6e.main()
    summary(cache6e.main(),transfer6e.main())
    print('FAST_PASS seconds',round(time.perf_counter()-start,3),flush=True)
    if args.search:
        search()
        print('LAB_PASS seconds',round(time.perf_counter()-start,3))
