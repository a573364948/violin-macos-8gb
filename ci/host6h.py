"""Stage 6H host preview and optional experimental callback format."""
import re
from outside6g import report as previous,NOTICE,FIELDS,EXT,HEADER,check
REASONS=NOTICE[:3]
CB='offer6 exit6 enter6 gate6 return6 fail6 veto6'.split()

def callback(t,values):
    offered,exited,entered,gated,returned,failed,denied=values
    good=offered>=exited>=entered>=max(gated,returned,failed)
    status='sample_skew' if not good else 'balanced' if gated==returned==offered else 'unresolved'
    gaps=dict(worker=offered-exited,delivery=exited-entered,ungated_or_pending=entered-gated,
              not_returned=entered-returned) if good else None
    return dict(t=t,status=status,outstanding=gaps,known_failure=failed,denied=denied)

def extended(rows,mode):
    samples=[]
    clean=[]
    prev=None
    for line in rows:
        if b' event=stackstat ' in line:
            stem,sep,extras=line.partition(b' badthread=')
            check(sep,'missing reasons')
            keys=REASONS+['retry6','reject6'] if mode=='6h' else NOTICE+CB
            raw=b'badthread='+extras
            vals=[int(n) for n in re.findall(rb'=(\d+)',raw)]
            check(len(vals)==len(keys) and max(vals)<2**32 and
                  raw==b' '.join(f'{k}={v}'.encode() for k,v in zip(keys,vals)),'counter schema')
            check(prev is None or all(x>=y for x,y in zip(vals,prev)),'counter regression')
            prev=vals
            t,rejected=map(int,re.search(rb' t=(\d+) rejected=(\d+)$',stem).groups())
            check(max(t,rejected)<2**32,'stack width')
            n=dict(t=t,rejected=rejected,stable=sum(vals[:3])==rejected,**dict(zip(keys,vals)))
            if mode=='6h':check(n['reject6']<=n['retry6'],'retry skew')
            samples.append(n)
            line=stem if mode=='6h' else line.split(b' offer6=')[0]
        if b' event=writerdiag ' in line:check(b' x2=' in line,'missing outside')
        clean.append(line)
    item,=previous(b'\n'.join(clean)+b'\n')['groups']
    check(not item.get('invalid'),'base')
    if item['closed']:
        check(len(samples)==len(item.get('outside',[]))==3 and
              all(a['t']==b['t'] for a,b in zip(samples,item['outside'])),'unpaired')
    item['schema']=mode
    item['reasons']=samples
    if mode=='callback':
        item['callbacks']=[callback(n['t'],[n[k] for k in CB]) for n in samples]
    return item

def report(raw,expected=None):
    if expected is None and b' badthread=' not in raw:return previous(raw)
    check(expected in (None,'6h','callback'),'version')
    result=previous(raw)
    groups={}
    for l in raw.rpartition(b'\n')[0].split(b'\n'):
        line=l.removesuffix(b'\r')
        m=re.match(HEADER,line)
        if m:groups.setdefault(m[1],[]).append(line)
    check(len(groups)==len(result['groups']),'group count')
    for i,(key,lines) in enumerate(groups.items()):
        mode=expected
        if not mode:
            if any(b' offer6=' in l for l in lines):mode='callback'
            elif any(b' badthread=' in l for l in lines) and not any(b' armed2=' in l for l in lines):mode='6h'
            else:continue
        try:
            rows={}
            for l in lines:
                seq=re.match(HEADER,l)[2]
                check(len(l)+1<416 and int(key,16) and len(seq)<=3 and 1<=int(seq)<=128,'capacity')
                check(rows.setdefault(int(seq),l)==l,'conflict')
            check(len(rows)==max(rows),'gap')
            g=extended([rows[j] for j in sorted(rows)],mode)
            result['groups'][i]=dict(g,group=i+1)
        except (ValueError,KeyError,IndexError,AttributeError):
            result['groups'][i]=dict(group=i+1,closed=False,invalid=True)
    result['uncertain']=bool(result['unassigned'] or any(any(g.get(k) for k in
        ('invalid','writer_review','timing_review','outside_review')) for g in result['groups']))
    return result
