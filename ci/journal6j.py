"""Host preview adapter for ordered 6J rows. Use host6h for the underlying record checks."""
from lab6e import check
HZ=38400000
BINS='u120 u500 u1s over1 rev'.split()
def feasible(n,us,v):
    a,b,c,d,e=v
    return min(v)>=0 and not e and sum(v)==n and 120001*b+500001*c+1000001*d<=us and (d>0 or us<=120000*a+500000*b+1000000*c)
def extract(rows):
    clean=[]
    buckets=[]
    last=(0,0,[0]*5,True)
    ident=None
    times=[]
    terminal={}
    anchors=[]
    review=False
    prev=-1
    pending=None
    run=None
    for index,line in enumerate(rows,1):
        parts=line.split()
        pairs=[x.decode('ascii').split('=',1) for x in parts[1:]]
        f=dict(pairs)
        check(len(f)==len(pairs) and len(line)<415 and b' '.join(parts)==line,'malformed')
        if run is None:run=f['run']
        check(f['run']==run and int(run,16)>0 and f['seq']==str(index) and index<=128,'sequence')
        typ=f['event']
        check(typ!='end' or index==len(rows),'trailing')
        n={k:int(v) for k,v in pairs if k not in ('run','event')}
        check(all(str(q)==f[k] and 0<=q<2**64 for k,q in n.items()),'number')
        if typ in ('anchor','stackstat','readwait','writerdiag','timediag','usb','sync','end'):
            terminal[typ]=n
        if typ in ('end','anchor'):
            triple=tuple(n[k] for k in ('first','start','tick'))
            if ident is None:ident=triple
            frame,start,epoch=triple
            check(triple==ident and frame>0 and start==frame+28*HZ and 0<=frame-epoch<=22*HZ,'origin')
            if typ=='anchor':
                age=(n['raw1']-epoch)//HZ
                check(n['phase']==len(anchors) and n['raw0']>=epoch+prev*HZ and n['raw1']<=epoch+135*HZ,'order')
                anchors.append(age)
                n['first']=start
            else:
                check(len(anchors)==6 and len(times)>=2 and all(t>=anchors[-1] for t in times),'terminal')
                a,b,c,d,e,f,g,z=[terminal[k] for k in ('anchor','stackstat','readwait','writerdiag','timediag','usb','sync','end')]
                check(a['seq']<b['seq']==c['seq']-1==d['seq']-2==e['seq']-3 and e['seq']<f['seq']==g['seq']-1==z['seq']-2,'order')
                check(anchors[-1]<=b['t']==c['t']==d['t']<=e['t']<=f['t']==g['t']<2**32,'close time')
            line=parts[0]+b' '+b' '.join((k+'='+str(n.get(k,v))).encode() for k,v in pairs if k not in ('start','tick') and (typ=='anchor' or k!='first'))
        if 't' in n:
            check(n['t']>=prev,'backwards')
            prev=n['t']
        if typ=='stackstat':
            cells=[n[k] for k in BINS]
            check(max(cells)<2**32 and [k for k,v in pairs][-5:]==BINS,'buckets')
            line=line.split(b' u120=')[0]
            check(pending is None,"overlap")
            pending=(n['t'],cells)
        if typ=='writerdiag':
            check(pending and pending[0]==n['t'],'pair')
            cells=pending[1]
            count=n['ended']+n['aborted']
            total=n['tailus']
            delta=[x-y for x,y in zip(cells,last[2])]
            ok=feasible(count,total,cells)
            valid=last[3] and ok and feasible(count-last[0],total-last[1],delta)
            buckets.append([n['t'],delta[:4] if valid else None])
            review |= not valid
            last=count,total,cells,ok
            pending=None
            if n['t']>=85:times.append(n['t'])
        if typ=='timediag' and n['phase']==1:times.append(n['t'])
        clean.append(line)
    return clean,dict(schema='6j',histogram=buckets,bucket_review=review,anchor_count=len(anchors))
