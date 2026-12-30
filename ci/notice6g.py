"""Replay periodic display ticks in microseconds. Synthetic cases, no device calls."""
from hashlib import sha256
from itertools import product
import sys
from pathlib import Path
from lab6e import check

def rows():
    for stride in (8333,16667,33333):
        for phase,delay,busy,ok in product((1,stride//2,stride),
                (1,559422,900000,950000,966666,980000,990000,999999,1000000,1759091),
                range(3),range(2)):
            eligible=phase+max(0,(delay-phase+stride-1)//stride)*stride+busy*stride
            yield stride,phase,delay,busy,ok,eligible

def run(path=None):
    grid=list(rows())
    expected=[(*r[:5],int(r[4] and r[5]<1000000)) for r in grid]
    digest=sha256(''.join(' '.join(map(str,r))+'\n' for r in expected).encode()).hexdigest()
    if path:
        actual=[tuple(map(int,l.split()[1:])) for l in Path(path).read_text().splitlines() if l.startswith('ROW ')]
        check(actual==expected,'local C++ discrepancy')
        print(digest)
    check(digest=='3ec721661e2693a0edd390cb1d545b19775847b4487fdcc34a0c137dbfddc1ba','compiled reference')
    valid=[r for r in grid if r[4] and r[2]<1000000]
    missed=[r for r in valid if r[5]>=1000000]
    check((len(grid),len(valid),len(missed))==(540,216,72),'coverage')
    check(sum(r[2]==559422 and r[-1] for r in expected)==27,'late success')
    check(not any(r[-1] for r in expected if not r[4]),'abort')
    # Counterfactual only. Keep completion eligibility strictly below 1 s.
    # Search the smallest extra retention covering this grid, not a driver setting.
    candidates=sorted({0}|{r[5]-1000000+1 for r in missed})
    trials=[(v,sum(r[5]>=1000000+v for r in valid)) for v in candidates]
    check(trials[-1][1]==0 and trials[-2][1]>0,'search')
    print('NOTICE6G_PASS',len(grid),'compiled rows, 72 deadline crossings, grace_us / misses',trials)

if __name__=='__main__':run(*sys.argv[1:])
