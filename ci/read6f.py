"""Offline 6F read-wait diagnostics. The 6E parser remains strict and separate."""
from collections import defaultdict
from pathlib import Path
import json
import re
import sys
from lab6e import check,parse
from stream6e import packet
from early6e import first_alert

FIELDS='t reader writer rfail wfail budget timeout intr other wakes totalus failus wrwait wrus'.split()
LIMITS={k:2**(64 if k.endswith('us') else 32) for k in FIELDS}
HEADER=rb'\[VIOLIN_S6C_RUN\] run=([a-f0-9]{16}) seq=(\d+) event='


def details(line):
    fields=line.split(b' event=readwait ',1)[1]
    pairs=re.findall(rb'(\w+)=(\d+)',fields)
    check(b' '.join(k+b'='+v for k,v in pairs)==fields,'invalid payload')
    row={k.decode():int(v) for k,v in pairs}
    check(set(row)==set(FIELDS) and len(pairs)==len(FIELDS) and
          all(v<LIMITS[k] for k,v in row.items()),'readwait schema')
    return row


def describe(r,rejected):
    # Atomic loads can straddle increments. Never use category equality as a hard gate.
    causes=sum(r[k] for k in ('budget','timeout','intr','other'))
    exits=r['rfail']+r['wfail']
    return dict(t=r['t'],stack_rejected=rejected,initial=[r['reader'],r['writer']],
                        failed_at=[r['rfail'],r['wfail']],
                        reasons=[r[k] for k in ('budget','timeout','intr','other')],
                        wakes=r['wakes'],elapsed_us=r['totalus'],failure_us=r['failus'],
                        blocked_writes=r['wrwait'],write_us=r['wrus'],
                        review=exits!=causes or r['failus']>r['totalus'] or
                        exits>r['reader']+r['writer'])


def summarize(rows,with_gpu=False):
    gpu=None
    normalized=[]
    diagnostics=[]
    times=[]
    snaps=[]
    gate=20
    due=None
    stack=[]
    previous=None
    last_slot=None
    for line in rows:
        if previous=='stackstat':
            check(b' event=readwait ' in line,'missing paired readwait')
        if b' event=stackstat ' in line:
            match=re.fullmatch(HEADER+rb'stackstat t=(\d+) rejected=(\d+)',line)
            check(match,'stack schema')
            t,rejected=map(int,match.groups()[2:])
            check(max(t,rejected)<2**32 and (not stack or rejected>=stack[-1][1]),'stack counter')
            check((t<85 and t==due) or (t>=85 and due is None and previous=='window' and last_slot==3),
                  'stack placement')
            stack.append((t,rejected))
            previous='stackstat'
            continue
        if b' event=readwait ' in line:
            d=details(line)
            t=d['t']
            check(previous=='stackstat' and stack[-1][0]==t,'unpaired timestamp')
            if t<85:
                check(t==due,'unpaired readwait')
                gate=45 if t<45 else None

            due=None
            if diagnostics:
                old=diagnostics[-1]
                check(t>old['t'] and all(d[k]>=old[k] for k in FIELDS),'counter reversal')
            diagnostics.append(d)
            previous='readwait'
            continue
        check(due is None,'missing readwait')
        _,_,name,data=packet(line)
        if name=='sync':
            if gpu is None and data['gpu_failed']:gpu=data['t']
            times.append(data['t'])
            snaps.append([data[k] for k in ('t','write','done','waits','refused','wait_failed','gpu_failed')])
        if len(normalized)==0:
            check(name=='start' and data['hz']==38400000,'wrong start')
        else:
            check(name!='start' and previous!='end','boundary')
        if name=='sample' and gate and gate<=data['t']<85:
            check(previous=='sync' and times[-1]==data['t'],'sampling order')
            due=data['t']
        if name=='window':
            last_slot=data['slot']
        normalized.append(re.sub(rb' seq=\d+ ',b' seq=%d '%(len(normalized)+1),line,count=1))
        previous=name
    check(normalized,'no base records')
    closed=previous=='end'
    precheck=False
    terminal_repeat=False
    if closed:
        verdict=parse(b'\n'.join(normalized)+b'\n')[0]
        precheck=verdict['precheck']
        # A cancelled trial can emit the terminal receipt in the same integer second.
        # parse() already checked monotonicity of every cumulative sync counter.
        if len(times)>=2 and times[-1]==times[-2]:
            terminal_repeat=True
            snaps.pop(-2)
        check(due is None and len(diagnostics)==3 and diagnostics[-1]['t']>=85
              and diagnostics[-1]['t']<=times[-1],'incomplete diagnostics')
    if not closed and len(times)>=2 and times[-1]==times[-2] and diagnostics and diagnostics[-1]['t']>=85 and previous=='sync':
        check(all(a<=b for a,b in zip(snaps[-2],snaps[-1])),'counter reset')
        terminal_repeat=True
        snaps.pop(-2)
    results=[]
    for r,(_,rejected) in zip(diagnostics,stack):
        results.append(describe(r,rejected))
    result=dict(packets=len(rows),closed=closed,base_precheck=precheck,first_failure_s=first_alert(snaps),
                terminal_repeat=terminal_repeat,
                pending_gate_s=stack[-1][0] if previous=='stackstat' else due,readwait=results)
    if with_gpu:result['first_gpu_failure_s']=gpu
    return result


