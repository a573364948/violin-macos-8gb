"""Full process comparison, including compilation, archive access and JSON output."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
from lab6e import check


def run(count=100, rounds=3):
    script=Path(__file__).with_name('cdf6e.py')
    times=[[],[]]
    expected=None
    for trial in range(rounds):
        for mode in ((0,1) if trial%2==0 else (1,0)):
            cmd=[sys.executable,'-B',script,'--seeds',str(count)]
            if mode==0:
                cmd.append('--reference')
            start=time.perf_counter()
            result=subprocess.check_output(cmd,timeout=90)
            times[mode].append(time.perf_counter()-start)
            if expected is None:
                records=[json.loads(line) for line in result.splitlines()]
                check([r['seed'] for r in records]==list(range(6041,6041+count)),'missing models')
                expected=result
            check(expected==result,'full report bytes changed')
    a,b=map(median,times)
    print('BATCH_PASS',count,'seeds',rounds,'rounds',len(expected),'bytes',
          round(a,4),'s reference',round(b,4),'s native',round(a/b,2),'x')


if __name__=='__main__':
    run()
