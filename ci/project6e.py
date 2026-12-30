"""Rebuild alert inputs from numeric observations. Absent telemetry is synthetic."""
from pathlib import Path
import json
from lab6e import SCHEMA, HZ, check
from stream6e import Incremental


def generate(d):
    runs=d['usb'][12:18]
    cut=d['censored'][0]
    check(len(runs)==6 and cut[0]==21,'history shape')
    for i,run in enumerate(runs+[None],1):
        lines=[]

        def emit(tag,**fields):
            keys=SCHEMA[tag].split()
            check(set(fields)<=set(keys),'invalid field')
            payload=' '.join(f'{k}={fields.get(k,0)}' for k in keys)
            name='sample' if tag=='memory' else tag
            lines.append(f'[VIOLIN_S6C_RUN] run={i:016x} seq={len(lines)+1} event={name} {payload}\n'.encode())

        def pairs(names,values):
            return dict(zip(names.split(),values,strict=True))

        def sync(row):
            emit('usb',t=row[0],ready=1)
            emit('sync',**pairs('t write done waits refused wait_failed gpu_failed',row))

        emit('start',hz=HZ)
        if run:
            snapshots=run[4][:-1]
        else:
            # Extra numeric sync observations from the incomplete 6E capture only.
            snapshots=[[t,0,0,0,0,0,0] for t in (0,5,10,15)]
            snapshots.extend([[20,10,10,7,6,6,0],[25,27,27,21,8,8,0]])
            check([s[0] for s in snapshots]==cut[2] and snapshots[-1][1:3]+snapshots[-1][4:6]==cut[3],
                  'partial evidence changed')
        for row in snapshots:
            sync(row)
            emit('sample',t=row[0],frames=cut[4] if not run and row==snapshots[-1] else 0)
            if row[0] in (15,20,40,60,80,100):
                phase=(15,20,40,60,80,100).index(row[0])
                raw=(1+row[0])*HZ
                emit('anchor',phase=phase,first=16*HZ,raw0=raw,raw1=raw+12,hz=HZ,
                     upns=(1+row[0])*10**9,ready=int(phase==0))
        if run:
            for row in run[2]:
                emit('window',mode=4//row[1],**pairs('slot workers hz jobs ok failed over60 over30 total longest lease flush convert present',row))
            for path,counts in enumerate(run[7][2]):
                emit('caches',path=path,**pairs('calls bos bytes us',counts))
            emit('gpuwait',**pairs(SCHEMA['gpuwait'],run[7][3]))
            for row in run[3]:
                emit('memory',mode=4//row[1],**pairs('slot workers hz jobs ok failed total longest bytes',row))
            sync(run[4][-1])
            emit('end',reason=run[5])
        check(len(lines)==(run[1] if run else cut[0]),'projection length')
        yield from lines


def archived():
    data=json.loads(Path(__file__).with_name('history.json').read_bytes())
    lines=list(generate(data))
    engine=Incremental()
    outputs=[engine.feed(line) for line in lines]
    check(len(outputs)==531 and sum(r['closed'] for r in outputs[-1]['boots'])==6,'completion')
    for i,run in enumerate(data['usb'][12:18]):
        alerts=[x['boots'][i] for x in outputs[i*85:(i+1)*85]]
        check(all(v['first_failure_s']==(None if j<15 else 20) for j,v in enumerate(alerts))
              and alerts[-1]['failed']==run[4][-1][5],'alert timing')
    check(outputs[-1]['boots'][-1]['first_failure_s']==20 and not outputs[-1]['boots'][-1]['closed'],'truncated last boot')
    return lines
