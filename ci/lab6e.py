"""Stage 6E portable telemetry checks. Numeric output only, no USB access."""
from collections import defaultdict
import re
import json
import sys
from pathlib import Path

HZ = 38_400_000
PLAN = (4, 2, 2, 4)
NS = 10**9
SCHEMA = {
    'start':'hz', 'end':'cancelled drops untracked reason',
    'anchor':'phase first raw0 raw1 upns hz ready',
    'caches':'path calls bos bytes us',
    'gpuwait':'waits ok budget stopping fatal below reached incomplete count',
    'fence':'id client group queue target poll reply state kind exit',
    'fencetime':'id startus budgetus pollus replyus',
    'window':'slot mode workers jobs ok failed total longest over60 over30 hz lease flush convert present',
    'sample':'t ready frames accepted fallback warm active',
    'memory':'slot mode workers jobs ok failed total longest hz bytes',
    'usb':'t ready state tx err stage',
    'sync':'t write done errors reads refused seq_ok no_seq unknown ws_import waits begin_missing begin_other end_missing gpu_failed wait_failed producer_failed',
}


def check(value, reason):
    if not value:
        raise ValueError(reason)


def parse(raw):
    check(raw.endswith(b'\n'), 'truncated')
    runs = defaultdict(dict)
    for line in raw.decode('ascii').splitlines():
        m = re.fullmatch(r'\[VIOLIN_S6C_RUN\] run=([0-9a-f]{16}) seq=(\d+) event=(\w+)((?: \w+=\d+)+)', line)
        check(m, 'syntax')
        key, seq, tag, fields = m.groups()
        seq = int(seq)
        check(int(key,16) and 0 < seq <= 128, 'identity')
        pairs = re.findall(r'(\w+)=(\d+)', fields)
        d = {k:int(v) for k,v in pairs}
        check(tag != 'memory', 'reserved')
        if tag == 'sample' and 'slot' in d:
            tag = 'memory'
        check(tag in SCHEMA and set(d) == set(SCHEMA[tag].split()) and
              len(d) == len(pairs) and max(d.values()) < 2**64, 'schema')
        check(runs[key].setdefault(seq,(tag,d)) == (tag,d), 'conflict')
    check(runs, 'no_data')
    return [analyze(rows) for rows in runs.values()]


