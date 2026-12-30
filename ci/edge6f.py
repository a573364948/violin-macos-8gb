"""Boundary-only simulation. No GUI or trajectory. All times in integer ms."""
from lab6e import check
from motion6e import HISTORY

# Floor of the first anchor's lag in ms, in the same order as HISTORY.
LAGS=(196,42,66,16,209,187,5)
PHASES=(0,1,3,7,11,15,19,23)
COSTS=(5,20,50,80,120,180)
GUARDS=(0,50,100,150,200)


def trial(lag,phase,limit,guard):
    state=phase+limit*101+4711

    def delay(bound):
        nonlocal state
        state=(state*1664525+1013904223)&0xffffffff
        return state%(bound+1)

    now=lag+phase+100
    cross=0
    missed=0
    for edge in (5000,25000,45000,65000,85000,90000):
        home=False
        while now<edge:
            if edge-now>guard:
                start=now
                now+=delay(limit)
                if now>=edge:
                    cross+=1
                elif edge-start<=250:
                    home=True
            now+=25+delay(10)
        if 5000<edge<90000 and not home:
            missed+=1
    return cross,missed


def run():
    check(all(0<=a-f-l<=2 for (f,a),l in zip(HISTORY,LAGS,strict=True)),'historical anchor lag')
    results={}
    for guard in GUARDS:
        counts=[]
        for cost in COSTS:
            items=[trial(l,p,cost,guard) for l in LAGS for p in PHASES]
            counts.append([sum(x>0 for x,y in items),sum(y>0 for x,y in items)])
        results[guard]=counts
    # Cross-check the separate offline JS harness, including the interrupted boot's initial anchor only.
    check([x for x,y in results[0]]==[20,47,54,56,56,56],'baseline crossings')
    check([x for x,y in results[100]]==[0,0,0,0,7,33],'guard crossings')
    check(all(not x and not y for x,y in results[100][:4]),'missed home interval')
    check(results[200][2][1]>0,'excess guard control')
    print('BOUNDARY_PASS',len(GUARDS)*len(COSTS)*len(PHASES)*len(LAGS),
          'scenarios, [crossed, no home observation]',results)
    return results


if __name__=='__main__':
    run()
