"""Bounds on write registrations, never on frames."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from lab6e import check


def bounds(d):
    n=d['againexpired']
    if not n:
        return [0,0]
    return [1,min(n,d['wt'],d['same']-n)]


def repeat(d):
    counts=bounds(d)
    return dict(t=d['t'],again=d['again'],expired=d['againexpired'],writes=counts)


def test(path=None):
    rows=[]
    groups=defaultdict(set)
    for n in range(1,6):
        for mask in range(4**n):
            calls=[(mask>>(2*j))&3 for j in range(n)]
            distinct=sum(c>0 for c in calls)
            k=sum(calls)
            v=[n,k,n,k,n+k,0,0,0,k,k,n,0,k*120000]
            rows.append([n,mask,distinct,*v])
            groups[tuple(v)].add(distinct)
            lo,hi=bounds(dict(againexpired=k,wt=n,same=n+k))
            check(lo<=distinct<=hi,'bound')
    blob=json.dumps(rows,separators=(',',':')).encode()
    if path:check(blob==Path(path).read_bytes(),'fragment mismatch')
    check(sha256(blob).hexdigest()=='fad6638438ee27d3f8cb88cb20b1748943f0b772454f3755c0ed8bcb05c3077a','digest')
    ambiguous=sum(len(v)>1 for v in groups.values())
    check((len(rows),len(groups),ambiguous)==(1364,50,26),'ambiguity')
    print('REPEAT_PASS',len(rows),'schedules',len(groups),'summaries',ambiguous,'ambiguous')


if __name__=='__main__':test(*sys.argv[1:])
