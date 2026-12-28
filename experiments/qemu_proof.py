#!/usr/bin/env python3
"""Offline QEMU-only diagnostics. No board, firmware, disk, network or OS image.
Tested on Linux with QEMU 8.2.2, Clang, and llvm-objcopy. See the experiment notes.
Uses an anonymous RAM file plus temporary AArch64 code in /dev/shm.
"""
import hashlib
import json
import os
from pathlib import Path
import select
import struct
import subprocess as sp
import tempfile
import time

if not __debug__:
    raise SystemExit("Run without Python -O so that all checks are enforced.")

# All machines used here enter at EL3. Use the same EL1 mode for each trial.
ENTRY = """
.text
.global _start
_start:
probe_base:
    mrs x18,CurrentEL
    adr x2,vectors
    msr vbar_el3,x2
    isb
    mov x2,#0x531
    msr scr_el3,x2
    isb
    mov x2,#0x80000000
    msr hcr_el2,x2
    mov x2,#0x3c5
    msr spsr_el3,x2
    adr x1,el1start
    msr elr_el3,x1
    isb
    eret
el1start:
    mrs x19,CurrentEL
    ldr x9,=SCRATCH
    str w19,[x9,#4]
    str w18,[x9,#8]
    adr x2,vectors
    msr vbar_el1,x2
    isb
    ldr w10,[x9]
    mov w11,#0xabcd
    cmp w10,w11
    b.eq seen
    str w11,[x9]
    dsb sy
    ACTION
    mov w11,#0xbad
    b save
seen:
    mov w11,#0xcdef
save:
    str w11,[x9]
    dsb sy
hold:
    wfi
    b hold
trap:
    mrs x24,CurrentEL
    cmp x24,#0xc
    b.eq trap3
    mrs x21,esr_el1
    mrs x22,elr_el1
    mov w11,#0xeeee
    b record
trap3:
    mrs x21,esr_el3
    mrs x22,elr_el3
    mov w11,#0x3eee
record:
    adr x23,probe_base
    sub x22,x22,x23
    str w21,[x9,#12]
    str w22,[x9,#16]
    b save
.ltorg
.balign 2048
vectors:
.rept 16
    b trap
    .balign 128
.endr
"""
GIC = """
    mrs x0, ICC_SRE_EL1
    str w0,[x9,#12]
    mov x7,#0x08000000
    ldr w8,[x7,#4]
    str w8,[x9,#16]
    mov x7,#0x080a0000
    ldr w8,[x7,#8]
    str w8,[x9,#20]
    mov x7,#0xebc00000
    ldr w8,[x7,#4]
    str w8,[x9,#24]
    mov x7,#0xebc80000
    ldr w8,[x7,#8]
    str w8,[x9,#28]
    mov w11,#0xfeed
    b save
"""
SMC = """
    movz x0,#9
    movk x0,#0x8400,lsl #16
    mov x1,xzr
    mov x2,xzr
    mov x3,xzr
    smc #0
"""
# These addresses and timings belong only to the QEMU 8.2.2 sbsa-ref model.
WD = """
    ldr x1,=0x50011000
    ldr w2,=6250000
    str w2,[x1,#8]
    mov w2,#1
    str w2,[x1]
    dsb sy
    ldr w3,[x1]
    str w3,[x9,#12]
    dsb sy
"""
FEED = """
    ldr x4,=0x50010000
feed_loop:
    str wzr,[x4]
    ldr w5,[x9,#16]
    add w5,w5,#1
    str w5,[x9,#16]
    mov x6,#0x8000
1:  subs x6,x6,#1
    b.ne 1b
    b feed_loop
"""


