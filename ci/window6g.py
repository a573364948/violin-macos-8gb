"""Independent full and incremental replay of anonymous relative WindowServer events."""
from pathlib import Path
import hashlib,json,bisect,statistics,time
from lab6e import check

class State:
    def __init__(self):
        self.stack={}
        self.times=[]
        self.opens=self.malformed=self.errors=self.sessions=0
        self.long=self.extreme=0
    def add(self,row):
        t,kind,k=row
        if kind==0:
            self.sessions+=1
            self.stack.clear()
        elif kind==1:
            self.stack.setdefault(k,[]).append(t)
            self.opens+=1
        elif kind==2:
            group=self.stack.get(k)
            if not group:self.malformed+=1;return
            self.opens-=1
            start=group.pop()
            if group:group[-1]=None
            if group or start is None or start>t:self.malformed+=1;return
            v=t-start
            bisect.insort(self.times,v)
            self.long+=v>=100
            self.extreme+=v>=1000
        elif kind==3:self.errors+=1
        else:raise ValueError('unknown event')
    def result(self):
        a=self.times
        n=len(a)
        return (self.sessions,n,self.opens,self.malformed,self.errors,self.long,self.extreme,
                a[n//2] if n%2 else (a[n//2-1]+a[n//2])/2 if n else None,a[(95*n-1)//100] if n else None,a[-1] if n else None)

def sweep(events):
    state=State()
    out=[]
    for event in events:
        state.add(event)
        out.append(state.result())
    return out

def oracle(events):
    # Recompute each prefix independently. Decode groups of overlapping waits as ambiguous.
    out=[]
    for stop in range(1,len(events)+1):
        pending={}
        sessions=errors=malformed=opens=0
        times=[]
        for t,kind,k in events[:stop]:
            if kind==0:
                pending={}
                sessions+=1
            elif kind==3:errors+=1
            elif kind==1:
                count=pending.get(k,(0,None))[0]
                pending[k]=(count+1,None if count else t)
                opens+=1
            elif k in pending:
                opens-=1
                count,start=pending[k]
                if count==1:del pending[k]
                else:pending[k]=(count-1,None)
                if start is None or t<start:malformed+=1
                else:times.append(t-start)
            else:malformed+=1
        n=len(times)
        times.sort()
        out.append((sessions,n,opens,malformed,errors,sum(x>=100 for x in times),sum(x>=1000 for x in times),
                    statistics.median(times) if n else None,times[(95*n-1)//100] if n else None,max(times,default=None)))
    return out


def fixture():
    data=json.loads(Path(__file__).with_name('window6g.json').read_bytes())
    check(list(data)==['6'+x for x in 'abcdefg'],'stages')
    for stage,events in data.items():
        check(events[0]==[0,0,0],'session')
        for t,kind,key in events:
            check(all(type(n)==int for n in (t,kind,key)) and 0<=t<=120000 and
                  0<=kind<=3 and key==int(kind in (1,2)) and (kind or not t),'event schema')
    return data

def validate(data):
    start=time.perf_counter()
    full={k:oracle(v) for k,v in data.items()}
    middle=time.perf_counter()
    stream={k:sweep(v) for k,v in data.items()}
    end=time.perf_counter()
    check(stream==full,'prefix mismatch')
    raw=json.dumps(stream,separators=(',',':'),sort_keys=True).encode()
    check(hashlib.sha256(raw).hexdigest()=='3fa3d77390856ae7208085196627f6d6d6f85fc71bb9201a4176500b076c513d','local reference')
    check(sum(map(len,stream.values()))==10096,'event count')
    check([sum(s[-1][i] for s in stream.values()) for i in (0,1,2,3,5)]==[50,5019,3,0,439],'history')
    check(stream['6g'][-1]==(7,685,0,0,1,55,1,3,177,1689),'6G')
    return middle-start,end-middle

def faults():
    bad=[[0,0,0],[1,1,1],[2,1,1],[3,2,1],[4,2,1],[5,2,1],[6,1,2],
         [0,0,0],[8,2,2],[8,1,1],[7,2,1],[10,3,0]]
    check(sweep(bad)==oracle(bad) and sweep(bad)[-1][:5]==(2,0,1,5,1),'ambiguous pairs')
    for t in (0,99,100,999,1000):
        trial=[[0,0,0],[3,1,1],[3,1,2],[3+t,2,1],[3+t,2,2]]
        res=sweep(trial)
        check(res==oracle(trial) and res[-1][5:]==(2*int(t>=100),2*int(t>=1000),t,t,t),'threshold')

if __name__=='__main__':
    faults()
    slow,fast=validate(fixture())
    print('WS6G_PASS 10096 prefixes 5019 pairs 50 sessions 3 open 439 >=100ms',
          'numeric replay only',round(slow,6),round(fast,6),round(slow/fast,2),'x')
