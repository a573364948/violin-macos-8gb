"""Replay and score a frozen 6F archive using 6E predictions, no device access."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
import budget6f
from history import replay_window
from lab6e import check,clock,HZ
from read6f import analyze,details
from replay6f import render,schema,tags
from review6f import observe
from sim6e import simulate
from stream6f import Feed,reference,HEADER_RE
from functools import lru_cache
from sweep6e import compiled,reports
from transfer6e import score

HERE=Path(__file__).parent
SEEDS=range(6041,6141)

def encode(x):
    return json.dumps(x,separators=(',',':'),allow_nan=False).encode()

def records(group,tag):
    return [dict(zip(schema[tag].split(),r[1:],strict=True)) for r in group if tags[r[0]]==tag]

def evaluate(history,groups,final):
    train=history['usb'][12:18]
    check(len(train)==6,'6E training coverage')
    for g in train:
        replay_window(g)
        check(g[6]==HZ and g[7][0]==1,'training clock')
    test=[]
    excluded=[]
    for i,(group,result) in enumerate(zip(groups,final['boots'],strict=True),1):
        if not result['closed']:
            excluded.append(i)
            continue
        check(clock(records(group,'anchor')),'unverified clock')
        sync,windows=observe(group)
        mem=[[d[k] for k in 'slot workers hz jobs ok failed total longest bytes'.split()]
             for d in records(group,'memory')]
        snaps=[[d[k] for k in 't write done waits refused wait_failed gpu_failed'.split()] for d in sync]
        run=[records(group,'start')[0]['hz'],len(group),windows,mem,snaps,records(group,'end')[0]['reason'],HZ]
        replay_window(run)
        test.append(run)
    result={name:[score(train,test,i,k) for i in range(4)]
            for name,k in (('display',2),('memory',3))}
    return result,[r[2] for r in test],excluded

def mutants(raw):
    lines=raw.splitlines(keepends=True)
    yield raw.replace(b'hz=38400000',b'hz=24000000',1)
    for i,line in enumerate(lines[:-1]):
        yield b''.join(lines[:i]+lines[i+1:])
        if b'event=readwait ' in line:
            for field in (b' timeout=0',b' writer=4294967296'):
                yield raw.replace(line,line[:-1]+field+b'\n')

def batch_decoder():
    # Bound cache lifetime to a single fault sweep. Only immutable envelope fields are shared.
    @lru_cache(maxsize=2048)
    def header(line):
        match=HEADER_RE.match(line)
        check(match and len(line)+1<416,'header')
        key,seq=match.groups()
        i=int(seq)
        check(int(key,16)>0 and 1<=i<=128,'identity')
        if b' event=readwait ' in line:details(line)
        return key,i

    def decode(payload):
        # Mutants start from an ordered, single-boot trace. A noncanonical
        # sequence falls back to set validation for duplicates or reordering.
        if b'\r' in payload or not payload.endswith(b'\n'):return analyze(payload)
        lines=payload.split(b'\n')[:-1]
        key=None
        for expected,line in enumerate(lines,1):
            k,i=header(line)
            if key is None:key=k
            if k!=key or i!=expected:
                # A missing earlier index is conclusive only if absent from the rest.
                if k==key and i>expected and not any(header(x)==(key,expected) for x in lines[expected:]):
                    raise ValueError('gap')
                seen={}
                for item in lines:
                    group,j=header(item)
                    row=seen.setdefault(group,{})
                    check(row.setdefault(j,item)==item,'conflict')
                for row in seen.values():
                    check(max(row)==len(row),'gap')
                break
        return analyze(payload)
    return decode

def faults(groups,fast):
    decode=batch_decoder() if fast else analyze
    rejected=[]
    for g in groups:
        for bad in mutants(render([g])):
            try:
                decode(bad)
            except ValueError:rejected.append(1)
            else:raise AssertionError('mutation accepted')
    return rejected

def pipeline(fn):
    fast=fn is not None
    stamps=[time.perf_counter()]
    archive=json.loads((HERE/'history.json').read_bytes())
    data=json.loads((HERE/'history6f.json').read_bytes())
    check(not data['sessions'],'unreviewed append')
    groups=data['boots']
    raw=render(groups)
    stamps.append(time.perf_counter())
    stream=Feed()
    log=[]
    prefix=b''
    for line in raw.splitlines(keepends=True):
        if fast:
            stream.update(line)
            log.append(stream.json_line())
        else:
            prefix+=line
            log.append(encode(reference(prefix))+b'\n')
    final=json.loads(log[-1])
    stamps.append(time.perf_counter())
    bad=faults(groups,fast)
    stamps.append(time.perf_counter())
    transfer,windows,excluded=evaluate(archive,groups,final)
    budgets=json.loads(budget6f.run(budget6f.direct if fast else budget6f.full,windows))
    stamps.append(time.perf_counter())
    sims=reports(fn,archive,SEEDS) if fast else (encode(simulate(archive,k)).decode() for k in SEEDS)
    output=b''.join(log)+encode(bad)+b'\n'+('\n'.join(sims)+'\n').encode()
    report=dict(updates=len(log),faults=len(bad),seeds=len(SEEDS),excluded=excluded,
                prediction=transfer,budgets=budgets)
    output+=encode(report)+b'\n'
    stamps.append(time.perf_counter())
    check((len(log),len(bad),excluded)==(571,609,[5]),'unexpected archive')
    return output,[b-a for a,b in zip(stamps,stamps[1:])]

def controls():
    groups=json.loads((HERE/'history6f.json').read_bytes())['boots']
    decode=batch_decoder()
    count=0
    for g in groups:
        raw=render([g])
        lines=raw.splitlines(keepends=True)
        for data in (raw,raw+raw,raw[:-1],raw.replace(b'\n',b'\r\n'),b''.join(reversed(lines)),
                     b''.join(lines[1:]+lines[:1]),raw+lines[0]):
            check(decode(data)==analyze(data),'valid input changed')
            count+=1
    raw=render(groups)
    check(decode(raw)==analyze(raw),'multi group')
    history=json.loads((HERE/'history.json').read_bytes())
    original=analyze(raw)
    scores=evaluate(history,groups,original)[0]
    changed=json.loads(json.dumps(groups))
    for row in changed[0]:
        if tags[row[0]]=='memory' and row[1]==0:
            row[7]*=2
            row[8]*=2
    modified=evaluate(history,changed,analyze(render(changed)))[0]
    check(scores['display']==modified['display'] and scores['memory'][1:]==modified['memory'][1:] and
          scores['memory'][0]['predicted_ms']==modified['memory'][0]['predicted_ms'] and
          scores['memory'][0]['worst_ape']!=modified['memory'][0]['worst_ape'],'forecast leakage')
    print('PIPE_CONTROLS_PASS',count+1,'positive cases, isolated 6F timing edit')

def bench():
    controls()
    args=[sys.executable,'-B',Path(__file__)]
    timings=[[],[]]
    cold=[[],[]]
    expected=None
    with compiled() as fn:
        for i in range(3):
            for fast in ((0,1) if i%2==0 else (1,0)):
                out,parts=pipeline(fn if fast else None)
                timings[fast].append(parts)
                if expected is None:expected=out
                check(out==expected,'warm output mismatch')
                start=time.perf_counter()
                data=subprocess.check_output(args+(['--raw'] if fast else ['--raw','--reference']),timeout=90)
                cold[fast].append(time.perf_counter()-start)
                check(data==expected,'CLI output mismatch')
    warm=[median(map(sum,r)) for r in timings]
    print('PIPE_PHASE_MS load replay faults prediction_search simulation_output',
          [[round(median(v)*1000,3) for v in zip(*r)] for r in timings])
    for key,(a,b) in [('PROCESS',list(map(median,cold))),('RESIDENT',warm)]:
        print('PIPE_'+key+'_PASS',len(expected),'bytes',round(a,6),round(b,6),round(a/b,2),'x')
    return json.loads(expected.splitlines()[-1])

def summary(r):
    print('FORECAST_PASS',r['updates'],r['faults'],r['excluded'])
    lines=['### 6E → 6F · successful job durations only','',
           '|Work|Slot|Workers|Boots|Predicted ms|Observed ms|Median absolute % error|Worst % error|',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,rows in r['prediction'].items():
        for row in rows:
            vals=[name,row['slot'],row['workers'],row['test_n']]
            vals+=['—' if row[k] is None else round(row[k],3)
                   for k in ('predicted_ms','observed_ms','mdape','worst_ape')]
            lines.append('|'+'|'.join(map(str,vals))+'|')
    lines+=['','Boot 5 incomplete and excluded. No physical FPS or matched-drag claim.','']
    lines+=['|Slot|Target Hz budget|Boots|Other cost cut if lease halves|Other cost cut if lease vanishes|',
            '|---|---:|---:|---:|---:|']
    for slot,hz,n,curve in r['budgets']:
        lines.append(f'|{slot}|{hz}|{n}|{curve[50]}%|{curve[100]}%|')
    lines+=['','Integer percentage cuts to meet every observed boot mean, holding all else fixed.','']
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            print('\n'.join(lines),file=f)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--reference',action='store_true')
    ap.add_argument('--raw',action='store_true')
    ap.add_argument('--bench',action='store_true')
    opt=ap.parse_args()
    if opt.bench:
        summary(bench())
    else:
        if opt.reference:out,_=pipeline(None)
        else:
            with compiled() as fn:out,_=pipeline(fn)
        if opt.raw:sys.stdout.buffer.write(out)
        else:summary(json.loads(out.splitlines()[-1]))