class Monitor:
    def __init__(self, proc, addr):
        self.proc, self.addr = proc, addr
        self.seq = 0
        self.events = []
        assert "QMP" in self.read(5)
        self.call("qmp_capabilities")

    def read(self, timeout):
        if not select.select([self.proc.stdout], [], [], timeout)[0]:
            return None
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("QEMU closed unexpectedly: " + self.proc.stderr.read().decode()[:240])
        obj = json.loads(line)
        if obj.get("event") in ("RESET", "SHUTDOWN", "WATCHDOG"):
            self.events.append([obj["event"], obj.get("data", {})])
        return obj

    def call(self, cmd, **kwargs):
        self.seq += 1
        request = {"execute": cmd, "id": self.seq, "arguments": kwargs}
        self.proc.stdin.write(json.dumps(request).encode() + b"\n")
        while True:
            reply = self.read(5)
            if not reply:
                raise TimeoutError(cmd)
            if reply.get("id") == self.seq:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["return"]

    def snapshot(self):
        raw = self.call("human-monitor-command", **{"command-line": f"xp /8wx {self.addr:#x}"})
        words = [int(v, 16) for line in raw.splitlines() for v in line.split(":", 1)[1].split()]
        assert len(words) == 8
        return words

    def wait_for(self, event, timeout):
        deadline = time.monotonic() + timeout
        while not any(name == event for name, _ in self.events):
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(event)
            self.read(left)


def build(root, addr, body):
    src = ENTRY.replace("SCRATCH", hex(addr)).replace("ACTION", body)
    obj, raw = root / "probe.o", root / "probe.bin"
    sp.run(["clang", "--target=aarch64-none-elf", "-x", "assembler", "-c", "-o", obj, "-"],
           input=src.encode(), check=True, timeout=10)
    sp.run(["llvm-objcopy", "-O", "binary", obj, raw], check=True, timeout=10)
    assert raw.stat().st_size == 4096
    return raw

