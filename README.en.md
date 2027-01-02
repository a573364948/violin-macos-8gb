# Xiaomi Pad 7S Pro · 8 GB / 256 GB macOS porting notes

[中文](README.md) · [Measurements](measurements.json) · [Offline check](check.py) · [16 reproducible controls](experiments/README.md)

## 2027-01-02 · 144 Hz panel timing and 125.24 desktop frames/s over 75 seconds

The 8 GB tablet switched from 120 to 144 Hz under macOS 27.3. Hardware timing measured **144.335 Hz**. Over seconds 50–125, the desktop counter averaged 113.16 frames/s in run15 and **125.24 frames/s** in run23. The best five seconds averaged 133.40 frames/s. A separate framebuffer counter recorded 112.44 flips/s over seconds 35–125.

The trial had a 180-second limit. Stock Android A was verified after recovery. Adaptive refresh is in development. Long sessions and tear-free output remain unverified. No flashable release is available.

[Hardware notes and methodology](docs/progress-2027-01-02.md#english) · [Five-second samples](docs/s9-frames.csv) · [Join development #4](https://github.com/a573364948/violin-macos-8gb/issues/4)

## Earlier results

## 2026-12-30 · Finder and basic touch on hardware

The 8 GB tablet displayed Finder and a tap opened Settings. Scrolling still shows horizontal bands and the tablet reboots. Stock Android A was restored after 5M and 6A. Stage 6B passed offline tests and a hardware boot was requested. Results are pending. No flashable release is available.

**[Join development #4](https://github.com/a573364948/violin-macos-8gb/issues/4)** · [Hardware notes and timings](docs/progress-2026-12-30.md) · [Run the host tests](experiments/stage6b/)

Help with display synchronization, GPU scheduling or test coverage is welcome. The older boot status below is historical.

## 2026-12-29 · [First hardware boot review (Chinese)](docs/progress-2026-12-29.md)

The archived Android A cold and warm memory layouts agree. A verified boot_b backup does not establish a bootable Android B system. The minimal firmware requests a reset but does not select A. **No custom firmware has booted on the tablet. No flashable package is available.** The new review separates reset, slot choice, fresh boot evidence and Android recovery. The December 28 baseline follows.

**2026-12-28 · Xiaomi Pad 7S Pro 12.5 · XRING O1 · violin / O81A**

Our source-built Darwin 25.5.0 kernel now runs inside an `MH_FILESET` in QEMU. With the normal build steps completed, it reaches security-extension loading and stops at the missing Image4 interface. We also separated three milestones in the recovery tests — a reset event, execution at the entry point after reset, and selection of slot A.

**The tablet still runs stock Android 17 (`OS4.0.6.0.XOTCNXM`).** We have yet to boot our custom UEFI or XNU on the tablet, demonstrate automatic recovery to Android, or reach the macOS desktop. This repository contains redacted measurements and host-side tests only.

## Two questions for contributors

| Discussion | What we observed | What would help |
|---|---|---|
| [#2 AppleImage4 and AMFI registration](https://github.com/a573364948/violin-macos-8gb/issues/2) | The standalone kernel and the finalized open-only fileset both reach trust-cache initialization with two null interface pointers | An event sequence from a matching build with the actual providers, showing discovery, startup status and registration |
| [#3 XRING O1 watchdog and A/B fallback](https://github.com/a573364948/violin-macos-8gb/issues/3) | Masking interrupts prevented a timer reset during the observation window. A virtual watchdog reset the guest. Slot selection depended on retained state | Existing evidence of the counter state at cold handoff, the reset cause, the slot actually used, or a completed Android boot |

Partial observations are welcome. Please include the model, build, environment and any human intervention. Share links or redacted summaries. Keep normal trust checks intact. No changes to a device, induced faults or new flashing tests are needed. Please omit keys, identifiers, full logs, proprietary components and images.

## Kernel results

Target profile `macos-27.3-26C5035r`. The eight-character identifiers are SHA-256 prefixes of the indicated files.

| Input or test | Observed outcome |
|---|---|
| Standalone XNU `7280c884`, QEMU virt with 8 GiB and 10 vCPUs | Three of five breakpoints fired in order, scan → trust-cache initialization → panic. Neither registration function was hit. Both pointers were null at all three stops. The panic was `image4 interface not available @kern_trustcache.c:592` |
| Relink the same open object files | The original flags reproduced `.noctf` file `9b3db427`. Two links using the [collection options](https://github.com/UniXNU/UniXNU/blob/32f40716dffe7b051b6412dc8330e80bb00a63ca/patches/xnu-12377/arm64e-threaded-starts.patch#L8-L18) produced identical `MH_EXECUTE` files `06778762`, with 451,958 split-segment records and 117,457 chained fixups |
| Synthetic outer and inner headers on blank pages | The unmodified [DarwinBoot parser](https://github.com/UniXNU/DarwinBoot/blob/e27fa7b0708023282b7bc9850e2b913efe96b51c/DarwinBootPkg/Driver/DarwinBoot.c#L236-L284) found the same entry PC and rejected all 10 malformed controls. This test only exercised the layout |
| First QEMU fileset built from the intermediate file and a non-executable layout marker | Reached `vm_page_bootstrap` and stopped at `FIPS Kernel POST Failed (-2074)! @corecrypto_kext.c:342` before reaching Image4. Repeat control `4b0ef324` stopped at the same point |
| Fileset `27c62a11` built with normal finalization, 26,083,328 bytes | Reached `Loading security extensions.`, then scan → trust-cache initialization → `kern_trustcache.c:592`. Neither registration breakpoint fired. Both interface pointers remained null at the observed stops |

The fileset and standalone tests lack the actual AppleImage4 and AMFI extensions. This is a baseline for comparison with an authorized environment containing the providers. The new name check accounts for 91 members as 82 indexed files, seven kernel resources and two configuration-only members. Names alone cannot establish ABI compatibility or successful startup. See [XNU extension discovery](https://github.com/apple-oss-distributions/xnu/blob/ac9718fb1af618d5ce8678d0dc6e8a58f252216f/libsa/bootstrap.cpp#L505-L557).

## Reset before the menu and return to slot A

We stopped the same lab firmware before the boot menu on QEMU 8.2.2 AArch64 virt. These elapsed times were measured on the host. They do not predict hardware timeouts.

| Interrupts | Independent i6300esb model | Observation |
|---|---|---|
| Enabled | Off | Timer callback, guest reset and second entry after 30.063 s |
| Masked | Off | No reset during 33.012 s |
| Masked | On | `WATCHDOG` → `RESET` → second entry after 1.302 s |

A separate set of 33 pre-menu cases had 25 early stops, five reset requests observed at EL3 and three arrivals at the firmware entry point. In eight exception cases we saw six PSCI reset requests. The sets overlap. A request alone does not demonstrate recovery.

Three fault cases selected A on re-entry when the simulated slot record survived. With that record lost, the result was unknown. A separate control selected B again when B remained bootable. None of these cases touched physical storage or booted Android. [Standalone controls](experiments/README.md) show how identical reset events can accompany different execution markers.

### Read-only stock observations

- Both the current and next slots were A. The four `boot` and `init_boot` partition hashes across A and B matched their respective previous readings. The two `vendor_boot` headers agreed on the load addresses. The device-tree reservation exactly matched the 490,411-byte running tree. B's `init_boot` ramdisk was 298,617 bytes larger than A's. B's runtime bootconfig tail is unknown.
- The current **warm reboot** interval contained 17,699 bytes and 197 timestamped entries. It recorded two watchdog pauses and no subsequent resume message. Android reported a 32,764 Hz WDT0 counter clock and `?` for hardware enable. The counter state at cold handoff remains unknown.
- [Xiaomi’s driver](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/99a9aff00a2856f065954672660bd0fe0ad0a064/xring-modules/drivers/wdt/dw_wdt.c#L242-L290) treats enabling and unpausing separately. [Mu firmware](https://github.com/microsoft/mu_basecore/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/MdeModulePkg/Core/Dxe/DxeMain/DxeMain.c#L789-L816) requests timer shutdown before checking the memory map key on the first exit from boot services. Independent coverage during that interval remains unverified.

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

## Earlier firmware and standalone QEMU results

The separate hardware-target build produced a 4 MiB UEFI firmware image with `PcdViolinQemuTest=0` and a 3.75 GiB memory window. It has not been tested on the tablet. A timed reset alone cannot establish that Android will boot again.

The 10-vCPU simulation used a 3 GiB XNU window **within** a 3.75 GiB UEFI window. The test stub passed 10 handoff checks. The snapshot probe produced 23 expected stops and 3 handoffs across 26 cases. It repeated the earlier 23 cases from the 3 GiB UEFI run with identical outcomes, including two synthetic handoffs. Three new cases tested the Android snapshot.

| Input | Result |
|---|---|
| Unmodified runtime FDT | Stopped with `UNRESOLVED_DYNAMIC` |
| Deliberate overlap | Stopped with `FIXED_OVERLAP` |
| Replay using this boot's measured allocations | Reached the handoff stub with `SIM_WINDOW_CLEAR` |

The third probe moved the check ahead of BootShim's handoff record write. It repeated 25 of the 26 cases, dropped the check that requires an existing handoff record, and added six entry checks. **28 of 31 cases stopped as expected and 3 reached the stub.** Eight selected marker locations were intact before and after the check in 30 cases. One deliberately corrupted marker was detected in the remaining case. This samples specific locations only.

We checked the volume header checksum and 34 internal files of the hardware-target firmware. The file excludes BootShim and the emulated early check. Booting Android again also depends on a separate slot-return application.

For `macos-27.3-26C5035r`, direct and Android v4 round-trip tests of the source-built Darwin 25.5.0 kernel both stopped at `image4 interface not available @kern_trustcache.c:592`. The build skipped extension prelinking. The separate inventory of 73 dependencies (72 executable entries and one configuration-only entry) does not establish runtime registration. [UniXNU #458](https://github.com/UniXNU/UniXNU/issues/458) describes a later failure.

### Static symbol check

The 73 listed components expand to 91 with dependencies. [XnuPrelink](https://github.com/UniXNU/XnuPrelink/blob/0ac4483f0ae82dda136c6fb831e43ddeb7924c30/fileset_names.py#L92-L154) found no unmatched kernel targets by name for AppleImage4, AMFI or corecrypto. Two distinct targets in the selected set remained unmatched, both referenced by FairPlayIOKit. Across the full collection, 3,430 function matches plus 287 data matches and 139 unmatched targets account for 3,856 targets. These results establish neither ABI compatibility nor the cause of the panic. Loading the actual providers and registering their interfaces remain unverified.

## Compare results

Run `python check.py` with Python 3.9+ to check the three included JSON files for consistent totals, distinct kernel inputs, event order, reset outcomes and slot selection. The checker performs no device or simulator tests. See the [reproduction notes](experiments/README.md) to rerun the 13 QEMU and three host callback controls. See the [pinned source references](README.md#参考版本) for context.

We welcome aggregate results from 8, 12 and 16 GB models. Do all six pools still land in Bank 2 across cold boots on other 8 GB tablets? Please share the OS build, capacities, test environment and per-bank totals in [issue #1](https://github.com/a573364948/violin-macos-8gb/issues/1). Omit identifiers, raw device trees, full logs, firmware, backups and system images.
