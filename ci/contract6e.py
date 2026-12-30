"""Read-only cross-check for the 6E-style motion source layout. No deployment."""
from pathlib import Path
import re
import sys
import argparse
from lab6e import HZ,check


def one(text,pattern):
    found=set(re.findall(pattern,text))
    check(len(found)==1,'ambiguous or unrecognized source')
    return found.pop()


def inspect(files):
    kernel,service,header,app=files
    raw=int(one(kernel,r'\bkViolinRawHz\s*=\s*(\d+)(?:ULL)?\s*;'))
    if not header:
        app_hz=int(one(app,r'\bHZ\s*=\s*(\d+)\s*;'))
        check('ViolinMotion6F' in service and 'ViolinMotion6F' in app and
              'clock_gettime_nsec_np(8)' in app and 'IOService:/' in app,'JXA clock or control')
        getter=one(app,r'read\("(ViolinLab\w+)"\)')
    else:
        app_hz=int(one(header,r'#define\s+MOTION_HZ\s+UINT64_C\((\d+)\)'))
    expected=one(service,r'sixEnable\(\s*hz\s*==\s*(kViolinRawHz|\d+)(?:ULL)?\s*\)')
    actual=raw if expected=='kViolinRawHz' else int(expected)
    key=one(service,r'setProperty\(\s*"(ViolinLab\w+)"\s*,')
    if header:
        getter=one(app,r'IORegistryEntryCreateCFProperty\(\s*root\s*,\s*CFSTR\("(\w+)"\)')
    check(actual==raw==app_hz==HZ,'clock mismatch')
    check(key==getter,'property mismatch')
    check('CLOCK_UPTIME_RAW' in app and 'IOService:/' in app and 'IOService:/' in service,'reader contract')
    return 'SOURCE_MATCH_ONLY'


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('stage',type=Path)
    ap.add_argument('--motion',type=Path)
    args=ap.parse_args()
    lab=args.stage/'lab'
    motion=args.motion or args.stage/'motion'
    paths=(lab/'Lab.h',lab/'Service.inc',motion/'Motion.h',motion/'WindowMotion.m')
    js=motion/'motion.js'
    if js.is_file():
        paths=(*paths[:2],js)
    if any(not p.is_file() for p in paths):
        print('SOURCE_UNVERIFIED',','.join(p.name for p in paths if not p.is_file()))
        return 2
    try:
        files=[p.read_text(encoding='utf8') for p in paths]
        if len(files)==3:
            files.insert(2,'')
        print(inspect(files))
    except ValueError as e:
        print('SOURCE_REVIEW',str(e))
        return 2
    return 0


def tests():
    base=['kViolinRawHz = 38400000ULL;',
          'IOService:/ sixEnable(hz==kViolinRawHz); root->setProperty("ViolinLabTEST",text);',
          '#define MOTION_HZ UINT64_C(38400000)',
          'CLOCK_UPTIME_RAW IOService:/ IORegistryEntryCreateCFProperty(root,CFSTR("ViolinLabTEST"),0,0);']
    check(inspect(base)=='SOURCE_MATCH_ONLY','source fixture')
    for i,a,b in [(0,'38400000','24000000'),(1,'kViolinRawHz','24000000ULL'),
                  (2,'38400000','24000000'),(3,'ViolinLabTEST','ViolinLabALT'),
                  (3,'CLOCK_UPTIME_RAW','CLOCK_REALTIME'),(3,'IOService:/','other'),
                  (1,'setProperty','unknown')]:
        bad=base.copy()
        bad[i]=bad[i].replace(a,b)
        try:
            inspect(bad)
        except ValueError:
            continue
        raise AssertionError('malformed contract')
    print('SOURCE_CHECK_PASS 7 mutations, synthetic only')


if __name__=='__main__':
    sys.exit(main())
