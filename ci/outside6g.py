"""Local preview of the experimental six-field outside-wait extension."""
import re
from preview6f import report as legacy
from read6f import HEADER
from lab6e import check
from writer6f import parse

FIELDS='x2 to2 sw2 tr2 no2 us2'.split()
EXT=re.compile(rb'(.+) x2=(\d+) to2=(\d+) sw2=(\d+) tr2=(\d+) no2=(\d+) us2=(\d+)')

NOTICE='badthread baddest badend armed2 done2 intm2 stop2 take2 miss2 skip2'.split()
def decode(lines):
    extended=any(b' badthread=' in l for l in lines)
    notices=[]
    samples=[]
    clean=[]
    for line in lines:
        if extended and b' event=stackstat ' in line:
            line,sep,extras=line.partition(b' badthread=')
            check(sep,'missing notice')
            raw=b'badthread='+extras
            values={k.decode():int(v) for k,v in re.findall(rb'(\w+)=(\d+)',raw)}
            check(list(values)==NOTICE and max(values.values())<2**32 and
                  raw==b' '.join(f'{k}={v}'.encode() for k,v in values.items()),'notice schema')
            if notices:check(all(values[k]>=notices[-1][k] for k in NOTICE),'notice regression')
            rejected=int(line.split(b' rejected=')[1])
            notices.append(dict(values,stable=sum(values[k] for k in NOTICE[:3])==rejected))
        if b' event=writerdiag ' in line:
            header,payload=line.split(b' event=',1)
            m=EXT.fullmatch(payload)
            check(m,'mixed or malformed writer version')
            d=parse(m[1])
            v=dict(zip(FIELDS,map(int,m.groups()[1:]),strict=True))
            check(all(str(x).encode()==value and x<2**(64 if key=='us2' else 32)
                      for (key,x),value in zip(v.items(),m.groups()[1:])),'width')
            if samples:check(all(v[k]>=samples[-1][k] for k in FIELDS),'regression')
            # Separate loads can include in-flight updates. Flag for review rather
            # than inferring copy success, cancellation, or per-call wait times.
            warn=(v['to2']+v['sw2']>v['x2'] or v['x2']>d['wt'] or
                  v['no2']>v['tr2'] or v['tr2']>(2 if extended else 1)*v['x2'] or v['tr2']-v['x2']>v['no2'] or (not v['x2'] and v['us2']>0))
            if extended:
                n=notices[len(samples)]
                warn=warn or not (n['armed2']<=min(v['x2'],v['no2']) and
                    n['done2']+n['stop2']<=n['armed2'] and
                    n['take2']+n['miss2']<=n['intm2']<=n['done2'] and
                    n['take2']+n['miss2']+n['skip2']<=n['armed2'] and v['tr2']<=v['x2']+n['take2'])
            samples.append(dict(t=d['t'],**v,review=warn))
            line=header+b' event='+m[1]
        clean.append(line)
    result=legacy(b'\n'.join(clean)+b'\n')
    check(len(result['groups'])==1 and not result['unassigned'],'group')
    item=result['groups'][0]
    check(not item.get('invalid') and (not item['closed'] or item['profile']=='timed'),'missing timed stream')
    if extended:
        check(len(notices)==len(samples) or (not item['closed'] and len(notices)==len(samples)+1),'notice placement')
        item['notices']=notices
    item['outside']=samples
    item['outside_review']=any(x['review'] for x in samples)
    if item['outside_review']:
        for sample in item.get('timing',[]):
            for name in list(sample):
                if name.endswith('_ms'):del sample[name]
    return item

def report(raw):
    result=legacy(raw)
    if b' x2=' not in raw and b' badthread=' not in raw:return result
    groups={}
    body=raw.rpartition(b'\n')[0]
    for line in body.split(b'\n'):
        line=line.removesuffix(b'\r')
        m=re.match(HEADER,line)
        if m:groups.setdefault(m[1],[]).append(line)
    check(len(groups)==len(result['groups']),'group count')
    for idx,lines in enumerate(groups.values()):
        if not any(b' badthread=' in l or (b' event=writerdiag ' in l and b' x2=' in l) for l in lines):continue
        try:
            rows={}
            for line in lines:
                key,seq=re.match(HEADER,line).groups()
                check(len(line)+1<416 and len(seq)<=3 and int(key,16) and 1<=int(seq)<=128,'capacity')
                check(rows.setdefault(int(seq),line)==line,'conflict')
            check(len(rows)==max(rows),'sequence')
            item=decode([rows[i] for i in sorted(rows)])
            result['groups'][idx]=dict(item,group=idx+1)
        except (ValueError,KeyError,IndexError):
            result['groups'][idx]=dict(group=idx+1,invalid=True,closed=False)
    result['uncertain']=bool(result['unassigned'] or any(any(g.get(k) for k in
        ('invalid','writer_review','timing_review','outside_review')) for g in result['groups']))
    return result