def analyze(raw,with_gpu=False):
    groups=defaultdict(dict)
    complete,_,tail=raw.rpartition(b'\n')
    for line in complete.splitlines():
        m=re.match(HEADER,line)
        check(m and 0<len(line)+1<416,'header or capacity')
        key,seq=m.groups()
        seq=int(seq)
        check(0<seq<=128 and int(key,16)>0,'identity')
        check(groups[key].setdefault(seq,line)==line,'conflict')
    result=[]
    for group in groups.values():
        check(sorted(group)==list(range(1,len(group)+1)),'gap')
        result.append(summarize([group[i] for i in sorted(group)],with_gpu))
    return dict(trailing_bytes=len(tail),boots=result)


def encode(key,seq,row):
    payload=' '.join(f'{k}={row[k]}' for k in FIELDS)
    return f'[VIOLIN_S6C_RUN] run={key} seq={seq} event=readwait {payload}\n'.encode()


def synthetic():
    from project6e import archived
    for line in archived():
        key,i,tag,v=packet(line.rstrip())
        if i==1:
            seq=0
        seq+=1
        yield re.sub(rb' seq=\d+ ',b' seq=%d '%seq,line,count=1)
        if tag=='sync':
            sync=v
        if (tag=='sample' and v['t'] in (20,45)) or (tag=='window' and v['slot']==3):
            seq+=1
            n=sync['wait_failed']
            # Fabricated blocker transitions and times for parser testing only.
            d=dict.fromkeys(FIELDS,0)
            d.update(t=sync['t'],writer=sync['waits'],rfail=n,timeout=n,
                     totalus=sync['waits']*120000,failus=n*120000,wakes=sync['waits'])
            yield f"[VIOLIN_S6C_RUN] run={key.decode()} seq={seq} event=stackstat t={sync['t']} rejected=2\n".encode()
            seq+=1
            yield encode(key.decode(),seq,d)


def tests():
    lines=list(synthetic())
    raw=b''.join(lines)
    a=analyze(raw)
    check([b['packets'] for b in a['boots']]==[91]*6+[23],'coverage')
    check(all(b['first_failure_s']==20 for b in a['boots']),'alert drift')
    check(not a['boots'][-1]['closed'] and len(a['boots'][-1]['readwait'])==1,'censored')
    check(analyze(raw+lines[0])==a,'duplicate')
    check(analyze(b''.join(reversed(lines[:91])))==analyze(b''.join(lines[:91])),'order')
    idx=next(i for i,l in enumerate(lines) if b'event=readwait ' in l)
    src=lines[idx]
    check(analyze(b''.join(lines[:idx]))['boots'][0]['pending_gate_s']==20,'unsealed gate')
    check(not a['boots'][0]['readwait'][0]['review'],'blocker change')
    check(analyze(raw.replace(b'intr=0',b'intr=1'))['boots'][0]['readwait'][0]['review'],'split counters')
    worst=encode('f'*16,128,{k:v-1 for k,v in LIMITS.items()})
    check(len(worst)<416,'journal capacity')
    corrupt=[raw+src.replace(b't=20 ',b't=21 '),raw.replace(src,b''),raw.replace(src,src[:-1]+b' intr=0\n')]
    for before,after in [(b't=20 ',b't=21 '),(b'intr=0',b'intr=4294967296'),
                         (b'wrus=0',b'wrus=18446744073709551616'),(b'other=0',b'unknown=0'),
                         (b't=20 ',b't=85 '),(b'wrwait=0',b'wrwait=1')]:
        corrupt.append(raw.replace(src,src.replace(before,after)))
    st=lines[idx-1]
    corrupt.extend([raw.replace(st,st.replace(b't=20 ',b't=21 ')),
                    raw.replace(st,st.replace(b'rejected=2',b'rejected=3')),
                    raw.replace(st,st.replace(b'rejected=2',b'rejected=4294967296'))])
    full=b''.join(lines[:91])
    before,after=full.rsplit(b' event=usb ',1)
    duplicate=before+b' event=usb '+after.replace(b't=101 ',b't=100 ')
    check(analyze(duplicate)['boots'][0]['terminal_repeat'],'terminal second')
    for bad in corrupt:
        try:
            analyze(bad)
        except ValueError:
            continue
        raise AssertionError('invalid stream')
    print('READWAIT_PASS',len(lines),'synthetic packets',len(corrupt),'mutations',len(worst),'max bytes')


if __name__=='__main__':
    if len(sys.argv)==2:
        print(json.dumps(analyze(Path(sys.argv[1]).read_bytes())))
    else:
        tests()
