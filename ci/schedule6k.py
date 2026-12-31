"""Synthetic timelines preserving selected 6J totals. No device or driver access.
Unit: 10us. All release constraints are model assumptions."""
import json,random,statistics
from pathlib import Path
import budget6k as b
here=Path(__file__).resolve().parent

def run(hz,count,durations,guard=True,drain=1,extra=0,phase=0,serial=False,ordered=False):
    boundary=lambda i:(i*100000+hz-1)//hz
    now=phase
    release=[0]*count
    freed=prev=wait=early=0
    latency=[]
    ideal=[]
    starts=[]
    submits=[]
    for i,(work,copy) in enumerate(durations):
        assert work>=0 and copy>=0 and count>=2
        target=(i+1)%count
        start=now
        write=now+work
        if write<release[target]:
            if guard:
                wait+=release[target]-write
                write=release[target]
            else:early+=1
        submit=max(write+copy,freed if ordered else prev)
        tick=submit*hz//100000+1+extra
        latch=boundary(tick)
        release[i%count]=boundary(tick+drain)
        freed=release[i%count]
        prev=latch
        now=release[i%count] if serial else submit
        ideal.append(tick*100000-start*hz)
        latency.append(latch-start)
        starts.append(start)
        submits.append(submit)
    return dict(early=early,wait=wait,end=max(now,prev)-phase,drained=max(release)-phase,
                latency=latency,submits=submits,starts=starts,ideal=ideal)

