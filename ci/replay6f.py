"""Lossless replay of selected counters, anonymous keys and relative anchors."""
import re,json,sys
from pathlib import Path
from collections import defaultdict
from read6f import FIELDS,HEADER,analyze
from lab6e import SCHEMA,HZ,check
schema={**SCHEMA,'stackstat':'t rejected','readwait':' '.join(FIELDS)}
tags=list(schema)
def project(raw,include_partial=False):
    report=analyze(raw)
    groups=defaultdict(dict)
    for line in raw.rpartition(b'\n')[0].splitlines():
        m=re.match(HEADER,line)
        key,num=m.groups()
        event,rest=line[m.end():].split(b' ',1)
        fields={a.decode():int(b) for a,b in re.findall(rb'(\w+)=(\d+)',rest)}
        name=event.decode()
        if name=='sample' and 'slot' in fields:name='memory'

        groups[key][int(num)]=(name,fields)
    data=[]
    for g,r in zip(groups.values(),report['boots'],strict=True):
        if not include_partial and not r['closed']:continue
        rows=[]
        origin=None
        ids={}
        for i in sorted(g):
            name,d=g[i]
            if name=='fence':
                check(d['kind'] in (3,4) and d['exit']==1 and d['id'] not in ids and r['closed'],'unknown exception')
                ids[d['id']]=len(ids)+1
                # Recreate the classification only. Never store identifiers or fence values.
                d=dict(id=len(ids),client=0,group=0,queue=0,target=2,poll=1,
                       reply=1+int(d['kind']==4),state=1,kind=d['kind'],exit=1)
            if name=='fencetime':
                delta=d['startus']-1
                d=dict(id=ids[d['id']],startus=1,budgetus=d['budgetus'],
                       pollus=d['pollus']-delta,replyus=d['replyus']-delta)
            if name=='anchor':
                if origin is None:origin=(d['first'],d['upns'])
                for k in ('first','raw0','raw1'):d[k]+=2*HZ-origin[0]
                d['upns']+=3*10**9-origin[1]
            rows.append([tags.index(name)]+[d[k] for k in schema[name].split()])
        data.append(rows)
        check(analyze(render([rows]))['boots']==[r],'projection mismatch')
    return data

def render(data):
    lines=[]
    for key,rows in enumerate(data,1):
        for i,(tag,*values) in enumerate(rows,1):
            check(type(tag)==int and 0<=tag<len(tags) and all(type(x)==int and 0<=x<2**64 for x in values),'shape')
            name=tags[tag]
            if name=='fence':
                check(1<=values[0]<=4 and values[1:] in ([0,0,0,2,1,1,1,3,1],[0,0,0,2,1,2,1,4,1]),'fence template')
            if name=='fencetime':
                check(1<=values[0]<=4 and values[1]==1,'relative time')
            payload=' '.join(f'{k}={v}' for k,v in zip(schema[name].split(),values,strict=True))
            event='sample' if name=='memory' else name
            lines.append(f'[VIOLIN_S6C_RUN] run={key:016x} seq={i} event={event} {payload}\n'.encode())
    return b''.join(lines)

def regression(data):
    from stream6f import Feed
    check(data and project(render(data),True)==data,'round trip')
    closed=project(render(data))
    check(len(closed)==sum(b['closed'] for b in analyze(render(data))['boots']),'incomplete selected')
    count=0
    for g in data:
        raw=render([g])
        lines=raw.splitlines(keepends=True)
        check(analyze(raw+raw)==analyze(raw),'duplicate')
        check(not analyze(raw[:-1])['boots'][0]['closed'],'torn end')
        broken=[raw.replace(b'hz=38400000',b'hz=24000000',1)]
        for i,line in enumerate(lines[:-1]):
            broken.append(b''.join(lines[:i]+lines[i+1:]))
            if b'event=readwait ' in line:
                for payload in [b' timeout=0',b' writer=4294967296']:
                    broken.append(raw.replace(line,line[:-1]+payload+b'\n'))
        for bad in broken:
            try:Feed().update(bad)
            except ValueError:pass
            else:raise AssertionError('incremental accepted invalid stream')
            try:analyze(bad)
            except ValueError:count+=1
            else:raise AssertionError('invalid input accepted')
    print('REPLAY_PASS',len(closed),'closed',len(data)-len(closed),'incomplete',sum(map(len,data)),'packets',count,'faults')
if __name__=='__main__':
    if len(sys.argv)==1:
        from read6f import synthetic
        data=project(b''.join(synthetic()),True)
        regression(data)
        raise SystemExit
    raw=Path(sys.argv[1]).read_bytes()
    data=project(raw)
    regression(data)
    if len(sys.argv)==3:
        p=Path(sys.argv[2])
        p.write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='ascii')
        check(json.loads(p.read_bytes())==data,'readback')
