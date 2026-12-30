"""Local file replay. Prints numeric summaries only. Does not access the device."""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import re
from early6e import first_alert
from lab6e import parse, check, HZ, SCHEMA


def replay(raw):
    groups=defaultdict(dict)
    complete,_,tail=raw.rpartition(b'\n')
    for line in complete.splitlines():
        match=re.fullmatch(rb'\[VIOLIN_S6C_RUN\] run=([a-f0-9]{16}) seq=(\d+) event=(\w+)((?: \w+=\d+)+)',line)
        check(match,'syntax')
        key,index,tag,fields=match.groups()
        index=int(index)
        check(0<index<=128 and int(key,16)>0,'identity')
        pairs=re.findall(rb'(\w+)=(\d+)',fields)
        values={k.decode():int(v) for k,v in pairs}
        name=tag.decode()
        if name=='sample' and 'slot' in values:
            name='memory'
        check(tag!=b'memory' and name in SCHEMA and set(values)==set(SCHEMA[name].split())
              and len(values)==len(pairs) and max(values.values())<2**64,'schema')
        record=line,name,values
        check(groups[key].setdefault(index,record)==record,'packet conflict')
    results=[]
    for rows in groups.values():
        n=len(rows)
        check(sorted(rows)==list(range(1,n+1)),'sequence gap')
        check(rows[1][1]=='start' and rows[1][2]['hz']==HZ,'wrong start')
        check(all(rows[i][1]!='start' and (i==n or rows[i][1]!='end') for i in range(2,n+1)),'interior boundary')
        closed=rows[n][1]=='end'
        if closed:
            parse(b''.join(rows[i][0]+b'\n' for i in range(1,n+1)))
        snapshots=[[v[k] for k in ('t','write','done','waits','refused','wait_failed','gpu_failed')]
                   for _,name,v in (rows[i] for i in range(1,n+1)) if name=='sync']
        results.append(dict(packets=n,closed=closed,first_failure_s=first_alert(snapshots),
                            last_sync_s=snapshots[-1][0] if snapshots else None,
                            failed=snapshots[-1][5] if snapshots else None))
    return dict(trailing_bytes=len(tail),boots=results)


def terminal(blobs):
    # Identical console and pmsg mirrors count once. No attribution to a driver.
    unique=set(blobs)
    results=[]
    for raw in unique:
        for m in re.finditer(rb'thread wait info count mismatch while capturing snapshots for task [^\r\n]*?expected (\d+), found (\d+) @kern_stackshot\.c:(\d+)',raw):
            results.append(list(map(int,m.groups())))
    return dict(sources=len(blobs),unique=len(unique),mismatches=sorted(results))


def tests():
    from fault6e import fixture
    raw=''.join(fixture()).encode()
    lines=raw.splitlines(keepends=True)
    for i in range(1,len(lines)):
        data=b''.join(lines[:i])
        check(not replay(data)['boots'][0]['closed'],'early closure')
    early=raw.replace(b'wait_failed=0',b'wait_failed=1')
    snap=next(i for i,l in enumerate(lines) if b'event=sync' in l)
    before=b''.join(early.splitlines(keepends=True)[:snap+1])
    check(replay(before[:-1])['boots'][0]['first_failure_s'] is None,'unsealed line')
    check(replay(before)['boots'][0]['first_failure_s']==0,'missed early alert')
    check(replay(raw)['boots'][0]['first_failure_s'] is None,'false positive')
    check(replay(raw+lines[0])==replay(raw),'duplicate')
    check(replay(raw[:-1])['trailing_bytes'] and not replay(raw[:-1])['boots'][0]['closed'],'tail')
    for bad in (raw+lines[0].replace(b'38400000',b'24000000'),raw.replace(lines[3],b''),
                raw.replace(b'38400000',b'24000000'),raw.replace(b'event=sync',b'event=other')):
        try:
            replay(bad)
        except ValueError:
            continue
        raise AssertionError('bad stream')
    signature=b'thread wait info count mismatch while capturing snapshots for task X. expected 2, found 3 @kern_stackshot.c:5189'
    check(terminal([signature]*2)==dict(sources=2,unique=1,mismatches=[[2,3,5189]]),'mirror')
    check(len(terminal([signature,b'other '+signature])['mismatches'])==2,'distinct sources')
    check(not terminal([signature[:50]])['mismatches'],'partial signature')
    print('STREAM_PASS',len(lines)-1,'prefixes, mirror deduplication, synthetic signature only')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('log',type=Path,nargs='?')
    ap.add_argument('--mirrors',type=Path,nargs='*',default=[])
    args=ap.parse_args()
    if args.log:
        print(json.dumps(replay(args.log.read_bytes())))
        if args.mirrors:
            print(json.dumps(terminal([p.read_bytes() for p in args.mirrors])))
    else:
        tests()
