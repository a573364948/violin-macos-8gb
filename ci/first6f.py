"""First feedback for the fixed archive, independent of the longer benchmark."""
from hashlib import sha256
import json
import os
from time import perf_counter
from pipeline6f import compiled, pipeline

# Captured with python3 -B ci/pipeline6f.py --reference --raw (binary stdout).
EXPECTED = "7771bd12b14b89070c469d1a4e26588bf221e62907d3bdbbc8bfbfb6784c9eaa"


def verify(data):
    digest = sha256(data).hexdigest()
    if digest != EXPECTED:
        raise ValueError(f"6F replay changed ({digest}). Compare --reference --raw before review.")
    return json.loads(data.splitlines()[-1])


def main():
    start = perf_counter()
    with compiled() as fn:
        data, _ = pipeline(fn)
    report = verify(data)
    for index in (0, len(data)//2, len(data)-1):
        damaged = bytearray(data)
        damaged[index] ^= 1
        try:
            verify(damaged)
        except ValueError:
            continue
        raise AssertionError("changed output passed")
    print("FIRST6F_PASS", len(data), "bytes", report["updates"], "updates",
          report["faults"], "faults", report["seeds"], "seeds",
          round(perf_counter()-start, 4), "seconds inside process", flush=True)
    if os.getenv("GITHUB_ACTIONS") == "true":
        print("::notice::6F archived replay matched the reference. Full host checks pending.", flush=True)


if __name__ == "__main__":
    main()
