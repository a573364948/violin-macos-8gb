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


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--search',action='store_true')
    ap.add_argument('--deep',action='store_true')
    args=ap.parse_args()
    start=time.perf_counter()
    subprocess.run([sys.executable,'-B',HERE/'history.py'],check=True,timeout=30)
    fault6e.run(count=10000 if args.deep else 1024)
    sim6e.main()
    cache6e.main()
    print('FAST_PASS seconds',round(time.perf_counter()-start,3),flush=True)
    if args.search:
        search()
        print('LAB_PASS seconds',round(time.perf_counter()-start,3))