def trial(root, name, board, action, cores=1):
    gic = name.startswith("icc_")
    sbsa = board == "sbsa-ref"
    none = board == "none"
    base = 0 if none else (0x10000200000 if sbsa else 0x40200000)
    scratch = base + 0x10000
    ram = "128M" if none else ("512M" if sbsa or cores == 1 and "version=2" in board else "7G")
    raw = build(root, scratch, action)
    probe = raw.read_bytes()
    cpu = "cortex-a72"
    extra, passed_fds = [], ()
    if none:
        fd = os.memfd_create("qemu-volatile")
        passed_fds = (fd,)
        os.ftruncate(fd, 128 << 20)
        os.pwrite(fd, probe, 0)
        board += ",memory-backend=ram0"
        extra += ["-object", f"memory-backend-file,id=ram0,mem-path=/proc/self/fd/{fd},size={ram},share=on"]
        if not gic:
            cpu += ",psci-conduit=" + ("0" if name == "smc_disabled" else "1")
    if sbsa:
        extra += ["-global", "bochs-display.romfile=", "-action", "watchdog=reset"]
    if name != "smc_no_loader":
        extra += ["-device", f"loader,file={raw},addr={base:#x},cpu-num=0,force-raw=on"]
    no_reboot = name.endswith("_no_reboot")
    if no_reboot:
        extra.append("-no-reboot")
    cmd = ["qemu-system-aarch64", "-machine", board, "-cpu", cpu, "-nodefaults",
           "-S", "-nic", "none", "-display", "none", "-m", ram, "-serial", "none",
           "-monitor", "none", "-smp", str(cores), "-accel", "tcg,thread=single", "-qmp", "stdio"]
    p = sp.Popen(cmd + extra, pass_fds=passed_fds, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, bufsize=0)
    try:
        q = Monitor(p, scratch)
        assert q.snapshot() == [0] * 8
        q.call("cont")
        before_host = None
        if name == "spin_host_reset":
            time.sleep(0.35)
            before_host = q.snapshot()[0]
            assert before_host == 0xabcd and not q.events
            q.call("system_reset")
        if no_reboot:
            q.wait_for("SHUTDOWN", 3)
            assert p.wait(timeout=3) == 0
            values = list(struct.unpack("<8I", os.pread(fd, 32, scratch))) if none else None
        else:
            if name in ("smc_reset", "smc_no_loader", "spin_host_reset", "sbsa_expire"):
                q.wait_for("RESET", 3)
            delay = 0.6 if name in ("sbsa_idle", "sbsa_feed", "smc_no_loader", "smc_disabled") else 0.1
            time.sleep(delay)
            values = q.snapshot()
        events = []
        if name in ("sbsa_expire", "sbsa_expire_no_reboot"):
            events.append(["WATCHDOG", {"action": "reset"}])
        if name == "spin_host_reset":
            events.append(["RESET", {"guest": False, "reason": "host-qmp-system-reset"}])
        elif no_reboot or name in ("smc_reset", "smc_no_loader", "sbsa_expire"):
            events.append(["SHUTDOWN" if no_reboot else "RESET", {"guest": True, "reason": "guest-reset"}])
        assert q.events == events, (name, q.events)
        if values is not None:
            assert values[1:3] == [4, 12], (name, values)
            if name in ("icc_none", "icc_gic2"):
                assert values[0] == 0xeeee and values[3] >> 26 == 0
                assert values[4] == probe.index(struct.pack("<I", 0xd538cca0))
            elif gic:
                assert values[0] == 0xfeed and values[3] == 7 and all(values[4:6])
                assert values[6:] == [0, 0]
            elif name == "smc_disabled":
                assert values[0] == 0x3eee and values[3] >> 26 == 0x17, (name, values)
            else:
                reentered = name in ("smc_reset", "spin_host_reset", "sbsa_expire")
                assert values[0] == (0xcdef if reentered else 0xabcd), (name, values)
                if sbsa:
                    assert values[3] == int(name != "sbsa_idle")
                    assert (values[4] > 0) == (name == "sbsa_feed")
        row = {"test": name, "machine": board, "cores": cores, "cpu": cpu, "ram": ram,
               "probe_sha256": hashlib.sha256(probe).hexdigest(), "events": q.events,
               "marker": hex(values[0]) if values else None, "pass": True}
        if before_host is not None:
            row["before_host_reset"] = hex(before_host)
        if name == "smc_disabled":
            row.update(esr_el3=hex(values[3]), trap="SMC received by EL3 without a QEMU PSCI reset")
        if gic:
            if values[0] == 0xeeee:
                row.update(esr=hex(values[3]), fault_offset=hex(values[4]), fault_instruction="mrs x0, ICC_SRE_EL1")
            else:
                row.update(icc_sre_el1=values[3], virt_typer=[hex(v) for v in values[4:6]],
                           xring_addresses_in_flat_ram=values[6:])
        if sbsa and values:
            row.update(wdt_enabled_at_first_boot=bool(values[3]), feed_seen=bool(values[4]))
        if no_reboot:
            row["exit_status"] = p.returncode
        return row
    finally:
        if p.poll() is None:
            p.terminate()
        try:
            p.wait(timeout=3)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()
        for fd in passed_fds:
            os.close(fd)


def main():
    virt = "virt,gic-version={},secure=on,virtualization=on"
    cases = [
        ("icc_none", "none", GIC),
        ("icc_gic2", virt.format(2), GIC),
        ("icc_gic3_1", virt.format(3), GIC),
        ("icc_gic3_10", virt.format(3), GIC, 10),
        ("smc_reset", "none", SMC),
        ("smc_no_loader", "none", SMC),
        ("smc_no_reboot", "none", SMC),
        ("smc_disabled", "none", SMC),
        ("spin_host_reset", "none", "b ."),
        ("sbsa_idle", "sbsa-ref", "b ."),
        ("sbsa_feed", "sbsa-ref", WD + FEED),
        ("sbsa_expire", "sbsa-ref", WD + "b ."),
        ("sbsa_expire_no_reboot", "sbsa-ref", WD + "b ."),
    ]
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="qemu-violin-proof-") as tmp:
        checks = [trial(Path(tmp), *spec) for spec in cases]
    result = {
        "scope": "Synthetic CPU and watchdog controls only. No Xiaomi hardware, Android, slot operations, UEFI or Apple binaries.",
        "qemu": sp.check_output(["qemu-system-aarch64", "--version"], text=True).splitlines()[0],
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cases_passed": sum(row["pass"] for row in checks),
        "cases": checks,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
