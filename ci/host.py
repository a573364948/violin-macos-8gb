"""Portable offline checks. Run from a clean public checkout with Python 3.10+."""
import os
import platform
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ("PASS_HALF_FB_6B codes=65536 reference=5M padded_tail_cases=57 "
            "negative=pass full=3200x2136 threads=4 byte_exact=1 staged=1 "
            "publish_once=1 padded_dst=1 failed_bands=4 overlap=reject two_worker_exact=1")


def main():
    compiler = os.environ.get("CXX", "c++")
    print(platform.system(), platform.machine(), compiler, flush=True)
    subprocess.run([sys.executable, "-B", ROOT / "ci/first6f.py"], check=True, timeout=90)
    subprocess.run([sys.executable, "-B", ROOT / "ci/archive6k.py"], check=True, timeout=30)
    subprocess.run([sys.executable, "-B", ROOT / "check.py"], check=True, timeout=30)
    subprocess.run([sys.executable, "-B", ROOT / "ci/test_windows.py"], check=True, timeout=30)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/test_replay.py'], check=True, timeout=30)
    subprocess.run([sys.executable, "-B", ROOT / "ci/fast6e.py", "--search"], check=True, timeout=260)
    with tempfile.TemporaryDirectory() as folder:
        # Compare against the public scalar half-pixel implementation.
        # Timings are descriptive only. No threshold from a host is a device gate.
        for test in ("blocktest6i", "bands6i"):
            binary = Path(folder) / test
            flags = ["-fno-vectorize", "-fno-slp-vectorize"] if "clang" in compiler else ["-fno-tree-vectorize"]
            subprocess.run([compiler, "-std=c++20", "-O3", *flags,
                            ROOT / "ci" / (test + ".cpp"), "-o", binary], check=True, timeout=60)
            subprocess.run([binary], check=True, timeout=90)
        exe = Path(folder) / "half_fb"
        source = ROOT / "experiments/stage6b/test_half_fb.cpp"
        subprocess.run([compiler, "-std=c++20", "-O2", "-pthread", source, "-o", exe],
                       check=True, timeout=120)
        result = subprocess.check_output([exe], text=True, timeout=90).strip()
        print(result)
        if result != EXPECTED:
            raise SystemExit("Unexpected framebuffer test output")
    subprocess.run([sys.executable, "-B", ROOT / "ci/pool6e.py"], check=True, timeout=210)
    subprocess.run([sys.executable, "-B", ROOT / "ci/cdf6e.py"], check=True, timeout=90)
    subprocess.run([sys.executable, "-B", ROOT / "ci/batch6e.py"], check=True, timeout=150)
    subprocess.run([sys.executable, "-B", ROOT / "ci/test_sweep6e.py"], check=True, timeout=150)
    subprocess.run([sys.executable, "-B", ROOT / "ci/prefix6e.py"], check=True, timeout=150)
    subprocess.run([sys.executable, "-B", ROOT / "ci/bench6f.py"], check=True, timeout=150)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/pipeline6f.py', '--bench'], check=True, timeout=220)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/rollup6j.py'], check=True, timeout=100)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/bench6k.py'], check=True, timeout=120)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/cadence6k.py'], check=True, timeout=100)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/native6k.py'], check=True, timeout=130)
    subprocess.run([sys.executable, '-B', ROOT / 'ci/test_gpu6x.py'], check=True, timeout=30)
    print("PASS_HOST_ONLY")


if __name__ == "__main__":
    main()