def clock(anchors):
    if len(anchors) != 6:
        return False
    first = anchors[0]['first']
    low, high = 1, 2**64
    for i, (a,t) in enumerate(zip(anchors,(0,5,25,45,65,85))):
        p,q,u = a['raw0'],a['raw1'],a['upns']
        if not (first > 0 and a['phase']==i and a['first']==first and a['hz']==HZ and
                a['ready']==int(i==0) and first+t*HZ<=p<=q<first+(t+1)*HZ and
                q-p<=HZ//1000 and u>0):
            return False
        low = max(low,u+(first-q)*NS//HZ-84)
        high = min(high,u-(p-first)*NS//HZ+84)
    return low <= high and anchors[0]['upns'] > ((anchors[0]['raw0']+anchors[0]['raw1'])//2-first)*NS//HZ


def check_times(n, slow60, slow30, total, peak):
    """Feasible integer tick sum with at least one observation equal to peak."""
    a, b = HZ//60, HZ//30
    check(0 <= slow30 <= slow60 <= n and (peak > a)==bool(slow60)
          and (peak > b)==bool(slow30) and (peak > 0)==bool(n), 'timing bins')
    if not n:
        check(peak==total==0, 'empty timing')
        return
    fast, middle = n-slow60, slow60-slow30
    low = fast + middle*(a+1) + slow30*(b+1)
    low += peak - (b+1 if slow30 else a+1 if slow60 else 1)
    high = fast*min(peak,a) + middle*min(peak,b) + slow30*peak
    check(low <= total <= high, 'impossible duration sum')


def analyze(rows):
    check(sorted(rows)==list(range(1,len(rows)+1)), 'gap')
    groups = defaultdict(list)
    for n in sorted(rows):
        k,v = rows[n]
        groups[k].append(dict(v,seq=n))
    def one(k):
        check(len(groups[k])==1, 'cardinality')
        return groups[k][0]
    start,end = one('start'),one('end')
    check(start['seq']==1 and end['seq']==len(rows), 'boundary')
    check(start['hz']==HZ and end['reason']!=5, 'raw_clock')
    check(end['drops']==0, 'lost_packets')
    check([c['path'] for c in groups['caches']]==[0,1,2], 'cache_paths')
    cache = []
    for c in groups['caches']:
        calls,us,size = c['calls'],c['us'],c['bytes']
        cache.append(dict(path=c['path'],calls=calls,objects=c['bos'],requested=size,us=us,
                          us_per_call=round(us/calls,3) if calls else None,
                          requested_MB_per_s=round(size/us,3) if us else None))
    w=one('gpuwait')
    check(w['count']==len(groups['fence'])==len(groups['fencetime'])<=4, 'sample_count')
    seen=set()
    samples=[]
    for f,t in zip(groups['fence'],groups['fencetime']):
        check(f['id']==t['id']>0 and f['id'] not in seen and t['seq']==f['seq']+1, 'pair')
        seen.add(f['id'])
        k,x=f['kind'],f['exit']
        check(k<=4 and x<=2 and (k!=1 or x==2), 'exit')
        if k in (3,4):
            check(x==1 and not f['state']&2 and f['poll']<f['target'] and f['reply']>=f['poll']
                  and (f['reply']>=f['target'])==(k==4) and
                  t['startus']+t['budgetus']<=t['pollus']<=t['replyus'], 'fence')
        samples.append([k,x,t['replyus']-t['pollus'] if 0<t['pollus']<=t['replyus'] else None])
    screen=[]
    for i,b in enumerate(groups['window']):
        check(i<4 and b['slot']==i and b['workers']==PLAN[i] and b['mode']==(1 if PLAN[i]==4 else 2)
              and b['hz']==HZ, 'plan')
        ok=b['ok']
        check((not ok or b['longest']>0) and b['jobs']==ok+b['failed'] and b['over30']<=b['over60']<=ok and
              b['longest']<=b['total']<=ok*b['longest'] and
              max(b[v] for v in ('lease','flush','convert','present'))<=b['total'], 'counter')
        for fps in (30,60):
            check((b['longest']*fps>HZ)==bool(b['over'+str(fps)]), 'threshold')
        check_times(ok,b['over60'],b['over30'],b['total'],b['longest'])
        screen.append([ok,b['failed'],b['over60'],b['over30'],round(b['total']*1000/HZ/ok,4) if ok else None])
    check(len(screen)==4, 'windows')
    for i,b in enumerate(groups['memory']):
        check(i<4 and b['slot']==i and b['workers']==PLAN[i] and b['hz']==HZ and
              b['jobs']==b['ok']+b['failed'] and b['bytes']==3276800 and
              b['mode']==(1 if PLAN[i]==4 else 2) and (not b['ok'] or b['longest']>0) and
              b['longest']<=b['total']<=b['longest']*b['ok'], 'memory')
    sync=groups['sync']
    for a,b in zip(sync,sync[1:]):
        check(all(b[k]>=a[k] for k in SCHEMA['sync'].split()),'sync_reversed')
    confirmed=bool(sync and all(sync[-1][k] for k in ('write','done','reads','seq_ok','ws_import'))
                   and sync[-1]['write']==sync[-1]['done'])
    clean = (confirmed and not any(end[k] for k in ('reason','untracked','cancelled')) and
             all(n>=3 and not f for n,f,*_ in screen) and len(groups['memory'])==4 and
             all(b['ok']==6 and not b['failed'] for b in groups['memory']) and
             bool(groups['usb'] and groups['sync']) and not any(u['err'] for u in groups['usb']) and
             not any(s[k] for s in groups['sync'] for k in ('errors','gpu_failed','producer_failed',
                 'no_seq','unknown','begin_missing','begin_other','end_missing','wait_failed','refused')))
    stable=clock(groups['anchor'])
    # Wait totals are independently sampled. A difference can include in-flight work.
    quiet = w['waits']==w['ok'] and not any(w[k] for k in SCHEMA['gpuwait'].split()[2:])
    return dict(clock=stable,cache=cache,waits={k:w[k] for k in SCHEMA['gpuwait'].split()},
                exceptions=samples,screen=screen,end_reason=end['reason'],
                precheck=bool(stable and clean and quiet),motion_verified=False,scanout_verified=False)


def projection(result):
    # Index by order within the USB history. No original IDs or absolute clocks.
    return [int(result['clock']),int(result['precheck']),
            [[c[k] for k in ('calls','objects','requested','us')] for c in result['cache']],
            [result['waits'][k] for k in SCHEMA['gpuwait'].split()],result['exceptions']]


def validate_projection(p):
    stable,passed,cache,w,samples=p
    check(stable in (0,1) and passed in (0,1) and len(cache)==3 and len(w)==9,'diagnostic shape')
    check(all(len(c)==4 and all(type(x)==int and 0<=x<2**64 for x in c) for c in cache),'cache')
    check(all(type(x)==int and 0<=x<2**64 for x in w) and w[-1]==len(samples)<=4,'counts')
    for kind,exit_path,delta in samples:
        check(kind in range(5) and exit_path in range(3) and
              (delta is None or type(delta)==int and 0<=delta<2**64),'exception')
        if kind in (3,4):
            check(exit_path==1 and delta is not None,'timeout')
    if passed:
        check(stable and w[0]==w[1] and not any(w[2:]),'unsafe projection')


if __name__=='__main__':
    print(json.dumps(parse(Path(sys.argv[1]).read_bytes()),indent=2))
