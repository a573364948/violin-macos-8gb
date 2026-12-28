# Xiaomi Pad 7S Pro · 8 GB / 256 GB macOS porting notes

[中文](README.md) · [Measurements](measurements.json) · [Offline check](check.py) · [Compare devices](https://github.com/a573364948/violin-macos-8gb/issues/1)

**2026-12-28 13:12 UTC · Xiaomi Pad 7S Pro 12.5 · XRING O1 · violin / O81A**

On one tablet running Android 17 (`OS4.0.6.0.XOTCNXM`), we measured physical memory, contiguous memory allocations (CMA) and storage geometry. On a PC, we exercised the UEFI handoff and a source-built XNU kernel in QEMU. **A cold boot of this UEFI on the tablet, XNU on hardware, recovery after a custom boot, and the macOS desktop are all unverified.** This independent report contains no flashable images.

**Latest combined test.** We ran the pre-handoff check and the source-built XNU kernel in the same QEMU boot path. Both the unmodified runtime FDT and the deliberate overlap stopped before handoff. The allocation replay reached XNU and reproduced the Image4 panic. None of the three runs completed the boot.

## Why the 8 GB model needs a separate layout

The [upstream board profile](https://github.com/liang1228/UniXNU-violin/blob/a098e1f93b9424e20e7449a4d91c9d0248af3c5b/board.toml) assumes an 11.75 GiB UEFI span starting at Bank 1. The 8 GiB XNU window described upstream is a kernel allocation within a larger device. Our entire Bank 1 is only 4 GiB, with an 8 KiB guard at the end.

| Physical bank | Start | Exclusive end | Size | CMA on one Android boot |
|---|---|---|---:|---:|
| 0 | `0x0` | `0xC0000000` | 3 GiB | 224 MiB |
| 1 | `0x100000000` | `0x200000000` | 4 GiB | 0 MiB |
| 2 | `0x800000000` | `0x840000000` | 1 GiB | 656 MiB |

The unmodified runtime FDT had 46 reserved-memory nodes. Six pools totaling 656 MiB could overlap our candidate window under their allocation constraints. Linux actually placed all six in Bank 2 on this boot. All nine CMA pools together accounted for 880 MiB. An ARM64 checker running under Android reported unresolved dynamic ranges with the FDT alone, then found no conflict in the 3.75 GiB window with the measured locations added. Future boots and firmware reservations still need independent checks.

Both GPT copies agreed on 80 used entries. At 4096 bytes per logical block, the inclusive userdata LBAs 3,138,056 through 64,495,607 give 251,320,532,992 bytes (234.06 GiB). The upstream last LBA exceeds this device's LU2. The full 96 MiB boot_b readback matched our backup and the verified stock image. The upstream [Stage 8D script](https://github.com/liang1228/UniXNU-violin/blob/a098e1f93b9424e20e7449a4d91c9d0248af3c5b/scripts/stage8d/run_live_stage8d.py#L130-L207) assumes a different storage layout and includes writes. A timeout can exit before restoration.

A second USB read of all 100,663,296 bytes of `boot_b` matched two backups and the verified stock image byte for byte. A restore rehearsal **in a PC memory buffer only** detected truncated input, changed input and partial copies. The complete copy matched and left adjacent blocks intact. This check involved no tablet partition writes, reboots or slot changes.

## Firmware build and QEMU results

The separate hardware-target build produced a 4 MiB UEFI firmware image with `PcdViolinQemuTest=0` and a 3.75 GiB memory window. It has not been tested on the tablet. A timed reset alone cannot establish that Android will boot again.

The 10-vCPU simulation used a 3 GiB XNU window **within** a 3.75 GiB UEFI window. The test stub passed 10 handoff checks. The snapshot probe produced 23 expected stops and 3 handoffs across 26 cases. It repeated the earlier 23 cases from the 3 GiB UEFI run with identical outcomes, including two synthetic handoffs. Three new cases tested the Android snapshot.

| Input | Result |
|---|---|
| Unmodified runtime FDT | Stopped with `UNRESOLVED_DYNAMIC` |
| Deliberate overlap | Stopped with `FIXED_OVERLAP` |
| Replay using this boot's measured allocations | Reached the handoff stub with `SIM_WINDOW_CLEAR` |

The latest QEMU experiment moved the check ahead of BootShim's handoff record write. It repeated 25 of the 26 cases, dropped the check that requires an existing handoff record, and added six entry checks. **28 of 31 cases stopped as expected and 3 reached the stub.** Eight selected marker locations were intact before and after the check in 30 cases. One deliberately corrupted marker was detected in the remaining case. This samples specific locations only.

We checked the volume header checksum and 34 internal files of the hardware-target firmware. The file excludes BootShim and the emulated early check. Booting Android again also depends on a separate slot-return application.

Target profile: `macos-27.3-26C5035r`. Direct and Android v4 round-trip tests of the source-built Darwin 25.5.0 kernel both stopped at `image4 interface not available @kern_trustcache.c:592`. The build skipped extension prelinking. The separate inventory of 73 dependencies (72 executable entries and one configuration-only entry) does not establish runtime registration. [UniXNU #458](https://github.com/UniXNU/UniXNU/issues/458) describes a later failure.

### Static symbol check

The 73 listed components expand to 91 with dependencies. [XnuPrelink](https://github.com/UniXNU/XnuPrelink/blob/0ac4483f0ae82dda136c6fb831e43ddeb7924c30/fileset_names.py#L92-L154) found no unmatched kernel targets by name for AppleImage4, AMFI or corecrypto. Two distinct targets in the selected set remained unmatched, both referenced by FairPlayIOKit. Across the full collection, 3,430 function matches plus 287 data matches and 139 unmatched targets account for 3,856 targets. These results establish neither ABI compatibility nor the cause of the panic. Prelinking and runtime registration remain unverified.

## Compare results

Run `python check.py` with Python 3.9+ to cross-check arithmetic and case counts. The script reads only the included JSON. It cannot rerun the hardware or QEMU tests. See the [pinned source references](README.md#参考版本) for context.

We welcome aggregate results from 8, 12 and 16 GB models. Do all six pools still land in Bank 2 across cold boots on other 8 GB tablets? Please share the OS build, capacities, test environment and per-bank totals in [Issues](https://github.com/a573364948/violin-macos-8gb/issues). Omit identifiers, raw device trees, full logs, firmware, backups and system images.
