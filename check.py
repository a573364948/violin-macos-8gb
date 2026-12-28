"""Cross-check the published sample only. No device, firmware or network access."""
import json
from pathlib import Path

MIB = 1 << 20


def require(condition, why):
    if not condition:
        raise ValueError(why)


def interval(pair):
    a, b = (int(item, 16) for item in pair)
    require(0 <= a < b <= 1 << 64, "Invalid physical interval")
    return a, b


def check(data):
    banks = [interval(x) for x in data["physical_banks_exclusive"]]
    require([b - a for a, b in banks] == [n << 30 for n in (3, 4, 1)], "Bank sizes")
    require(all(left[1] <= right[0] for left, right in zip(banks, banks[1:])), "Bank overlap")
    guards = {}
    for i in (1, 2):
        a, b = interval(data[f"bank{i}_guard_exclusive"])
        require(b == banks[i][1] and b - a == 8192, "Bank tail guard")
        guards[i] = a
    qemu = data["qemu_only"]
    lo, hi = interval(qemu["uefi_window_exclusive"])
    xlo, xhi = interval(qemu["xnu_window_exclusive"])
    require(banks[1][0] <= lo <= xlo < xhi <= hi <= guards[1], "Window or guard conflict")
    require(hi - lo == qemu["uefi_bytes"] == 3840 * MIB, "UEFI size")
    require(xhi - xlo == qemu["xnu_bytes"] == 3072 * MIB, "XNU size")
    print("RAM 3 + 4 + 1 GiB | QEMU windows 3840 / 3072 MiB | Bank 1 tail guard 8 KiB")

    pools = data["android_cma_one_boot"]
    require(len(pools) == len({p["pool"] for p in pools}) == 9, "Pool count or duplicate")
    totals = [0, 0, 0]
    for p in pools:
        require(p["bank"] in range(3) and p["MiB"] > 0, "Invalid pool")
        totals[p["bank"]] += p["MiB"]
    require(totals == [224, 0, 656] and sum(p["bank"] == 2 for p in pools) == 6, "CMA split")
    print(f"One Android boot | CMA by bank {totals} MiB | total {sum(totals)} MiB")

    lu = data["lu2"]
    ud = lu["userdata"]
    require(0 <= ud["first_lba"] <= ud["last_lba"] < lu["blocks"], "LBA out of range")
    require(lu["block_bytes"] == 4096 and lu["boot_b_bytes"] == 96 * MIB, "Block or boot size")
    size = (ud["last_lba"] - ud["first_lba"] + 1) * lu["block_bytes"]
    require(size == ud["bytes"] == 251320532992, "Inclusive LBA arithmetic")
    print(f"userdata {size:,} bytes ({size / (1 << 30):.2f} GiB) | boot_b 96 MiB")
    second = data["second_readback"]
    require(second["second_usb_read_bytes"] == lu["boot_b_bytes"], "USB readback length")
    require(len(second["pc_buffer_tests"]) == 5 and all(second["pc_buffer_tests"].values()),
            "PC buffer test summary")
    require(not second["recovery_on_tablet_tested"] and not second["partition_write"],
            "Readback test scope")

    probe = data["earlier_probe"]
    rows = probe["cases"]
    require(probe["uefi_window_MiB"] == 3072 and len(rows) == 23, "Original probe scope")
    require(len({r["case"] for r in rows}) == 23, "Duplicate probe case")
    require(all(r["stub_reached"] == (r["result"] == "SIM_WINDOW_CLEAR") for r in rows),
            "Probe result mismatch")
    require({r["case"] for r in rows if r["stub_reached"]} == {"control", "end_at_base"},
            "Unexpected handoff")
    print("Earlier 3 GiB probe | 21 stops and 2 synthetic handoffs")
    latest = data["snapshot_probe"]
    require(latest["uefi_window_MiB"] == 3840, "New probe window")
    require(latest["repeated_cases_with_same_results"] == len(rows), "Repeated cases")
    extra = latest["additional_cases"]
    require([(r["case"], r["result"], r["stub_reached"]) for r in extra] == [
        ("android_unmodified", "UNRESOLVED_DYNAMIC", False),
        ("android_collision", "FIXED_OVERLAP", False),
        ("android_snapshot", "SIM_WINDOW_CLEAR", True),
    ], "Android replay cases")
    print("3.75 GiB snapshot probe | 23 stops and 3 handoffs including 1 snapshot replay")
    early = data["pre_handoff_probe"]
    common = [r for r in rows + extra if r["case"] != early["excluded_case"]]
    require(len(common) == early["repeated_cases_with_same_results"] == 25,
            "Pre-handoff repeated case count")
    combined = common + early["additional_cases"]
    require(early["qemu_only"] and early["marker_locations"] == 8 and
            early["excluded_case"] == "handoff" and len(combined) == 31 and
            len({r["case"] for r in combined}) == 31 and
            sum(r["stub_reached"] for r in combined) == 3, "Pre-handoff case summary")
    print("Pre-handoff probe | 28 stops and 3 handoffs | 8 sampled locations")
    combined_boot = data["combined_qemu"]
    cases = combined_boot["cases"]
    require(len(cases) == 3 and not combined_boot["boot_passed"] and
            not combined_boot["desktop_verified"], "Combined run scope")
    for run, probe_row in zip(cases, extra):
        require(run["case"] == probe_row["case"] and run["probe"] == probe_row["result"]
                and run["xnu_entered"] == probe_row["stub_reached"], "Combined handoff")
        expected = ("kernel_panic_image4_before_registration" if run["xnu_entered"]
                    else "halt_before_handoff")
        require(run["outcome"] == expected, "Combined run outcome")
    print("Combined QEMU runs | 2 early stops and 1 XNU Image4 panic")
    static = data["static_name_check"]
    full = static["full_collection"]
    require(static["listed_components"] == static["executable_entries"] +
            static["configuration_only"], "Component inventory")
    require(full["functions_matched"] + full["data_matched"] + full["missing"] ==
            full["kext_targets"], "Full collection totals")
    require(sum(static["unmatched_by_selected_referrer"].values()) ==
            static["unmatched_targets_in_selection"] == 2, "Single-referrer sample")
    print("Static check | 73 listed components, 91 with dependencies, 2 unmatched targets")
    print("Snapshot arithmetic only. Boot and recovery are unverified.")


if __name__ == "__main__":
    check(json.loads(Path(__file__).with_name("measurements.json").read_text(encoding="utf-8")))
