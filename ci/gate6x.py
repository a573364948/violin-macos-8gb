"""6X service diagnostics. No motion qualification or hardware speed inference."""
import json
import re
import sys
from pathlib import Path
from gpu6x import HEADER, decode, req

MOTION = re.compile(rb"part=([0-8])" + b"".join(
    b" m%d=(0|[1-9][0-9]{0,9})" % i for i in range(15)))


def classify(raw):
    """Classify one boot. An end packet is necessary but cannot prove a GPU grant."""
    wire = decode(raw)["runs"]
    req(len(wire) == 1, "single boot required")
    result = wire[0]
    seen, parts, gpu = {}, {}, []
    for line in raw.splitlines():
        m = HEADER.fullmatch(line)
        req(m, "numbered records only")
        _, seq, event, body = m.groups()
        n = int(seq)
        if n in seen:
            req(seen[n] == line, "conflict")
            continue
        req(n == len(seen) + 1, "sequence gap")
        seen[n] = line
        if n == 1:
            req(event == b"start" and body == b"hz=38400000", "clock")
        elif event == b"start":
            raise ValueError("duplicate start")
        if event == b"motion":
            row = MOTION.fullmatch(body or b"")
            req(row, "motion fields")
            p, *v = map(int, row.groups())
            req(not gpu and p not in parts and max(v) < 2**32, "motion order or range")
            if p == 0:
                req(v == [1] + [0]*14, "launch marker")
            if p == 8:
                req(max(v[0:3]+[v[6]]) <= 1 and v[4] <= v[3] and
                    v[12]+v[13] <= 8 and 1 <= v[14] <= 13, "terminal marker")
            parts[p] = v
        if event == b"gpu6x":
            req(8 in parts, "GPU before motion terminal")
            req(n == gpu[-1]+1 if gpu else n <= 209, "GPU block")
            gpu.append(n)
    closed = result["journal_closed"]
    if gpu:
        state = result["state"]
    elif not closed:
        state = "unclosed_no_gpu"
    elif 8 not in parts:
        state = "motion_terminal_missing"
    else:
        state = "motion_terminal_seen_no_gpu"
    return dict(state=state, closed=closed, motion_parts=sorted(parts),
                motion_reason=parts[8][14] if 8 in parts else None,
                gpu_packets=len(gpu), failure=result.get("reason"),
                physical_scanout_confirmed=False)


if __name__ == "__main__":
    print(json.dumps(classify(Path(sys.argv[1]).read_bytes())))
