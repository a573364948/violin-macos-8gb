"""Deterministic stream mutations. All input generated in memory."""
import random
import re
from lab6e import SCHEMA, HZ, PLAN, parse, check, projection, validate_projection


def fixture(late=False):
    rows=[]
    def add(tag, **values):
        keys=SCHEMA[tag].split()
        check(set(values)<=set(keys),'generator typo')
        fields=' '.join(f'{k}={values.get(k,0)}' for k in keys)
        name='sample' if tag=='memory' else tag
        rows.append(f'[VIOLIN_S6C_RUN] run=0000000000000001 seq={len(rows)+1} event={name} {fields}\n')
    add('start',hz=HZ)
    for i,t in enumerate((0,5,25,45,65,85)):
        raw=HZ*(1+t)
        add('anchor',phase=i,first=HZ,raw0=raw,raw1=raw+12,upns=(t+1)*10**9,hz=HZ,ready=int(i==0))
    add('usb',ready=1)
    for t in (0,85):
        add('sync',t=t,write=1+t,done=1+t,reads=1+t,seq_ok=1+t,ws_import=1)
    for i,n in enumerate(PLAN):
        add('window',slot=i,mode=1 if n==4 else 2,workers=n,jobs=5,ok=5,total=3200000,longest=640000,hz=HZ)
    for i in range(3):
        add('caches',path=i,calls=2,bos=3,bytes=8192,us=4)
    add('gpuwait',waits=9,ok=9-int(late),budget=int(late),reached=int(late),count=int(late))
    if late:
        add('fence',id=1,client=1,group=1,target=9,poll=8,reply=9,state=1,kind=4,exit=1)
        add('fencetime',id=1,startus=10,budgetus=2000000,pollus=2000010,replyus=2000020)
    for i,n in enumerate(PLAN):
        add('memory',slot=i,mode=1 if n==4 else 2,workers=n,jobs=6,ok=6,total=600,longest=100,hz=HZ,bytes=3276800)
    add('end')
    return rows


def run(seed=6041, count=1024):
    rng=random.Random(seed)
    good,late=fixture(),fixture(True)
    def read(lines):
        return parse(''.join(lines).encode())[0]
    check(read(good)['precheck'],'control')
    check(read(late)['exceptions']==[[4,1,10]] and not read(late)['precheck'],'late control')
    for rows in (good,late):
        validate_projection(projection(read(rows)))
    cases=[('start','hz',24000000),('anchor','upns',0),('anchor','raw1',1),
           ('window','failed',1),('window','over60',5),('window','workers',8),
           ('memory','hz',24000000),('sync','done',0),('sync','refused',1),
           ('end','drops',1),('usb','err',1),('end','untracked',1),
           ('caches','path',7),('gpuwait','count',5),('gpuwait','fatal',1),
           ('end','cancelled',1)]
    rejected=0
    for i in range(count):
        rows=good.copy()
        # Vary run identity and inject different validly formatted counter corruptions.
        token=f'{rng.randrange(1,2**64):016x}'
        rows=[r.replace('0000000000000001',token) for r in rows]
        k=i%(len(cases)+4)
        pos=rng.randrange(len(rows))
        if k<len(cases):
            event,key,value=cases[k]
            if key in ('drops','refused','err','untracked','fatal','failed'):
                value=rng.randint(1,65535)
            valid=[j for j,r in enumerate(rows) if 'event='+event+' ' in r]
            if event=='memory':
                valid=[j for j,r in enumerate(rows) if 'event=sample ' in r and 'bytes=' in r]
            if event=='sync' and key=='done':
                valid=valid[-1:]
            pos=rng.choice(valid)
            rows[pos]=re.sub(' '+key+'=[0-9]+',' '+key+'='+str(value),rows[pos])
        elif k==len(cases):
            rows.pop(pos)
        elif k==len(cases)+1:
            rows.append(rows[pos].replace(token,'0000000000000002'))
        elif k==len(cases)+2:
            rows.append(re.sub(r'=([0-9]+)\n$',r'=99999\n',rows[pos]))
        else:
            rows[-1]=rows[-1].rstrip()
        try:
            verdict=parse(''.join(rows).encode())
        except ValueError:
            verdict=[]
        check(not any(v['precheck'] for v in verdict),f'escaped seed={seed} iteration={i}')
        rejected+=1
    for key,value in [('id',2),('replyus',1),('pollus',1),('budgetus',3000000)]:
        rows=[re.sub(' '+key+'=[0-9]+',' '+key+'='+str(value),r) if 'event=fencetime' in r else r for r in late]
        try:
            read(rows)
        except ValueError:
            continue
        raise AssertionError(key)
    for _ in range(32):
        rows=good+rng.choices(good,k=5)
        rng.shuffle(rows)
        check(read(rows)==read(good),'duplicate replay')
    print('FAULT_PASS',dict(seed=seed,injections=rejected,classes=len(cases)+4,fence=4,retransmit=32))


if __name__=='__main__':
    run()
