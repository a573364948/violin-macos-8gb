"""Necessary timing conditions only. No GUI, device or boot control."""
import argparse
import json
import os
from lab6e import HZ, check

# Relative uptime in ms. First frame rounded down, anchor sample rounded up.
# Last row is censored after t=25, usable only for the arrival check.
HISTORY=((31942,32140),(33569,33612),(32756,32823),(32164,32182),
         (32371,32582),(32391,32579),(31863,31870))
NS=10**9


def origin(first,raw0,raw1,upns,hz):
    check(all(type(v)==int and 0<v<2**64 for v in (first,raw0,raw1,upns,hz)),'counter')
    check(hz==HZ and first<=raw0<=raw1 and raw1-raw0<=hz//1000,'clock')
    delay=((raw0+raw1)//2-first)*NS//hz
    check(delay<min(5*NS,upns),'late or invalid anchor')
    return upns-delay


def observation(start,published,arrival,ready):
    # published is the anchor timestamp, actual property visibility can be later.
    return (all(type(v)==int and 0<=v<2**64 for v in (start,published,arrival,ready))
            and 0<start<=published<=arrival<=ready<start+5*NS)


def margin(row,search,setup,visibility,poll):
    first,anchor=row
    # Bound the time to the next completed poll, including dispatch and read delay.
    seen=max(search,anchor+visibility)+poll
    return min(search+4000-seen,first+5000-seen-setup)


def search(rows,setup,visibility,poll):
    check(all(type(x)==int and 0<=x<=60000 for x in (setup,visibility,poll)) and poll>0,'delays')
    # 100 ms grid of applicationDidFinishLaunching times, not process launch times.
    candidates=[(min(margin(r,t,setup,visibility,poll) for r in rows),t) for t in range(25000,41001,100)]
    feasible=[t for slack,t in candidates if slack>0]
    best=max(s for s,t in candidates)
    chosen=next(t for s,t in candidates if s==best)
    return dict(grid=len(candidates),feasible=len(feasible),first_ms=min(feasible,default=None),
                last_ms=max(feasible,default=None),best_ms=chosen if feasible else None,
                worst_slack_ms=best)


def scenarios():
    out=[]
    for setup in (250,1000,2000,3000,4000,5000):
        for visibility,poll in ((0,100),(100,250),(500,500)):
            options=dict(setup=setup,visibility=visibility,poll=poll)
            result=search(HISTORY[:6],**options)
            best=result['best_ms']
            held=margin(HISTORY[6],best,**options) if best is not None else None
            out.append(dict(**options,**result,last_start_only_slack_ms=held,
                            all_starts=search(HISTORY,**options)))
    return out


def lifecycle(row,search,setup,visibility,poll,limits):
    # Worst-case independent bounds: first-frame floor for readiness, upper
    # end of its 1 ms rounding interval for the report deadline.
    first,anchor=row
    seen=max(search,anchor+visibility)+poll
    end=first+1+limits.motion_ms+limits.output_ms
    process=search-limits.init_ms
    return dict(search=search+limits.search_ms-seen,
                warmup=first+limits.warm_ms-seen-setup,
                watchdog=process+limits.watchdog_ms-end,
                capture=limits.capture_ms-end)


def budget(rows,t,setup,visibility,poll,limits):
    check(all(type(v)==int and 0<=v<=600000 for v in
              (t,setup,visibility,poll,limits.init_ms,limits.motion_ms,limits.warm_ms,
               limits.watchdog_ms,limits.output_ms,limits.capture_ms,limits.search_ms))
          and t>=limits.init_ms and 0<poll and 0<limits.warm_ms<limits.motion_ms
          and limits.watchdog_ms>0 and limits.search_ms>0,'invalid limits')
    def margins(s):
        cells=[lifecycle(row,s,setup,visibility,poll,limits) for row in rows]
        return {k:min(r[k] for r in cells) for k in cells[0]}
    actual=margins(t)
    # Fixed grid is a historical comparison, not a recommendation for another OS.
    feasible=[]
    for s in range(25000,41001,100):
        if s>=limits.init_ms:
            reserve=min(margins(s).values())
            if reserve>0:
                feasible.append((s,reserve))
    return dict(worst_slack_ms=actual,at_risk=[k for k,v in actual.items() if v<=0],
                grid_count=len(feasible),best_on_grid=max(feasible,key=lambda v:v[1],default=None),
                hardware_verified=False)


def defaults():
    return argparse.Namespace(init_ms=0,output_ms=0,watchdog_ms=100000,capture_ms=150000,
                              search_ms=4000,warm_ms=5000,motion_ms=90000)


def tests():
    params=defaults()
    def trial():
        return budget(HISTORY,32000,1000,100,250,params)
    check(not trial()['at_risk'],'nominal arrival')
    params.init_ms=9000
    check(trial()['at_risk']==['watchdog'],'early watchdog')
    params.init_ms=0
    params.capture_ms=120000
    check(trial()['at_risk']==['capture'] and not trial()['grid_count'],'early capture')
    params.capture_ms=123570
    check('capture' in trial()['at_risk'],'strict deadline')
    params.capture_ms+=1
    check(not trial()['at_risk'],'one ms reserve')
    for gap in (0,HZ//1000):
        t=origin(1,1,1+gap,NS,HZ)
        check(t==NS-(gap//2)*NS//HZ,'midpoint')
    for bad in ((1,1,1,NS,24000000),(1,1,2+HZ//1000,NS,HZ),
                (1,1+5*HZ,1+5*HZ,8*NS,HZ),(1,1+HZ,1+HZ,NS,HZ)):
        try:
            origin(*bad)
        except ValueError:
            continue
        raise AssertionError('invalid anchor')
    check(observation(NS,2*NS,2*NS,6*NS-1),'last valid nanosecond')
    check(not observation(NS,2*NS,2*NS-1,3*NS) and
          not observation(NS,2*NS,2*NS,6*NS),'arrival boundary')
    # Strictly less than 4 seconds searching and 5 seconds from frame to readiness.
    check(margin((32000,32000),28100,0,0,100)==0,'search boundary')
    check(margin((32000,32000),35900,1000,0,100)==0,'setup boundary')
    check(not search(HISTORY,5000,0,100)['feasible'],'impossible warmup')
    for item in scenarios():
        opt={k:item[k] for k in ('setup','visibility','poll')}
        check(item['all_starts']['feasible']<=item['feasible'],'extra coverage')
        for subset,score in ((HISTORY[:6],item),(HISTORY,item['all_starts'])):
            # Independent enumeration of property and readiness deadlines.
            good=[]
            for t in range(25000,41001,100):
                for first,anchor in subset:
                    read=max(anchor+opt['visibility'],t)+opt['poll']
                    if read-t>=4000 or read+opt['setup']-first>=5000:
                        break
                else:
                    good.append(t)
            check(len(good)==score['feasible'] and (not good or score['best_ms'] in good),'grid mismatch')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',nargs=4,type=int,metavar=('SEARCH_MS','SETUP_MS','VISIBILITY_MS','POLL_MS'))
    for key,value in vars(defaults()).items():
        parser.add_argument('--'+key.replace('_','-'),type=int,default=value)
    args=parser.parse_args()
    if not args.plan and vars(args)!={**vars(defaults()),'plan':None}:
        parser.error('timing overrides require --plan')
    tests()
    if args.plan:
        t,setup,visibility,poll=args.plan
        result=budget(HISTORY,t,setup,visibility,poll,args)
        print(json.dumps(result))
        return
    results=scenarios()
    print('MOTION_TIMING_PASS',len(results)*161,'plans',sum(x['all_starts']['feasible'] for x in results),
          'inside modeled bounds, no hardware verdict')
    print('MOTION_TIMING',json.dumps(results,separators=(',',':')))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            print('### Motion startup timing · historical arrivals + assumed delays (ms)\n',file=f)
            print('|Setup|Visibility delay|Poll bound|Feasible starts / 161|Earliest|Latest|',file=f)
            print('|--:|--:|--:|--:|--:|--:|',file=f)
            for r in results:
                a=r['all_starts']
                print(f"|{r['setup']}|{r['visibility']}|{r['poll']}|{a['feasible']}|{a['first_ms'] or '—'}|{a['last_ms'] or '—'}|",file=f)
            print('\nIncludes timing only from the interrupted boot. No AppKit or motion validation.\n',file=f)


if __name__=='__main__':
    main()
