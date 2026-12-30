"""Local file replay. Prints numeric summaries only. Does not access the device."""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import re
import sys
from early6e import first_alert
from lab6e import parse, check, HZ, SCHEMA


def packet(line):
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
    return key,index,name,values


def sealed(data):
    # Ignore empty separators consistently whether delivered alone or with a record.
    return (line for line in data.splitlines() if line)


def replay(raw):
    groups=defaultdict(dict)
    complete,_,tail=raw.rpartition(b'\n')
    for line in sealed(complete):
        key,index,name,values=packet(line)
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


class Incremental:
    """Feed appended bytes only. Discard the instance on invalid input or file rotation."""
    def __init__(self):
        self.groups=defaultdict(dict)
        self.results={}
        self.last={}
        self.tail=b''
        self.invalid=False

    def feed(self,chunk):
        check(not self.invalid,'discard invalid stream')
        self.invalid=True
        complete,_,self.tail=(self.tail+chunk).rpartition(b'\n')
        changed={}
        for line in sealed(complete):
            key,index,name,values=packet(line)
            rows=self.groups[key]
            if index in rows:
                check(rows[index][0]==line,'packet conflict')
                continue
            rows[index]=(line,name,values)
            changed[key]=rows
        for key,rows in changed.items():
            previous=self.results.get(key,{})
            n=len(rows)
            check(max(rows)==n,'sequence gap')
            check(rows[1][1]=='start' and rows[1][2]['hz']==HZ,'wrong start')
            check(not previous.get('closed'),'data after end')
            alert=previous.get('first_failure_s')
            last=previous.get('last_sync_s')
            failed=previous.get('failed')
            for i in range(previous.get('packets',0)+1,n+1):
                _,name,v=rows[i]
                check((i==1 or name!='start') and (i==n or name!='end'),'interior boundary')
                if name=='sync':
                    snap=[v[k] for k in ('t','write','done','waits','refused','wait_failed','gpu_failed')]
                    if last is None:
                        check(snap[0]==0,'missing origin')
                    else:
                        check(snap[0]>last and all(a<=b for a,b in zip(self.last[key],snap)),'counter reset')
                    last,failed=snap[0],snap[5]
                    if failed and alert is None:
                        alert=last
                    self.last[key]=snap
            closed=rows[n][1]=='end'
            if closed:
                parse(b''.join(rows[i][0]+b'\n' for i in range(1,n+1)))
            self.results[key]=dict(packets=n,closed=closed,first_failure_s=alert,
                                   last_sync_s=last,failed=failed)
        self.invalid=False
        return dict(trailing_bytes=len(self.tail),boots=[v.copy() for v in self.results.values()])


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
    ap.add_argument('--updates',action='store_true',help='emit JSON lines from a file or stdin')
    ap.add_argument('--full',action='store_true',help='recompute each prefix as an independent reference')
    args=ap.parse_args()
    if args.full and not args.updates:
        ap.error('--full requires --updates')
    if args.updates:
        if args.mirrors:
            ap.error('--mirrors is only for snapshot reports')
        from contextlib import nullcontext
        engine=Incremental()
        prefix=bytearray()
        with (args.log.open('rb') if args.log else nullcontext(sys.stdin.buffer)) as source:
            for line in source:
                if args.full:
                    prefix.extend(line)
                    result=replay(bytes(prefix))
                else:
                    result=engine.feed(line)
                print(json.dumps(result,separators=(',',':')),flush=True)
    elif args.log:
        print(json.dumps(replay(args.log.read_bytes())))
        if args.mirrors:
            print(json.dumps(terminal([p.read_bytes() for p in args.mirrors])))
    else:
        tests()
