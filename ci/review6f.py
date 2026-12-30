"""Replay a separately reviewed, numeric 6F archive. Partial runs never train the model."""
import json
from pathlib import Path
from replay6f import regression,render,tags,schema
from read6f import analyze
from lab6e import check
from budget6f import bench
import writer6f

def observe(rows):
    sync=[]
    windows=[]
    for tag,*values in rows:
        name=tags[tag]
        d=dict(zip(schema[name].split(),values,strict=True))
        if name=='sync':sync.append(d)
        if name=='window':
            windows.append([d[k] for k in 'slot workers hz jobs ok failed over60 over30 total longest lease flush convert present'.split()])
    return sync,windows

def run(d):
    check(set(d)=={'boots','sessions'},'layout')
    data=d['boots']
    regression(data)
    raw=render(data)
    writer6f.tests(raw)
    boots=analyze(raw)['boots']
    groups=[]
    alerts=[]
    for i,(g,r) in enumerate(zip(data,boots,strict=True),1):
        sync,windows=observe(g)
        if r['closed']:groups.append(windows)
        first=lambda k:next((v['t'] for v in sync if v[k]),None)
        alerts.append([i,int(r['closed']),first('wait_failed'),first('gpu_failed'),sync[-1]['t']])
        check(first('wait_failed')==r['first_failure_s'],'first observation')
    print('ALERTS_PASS ordinal closed first_wait_failure first_gpu_failure last_sync',alerts)
    check([len(g) for g in data]==[91,91,91,91,23,93,91] and len(groups)==6,'6F coverage')
    check([a[2:4] for a in alerts]==[[20,None]]*4+[[25,25],[20,25],[20,None]],'alert baseline')
    check(not d['sessions'],'unverified WS fork')
    closed=[r['readwait'][-1] for r in boots if r['closed']]
    check(sum(sum(x['initial']) for x in closed)==489 and
          sum(x['reasons'][1] for x in closed)==77,'wait totals')
    bench(groups)
    print('WS_EXCLUDED historical suffix changed')

if __name__=='__main__':
    run(json.loads(Path(__file__).with_name('history6f.json').read_bytes()))
