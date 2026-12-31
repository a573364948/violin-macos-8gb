"""Host-only deadline model. Scale every successful job uniformly, preserving
the measured job mix. This does not model physical frame presentation."""
from dataclasses import dataclass

HZ=38400000
EDGES=(640000,1280000,1536000,1600000,1920000,2560000)

def require(test):
    if not test:raise ValueError('invalid timing summary')

@dataclass(frozen=True)
class Distribution:
    count:int
    peak:int
    slack:int
    headroom:int
    bins:tuple

    def misses(self,t):
        """Exact integer extrema for strict duration > t in any one query."""
        require(type(t)==int and t>=0)
        if t>=self.peak:return (0,0)
        low=high=1  # one reserved maximum
        for a,b,n in self.bins:
            if t<a:
                low+=n
                high+=n
            elif t<b:
                low+=max(0,n-self.headroom//(b-t))
                high+=min(n,self.slack//(t+1-a))
        return low,high

def distribution(n,total,peak,edges,counts):
    require(len(edges)==len(counts) and all(type(x)==int and x>=0
            for x in (n,total,peak,*edges,*counts)) and n>0 and peak>0)
    left=lo=hi=0
    prev=n
    bins=[]
    for bound,after in zip((*edges,max(peak,edges[-1]+1) if edges else peak),(*counts,0)):
        require(bound>=left and after<=prev and (after>0)==(peak>bound))
        number=prev-after-int(left<=peak<=bound)
        require(number>=0)
        right=min(peak,bound)
        if number:
            require(left<=right)
            bins.append((left,right,number))
            lo+=left*number
            hi+=right*number
        prev=after
        left=bound+1
    require(lo<=total-peak<=hi)
    return Distribution(n,peak,total-peak-lo,hi-total+peak,tuple(bins))

def decode(windows,words=None):
    """After the primary decoder. Never promote sync or visibility status."""
    require(len(windows)==4 and (words is None or len(words)==4))
    spill=0
    result=[]
    for i,w in enumerate(windows):
        for key in ('workers','slot','ok','failed','jobs','total','longest','over60','over30','hz'):
            require(type(w.get(key))==int)
        require(w['slot']==i and w['workers']==(4,2,2,4)[i] and w['hz']==HZ)
        require(3<=w['ok']==w['jobs']<2**32 and not w['failed'] and not w.get('issues'))
        total,peak=w['total'],w['longest']
        require(0<peak<=5*HZ and spill+total-peak<20*HZ)
        spill=max(0,spill+total-20*HZ)
        counts=(w['over60'],w['over30'])
        if words is not None:
            code=words[i]
            require(type(code)==int and 10**12<=code<2*10**12)
            counts+=tuple(code//10**k%1000 for k in (9,6,3,0))
        edges=EDGES[:len(counts)]
        require(all(v<=1+(20*HZ-1)//(e+1) for v,e in zip(counts,edges)))
        result.append(distribution(w['ok'],total,peak,edges,counts))
    return tuple(result)

def search(group,fps,allowed):
    """Smallest speed in steps of 0.001x for best and worst matching data."""
    require(group and type(fps)==int and 1<=fps<=240 and type(allowed)==int and allowed>=0)
    result=[]
    for index in (0,1):
        lo=999
        hi=max(1000,(max(d.peak for d in group)*fps*1000+HZ-1)//HZ)
        while hi-lo>1:
            mid=(hi+lo)//2
            threshold=HZ*mid//(fps*1000)
            if sum(d.misses(threshold)[index] for d in group)<=allowed:hi=mid
            else:lo=mid
        result.append(hi)
    return tuple(result)

def summarize(groups):
    results=[]
    for workers,slots in ((2,(1,2)),(4,(0,3))):
        group=[g[i] for g in groups for i in slots]
        n=sum(d.count for d in group)
        results.append(dict(workers=workers,jobs=n,max_misses=n//20,
            grid=[[fps,*search(group,fps,n//20)] for fps in (24,30,60)]))
    return results

def archived():
    from archive6j import render,decode as parse
    from pathlib import Path
    import json
    data=json.loads(Path(__file__).with_name('archive6j.json').read_bytes())
    return [[parse(l) for l in render(b).splitlines() if b' event=window ' in l]
            for b,m in zip(data['boots'],data['motion'],strict=True) if m]

def report():
    rows=archived()
    assert len(rows)==2
    real=[decode(w) for w in rows]
    for workers,slots in ((2,(1,2)),(4,(0,3))):
        group=[g[i] for g in real for i in slots]
        n=sum(d.count for d in group)
        print('BUDGET6K_6J_ONLY',workers,n,'per_mille',[(fps,search(group,fps,n//20)) for fps in (24,30,60)])
if __name__=='__main__':report()
