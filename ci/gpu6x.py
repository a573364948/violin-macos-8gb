"""Read numbered VIOLIN journal rows only. No device calls. No hardware provenance inference."""
import re,json,sys,hashlib
from pathlib import Path
TAG=b'[VIOLIN_S6C_RUN]'
HEADER=re.compile(rb'\[VIOLIN_S6C_RUN\] run=([a-f0-9]{16}) seq=([1-9][0-9]{0,2}) event=([a-z][a-z0-9]*)(?: (.*))?')
FIELDS='gv gp gs gl gr gn gi gprep genc gcb gwall gexec gvis gcheck gsrc gdst gbad gfirst'.split()
PHASES=[(0,0),(1,1),(2,2),(8,2),(1,1),(1,1),(1,2),(1,2),(1,1),(0,0)]
STATUS=['claim','valid','finished','init','start','quarantine','completion_or_read','pixel','client','budget']
N=3200*2136
def req(x,label):
    if not x:raise ValueError(label)
def valid(v):
    if len(v)!=18 or any(type(x)!=int or not 0<=x<2**32 for x in v):return False
    version,p,s,l,r,n,i,prep,enc,cb,wall,ex,vis,check,src,dst,bad,first=v
    if version!=1 or p>9 or s>9 or (l,r)!=PHASES[p]:return False
    if p in (0,9):return s==(2 if p else 0) and not any(v[5:])
    if s not in (1,7):return s>=3 and (s!=3 or p==1) and not any(v[5:])
    if n!=p or i or not 0<cb<=2000000 or not 0<wall<=cb+2 or not check:return False
    if s==1:return not any(v[14:])
    return 1<=bad<=N and max(src,dst)<=bad<=src+dst and 1<=first<=N+1-bad
def values(body):
    kv=body.split(b' ')
    req(len(kv)==18,'gpu6x field count')
    v=[]
    for name,item in zip(FIELDS,kv):
        k,_,number=item.partition(b'=')
        req(k==name.encode() and re.fullmatch(rb'0|[1-9][0-9]{0,9}',number),'gpu6x encoding')
        v.append(int(number))
    req(valid(v),'gpu6x semantics')
    return v
def report(rows):
    base=dict(phase_count=len(rows),hardware_proven=False,physical_scanout_confirmed=False)
    if not rows:return dict(base,state='absent')
    for k,v in enumerate(rows):
        req(k==v[1] and valid(v),'phase order or invalid row')
        if v[2]>=2:req(k==len(rows)-1,'data after terminal')
    p,s=rows[-1][1:3]
    samples=[dict(zip(FIELDS,v)) for v in rows if v[2] in (1,7)]
    if s>=3:
        out=dict(base,state='failed',at=p,reason=STATUS[s],samples=samples)
        if s==7:
            src,dst,bad,first=rows[-1][14:]
            out.update(first_xy=[(first-1)%3200,(first-1)//3200],source_only=bad-dst,
                       output_only=bad-src,both=src+dst-bad)
        return out
    if p!=9:return dict(base,state='partial',next_phase=p+1,samples=samples)
    times={}
    for k in FIELDS[7:14]:
        a,b,c,d=[v[k] for v in samples[4:]]
        times[k]=dict(dual_us=(a+d)/2,post_us=(b+c)/2,post_minus_dual_us=(b+c-a-d)/2)
    return dict(base,state='offscreen_rows_complete',samples=samples,comparison=times,
                callback_deltas_us=[samples[5]['gcb']-samples[4]['gcb'],samples[6]['gcb']-samples[7]['gcb']])
def decode(raw):
    req(raw.endswith((b'\n',b'\r')) or not raw,'truncated last line')
    runs={};active=None
    for row in re.split(rb'[\r\n]+',raw):
        if not row:continue
        if not row.startswith(TAG):
            req(b'gpu6x' not in row and TAG not in row,'damaged prefix')
            continue
        m=HEADER.fullmatch(row)
        req(m and len(row)<=414,'journal format')
        run,seq,event,body=m.groups()
        req(int(run,16)>0 and int(seq)<=224,'journal bounds')
        seq=int(seq)
        if run not in runs:
            active=run
            runs[run]=dict(seen={},gpu=[],duplicates=0,end=None)
        g=runs[run]
        if seq in g['seen']:
            req(g['seen'][seq]==row,'conflicting retransmission')
            g['duplicates']+=1
            continue
        req(run==active and not g['end'],'mixed run or closed journal')
        req(not g['seen'] or seq>max(g['seen']),'journal order')
        g['seen'][seq]=row
        if event==b'gpu6x':
            req(body,'missing body')
            g['gpu'].append(values(body))
        else:
            req(not any(t.partition(b'=')[0] in {k.encode() for k in FIELDS} for t in (body or b'').split()),'misplaced field')
            if event==b'end':
                tokens=(body or b'').split()
                end=dict(t.split(b'=',1) for t in tokens)
                req(len(tokens)==len(end),'duplicate end fields')
                g['end']=all(end.get(k)==b'0' for k in (b'drops',b'cancelled',b'reason',b'untracked'))
                req(g['end'],'unclean journal end')
    reports=[]
    for g in runs.values():
        seqs=list(g['seen'])
        item=report(g['gpu'])
        if g['gpu']:
            req(seqs==list(range(seqs[0],seqs[-1]+1)),'sequence gap')
        start_ok=seqs[0]==1 and HEADER.fullmatch(g['seen'][seqs[0]]).group(3)==b'start'
        item.update(duplicates=g['duplicates'],journal_closed=bool(g['end']),
                    journal_starts_at_one=start_ok)
        if 'comparison' in item and not (start_ok and g['end']):
            item.pop('comparison')
            item.pop('callback_deltas_us')
            item['state']='incomplete_journal'
        reports.append(item)
    return dict(sha256=hashlib.sha256(raw).hexdigest(),runs=reports)
if __name__=='__main__':
    result=decode(Path(sys.argv[1]).read_bytes())
    print(json.dumps(result,indent=2))
    sys.exit(0 if result['runs'] and all(r['state']=='offscreen_rows_complete' and r['journal_closed'] and r['journal_starts_at_one'] for r in result['runs']) else 2)
