"""Project one clean timed boot. Reuse the reviewed 6F anonymous schema."""
import re,json
from pathlib import Path
from lab6e import check
from preview6f import report
from read6f import HEADER
import early6f,writer6f,timing6f,replay6f

def sequence(lines):
    return b''.join(re.sub(rb' seq=\d+ ',b' seq=%d '%i,line,count=1)+b'\n' for i,line in enumerate(lines,1))

def ready(raw):
    summary=report(raw)
    check(len(summary['groups'])==1 and not summary['tail'] and not summary['uncertain'],'incomplete')
    boot=summary['groups'][0]
    check(boot['closed'] and boot['profile']=='timed' and boot['clock_verified'],'timing unavailable')
    return boot

def project(raw):
    boot=ready(raw)
    base=[]
    extra=[]
    for i,line in enumerate(raw.splitlines(),1):
        check(int(re.match(HEADER,line)[2])==i,'noncanonical order')
        payload=line.split(b' event=')[1]
        name=payload.split()[0]
        if name==b'earlydiag':
            d=early6f.decode(payload)
            check(not d['count'],'early exception requires separate review')
        elif name==b'writerdiag':d=writer6f.parse(payload)
        elif name==b'timediag':d=timing6f.decode(payload)
        else:
            base.append(line)
            continue
        extra.append([i,name.decode(),*d.values()])
    data=dict(base=replay6f.project(sequence(base))[0],extra=extra)
    check(ready(render(data))==boot,'changed diagnosis')
    return data

def render(data):
    lines=replay6f.render([data['base']]).splitlines()
    prefix=b'[VIOLIN_S6C_RUN] run=0000000000000001 seq=1 event='
    formats={'earlydiag':(early6f.KEYS,early6f.emit),'writerdiag':(['t']+writer6f.FIELDS,writer6f.encode),
             'timediag':(timing6f.KEYS,timing6f.encode)}
    last=0
    for i,name,*values in data['extra']:
        check(type(i)==int and last<i<=len(lines)+1 and name in formats,'position')
        check(all(type(v)==int and 0<=v<2**64 for v in values),'counter')
        keys,emit=formats[name]
        d=dict(zip(keys,values,strict=True))
        if name=='earlydiag':check(not d['count'],'unreviewed early event')
        lines.insert(i-1,prefix+emit(d))
        last=i
    return sequence(lines)


def regression():
    data=json.loads(Path(__file__).with_name('history6g.json').read_bytes())
    raw=render(data)
    boot=ready(raw)
    check(project(raw)==data and report(raw+raw)==report(raw),'anonymous round trip')
    check(boot['first_display']==20 and boot['first_gpu_write'] is None,'incident')
    check(boot['repeats'][-1]==dict(t=99,again=8,expired=4,writes=[1,4]),'repeats')
    a,b=boot['timing']
    check((a['t'],b['t'])==(25,99) and b['mean_ms']['jobs']==155,'samples')
    m=b['interval_ms']
    check((m['jobs'],m['worker'],m['queue'],m['gate'],m['cpu'])==(105,54.3592,0.001,1.8382,1),'delta')
    lines=raw.splitlines(keepends=True)
    check(len(lines)==96,'packet count')
    def reject(blob):
        result=report(blob)
        check(not any('mean_ms' in t for row in result['groups'] for t in row.get('timing',[])),'unqualified timing')
    for i in range(len(lines)):
        reject(b''.join(lines[:i]))
        reject(b''.join(lines[:i]+lines[i+1:]))
    for key in (b'38400000',b'event=usb t=100 ',b'event=sync t=100 ',b'event=timediag phase=1 t=99 '):
        check(key in raw,'fault target')
        reject(raw.replace(key,b'24000000' if key.isdigit() else key.split(b' t=')[0]+b' t=101 ',1))
    print('REPLAY6G_PASS 96 packets, 96 prefixes, 96 omissions, 4 clock faults, 105 interval jobs')


if __name__=='__main__':regression()