def construct(w,strategy,seed):
    # Populate every 6J bin; preserve exact total, peak, both counters and present sum.
    d=b.distribution(w['ok'],w['total'],w['longest'],b.EDGES[:2],[w['over60'],w['over30']])
    cells=[(a,z) for a,z,n in d.bins for _ in range(n)]
    random.Random(seed).shuffle(cells)
    ticks=[a for a,z in cells]
    rest=d.slack
    while rest:
        live=[i for i,(a,z) in enumerate(cells) if ticks[i]<z]
        assert live
        share=rest if strategy=='packed' else max(1,rest//len(live))
        for i in live:
            delta=min(cells[i][1]-ticks[i],share,rest)
            ticks[i]+=delta
            rest-=delta
            if not rest:break
    random.Random(seed+1).shuffle(ticks)
    ticks.append(d.peak)
    assert sum(ticks)==w['total'] and max(ticks)==w['longest']
    assert [sum(t>v for t in ticks) for v in b.EDGES[:2]]==[w['over60'],w['over30']]
    assert sum(ticks[:-1])<20*b.HZ
    frames=[]
    total=prev=0
    for t in ticks:
        total+=t
        share=total*w['present']//w['total']
        frames.append((t-(share-prev),share-prev))
        prev=share
    assert prev==w['present'] and min(min(p) for p in frames)>=0
    return frames

def grid():
    rows=[ws[i] for ws in b.archived() for i in (0,3)]
    result=[]
    for style in ('packed','balanced'):
        workloads=[construct(w,style,i+21) for i,w in enumerate(rows)]
        for hz in (60,120,144):
            for speed in (1000,1500,2000):
                for name,n,serial in [('sync2',2,True),('stage2',2,False),('stage3',3,False),('stage4',4,False)]:
                    elapsed=busy=wait=0
                    latency=[]
                    ideal=[]
                    for frames in workloads:
                        # Only upstream preparation speeds up, copy time is unchanged.
                        tasks=[((prep*1000+384*speed-1)//(384*speed),(copy+383)//384) for prep,copy in frames]
                        out=run(hz,n,tasks,serial=serial)
                        assert out['early']==0
                        elapsed+=out['drained']
                        busy+=sum(x+y for x,y in tasks)
                        latency+=out['latency']
                        ideal+=out['ideal']
                        assert all(0<=v*hz-i<hz for v,i in zip(out['latency'],out['ideal'],strict=True))
                        wait+=out['wait']
                    result.append(dict(style=style,hz=hz,speed=speed,mode=name,jobs=len(latency),
                        service_ms=elapsed/100,work_ms=busy/100,blocked_ms=wait/100,
                        mean_ms=statistics.mean(latency)/100,p95_ms=sorted(latency)[(len(latency)*95-1)//100]/100,
                        ideal_late=sum(v*30>100000*hz for v in ideal),
                        late=sum(v*30>100000 for v in latency)))
    return result

def stress():
    rows=[]
    for drain in (1,2):
        for n in (2,3,4):
            for prep in (0,300,900):
                tasks=[(prep,100)]*32
                raw=run(120,n,tasks,False,drain)
                safe=run(120,n,tasks,True,drain)
                assert safe['early']==0
                rows.append([drain,n,prep,raw['early'],safe['wait']])
    return rows
from itertools import product
def reference(hz,n,tasks,drain,extra,phase,serial,ordered=False):
    time=phase
    active=0
    pending=None
    retired={}
    marks=[]
    edge=time*hz//100000
    wait=0
    def advance(stop):
        nonlocal time,active,edge,pending
        while (edge+1)*100000<=stop*hz:
            edge+=1
            for key in list(retired):
                if retired[key]==edge:del retired[key]
            if pending and pending[0]==edge:
                retired[active]=edge+drain
                active=pending[1]
                pending=None
                marks.append((edge*100000+hz-1)//hz)
        time=stop
    def step():
        advance(((edge+1)*100000+hz-1)//hz)
    starts=[]
    for i,(work,copy) in enumerate(tasks):
        dest=(i+1)%n
        starts.append(time)
        advance(time+work)
        a=time
        while dest==active or dest in retired:step()
        wait+=time-a
        assert not pending or dest!=pending[1]
        advance(time+copy)
        while pending or (ordered and retired):step()
        assert dest!=active and dest not in retired
        pending=(edge+1+extra,dest)
        if serial:
            while pending or retired:step()
    while pending or retired:step()
    return [l-s for l,s in zip(marks,starts,strict=True)],time-phase,wait

def test():
    count=0
    for hz,n,drain,skip,phase,serial in product((60,90,120,144),(2,3,4),(1,2),(0,1),(0,1,833,834,1666),(True,False)):
        if serial and n!=2:continue
        for work in (0,1,800,833,834,1667,4137):
            tasks=[(work,1),(work,100),(work+1,50),(work,0)]*3
            for ordered in (True,False):
                a=run(hz,n,tasks,True,drain,skip,phase,serial,ordered=ordered)
                ref=reference(hz,n,tasks,drain,skip,phase,serial,ordered)
                assert ref==(a['latency'],a['drained'],a['wait']),(hz,n,drain,skip,phase,serial,work,ref,a)
                count+=1
    assert count==4480
    print('SCHEDULE6K_GUARD_PASS',count)

def raw_orders():
    # Keep the peak last so every reconstructed start stays inside the slot.
    rows=[ws[i] for ws in b.archived() for i in (0,3)]
    for style in ('balanced','packed'):
        workloads=[construct(w,style,i+21) for i,w in enumerate(rows)]
        for order in ('original','small','large','alternate'):
            groups=[]
            for frames in workloads:
                head=frames[:-1]
                if order!='original':
                    head=sorted(head,key=sum,reverse=order=='large')
                if order=='alternate':
                    head=[head[i//2] if i%2==0 else head[-(i//2)-1] for i in range(len(head))]
                assert sorted(head)==sorted(frames[:-1])
                groups.append(head+frames[-1:])
            yield (style,order),groups

def varied(speeds=(1000,1500,2000)):
    for (style,order),groups in raw_orders():
        for speed in speeds:
            yield (style,order,speed),[[((prep*1000+384*speed-1)//(384*speed),(copy+383)//384)
                                           for prep,copy in frames] for frames in groups]

def scenarios():
    # Staged: two outputs plus scratch. Triple: three outputs, with the
    # same work/copy cost. Both wait for release before another submit.
    # Overlap permits a new submit after latch only, for comparison only.
    output=[]
    for key,groups in varied():
        for hz in (60,120,144):
            for mode,n in [('serial',2),('staged',2),('triple',3),('overlap',3)]:
                cases=[run(hz,n,tasks,serial=mode=='serial',ordered=mode!='overlap') for tasks in groups]
                assert all(not x['early'] for x in cases)
                latency=[v for x in cases for v in x['ideal']]
                assert len(latency)==1769
                output.append([*key,hz,mode,sum(x['drained'] for x in cases),
                    sum(v*30>100000*hz for v in latency),sum(x['wait'] for x in cases)])
    return output

def test_all():
    import hashlib
    assert __debug__
    test()
    cases=grid()
    assert len(cases)==72 and all(r['jobs']==1769 and r['ideal_late']<=r['late'] for r in cases)
    assert len(stress())==18
    rows=scenarios()
    assert len(rows)==288
    sig=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()
    assert sig=='f8a512a29f233704ce989d74fbe91568169d072b5a048ef7e01778582b8b7224'
    assert sum(a[5:7]!=z[5:7] for a,z in zip(rows[2::4],rows[3::4]))==42
    print('SCHEDULE6K_MODEL',len(rows),sig)
    return rows
if __name__=='__main__':test_all()
