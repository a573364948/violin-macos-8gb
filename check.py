"""Cross-check the published sample only. No device, firmware or network access."""
import csv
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
    check_relink(data["xnu_relink"], static)
    check_recovery(data["qemu_recovery"])
    check_tablet(data["stock_observations"], data["verification_limits"])
    check_experiments(Path(__file__).resolve().parent / "experiments")
    print("Published records are consistent. This check does not boot anything.")


def check_relink(study, static):
    run = study["observed_standalone"]
    events = run["events"]
    require([e["event"] for e in events] == ["scan", "trust_cache_init", "panic"] and
            all(e["pointers_non_null"] == {"_img4if": False, "_amfi": False} for e in events)
            and not run["interface_registered"] and not run["actual_providers_present"]
            and run["security_checks_unchanged"], "Register trace")
    link = study["relink_same_open_objects"]
    require(len({run["sha256_prefix"], link["control_noctf_sha256_prefix"],
                 link["candidate_sha256_prefix"]}) == 3, "Mixed input identities")
    require(link["original_flags_reproduce_noctf"] and link["old_link_missing_both"] and
            link["two_links_identical"] and link["has_LC_SEGMENT_SPLIT_INFO"] and
            link["has_LC_DYLD_CHAINED_FIXUPS"] and link["cpu_page_bytes"] == 4096 and
            link["chain_page_bytes"] == [4096] and link["imports_count"] == 0, "Link metadata")
    require(sum(link["relocation_kinds"].values()) == link["split_count"] == 451958 and
            link["chained_fixup_count"] == 117457, "Relocation counts")
    require(not any(link[k] for k in ("collection_generated", "includes_proprietary_kexts",
                                      "executed_during_link_test")), "Link test scope")
    first = study["first_open_fileset_run"]
    require(first["inner_input_sha256_prefix"] == link["candidate_sha256_prefix"] and
            first["format"] == "MH_FILESET" and first["vm_page_bootstrap_seen"] and
            first["panic"] == "FIPS Kernel POST Failed (-2074)!" and
            first["location"] == "corecrypto_kext.c:342" and not first["image4_panic_seen"]
            and not first["actual_provider_extensions_present"] and not first["physical_boot"],
            "Initial open fileset trace vs. standalone trace")
    comparisons = study["open_fileset_comparison"]
    control, final = comparisons["intermediate_control"], comparisons["finalized"]
    require(control["terminal"] == first["location"] and final["terminal"] == run["terminal"]
            and control["inner_input_sha256_prefix"] == first["inner_input_sha256_prefix"]
            and control["fileset_sha256_prefix"] != final["fileset_sha256_prefix"]
            and control["inner_input_sha256_prefix"] != final["inner_input_sha256_prefix"]
            and control["events"] == events[-1:] and final["events"] == events,
            "Two filesets have distinct inputs and the expected stopping points")
    for completed, row in [(False, control), (True, final)]:
        require(row["kind"] == "MH_FILESET" and row["size"] == 26083328
                and row["source_chain_count"] == link["chained_fixup_count"]
                and row["page_size"] == link["cpu_page_bytes"]
                and row["source_finalized"] is completed
                and row["loading_security_extensions_message"] is completed
                and all(row[k] for k in ["same_entry", "parser_ok", "source_only",
                                         "empty_executable_extensions", "boot_payload_readback"])
                and not any(row[k] for k in ["registered", "apple_collection_used", "physical_boot"]),
                "Open fileset scope")
    print("QEMU open fileset | initial POST -2074, finalized input reaches Image4 panic")
    names = study["name_check_on_relinked_input"]
    require(not names["old_pairings_reused"] and not names["abi_verified"] and
            not names["runtime_verified"], "Static check scope")
    require(names["closure_members"] == static["selected_including_dependencies"] ==
            names["indexed_files"] + names["kernel_resources"] + names["codeless_personalities"],
            "Dependency accounting")
    require(names["unmatched_by_selected_referrer"] == static["unmatched_by_selected_referrer"]
            and names["unmatched_for_three_providers"] == static["provider_unmatched"]
            and not any(static["provider_unmatched"].values()), "Name comparison")
    shape = study["darwinboot_blank_page_projection"]
    require(shape["page_bytes"] == link["cpu_page_bytes"] and shape["accepted"] and
            shape["same_pc"] and not shape["actual_collection_built"] and
            len(shape["rejected_controls"]) == len(set(shape["rejected_controls"])) == 10,
            "Synthetic header controls")
    print("Open XNU | 451,958 split records, 117,457 fixups | 10 invalid headers rejected")


def check_recovery(q):
    pre = q["before_menu"]
    require(pre["cases"] == 33 == pre["reached_firmware_entry"] +
            pre["reset_requests_at_el3"] + pre["early_refusals"], "Pre-menu trials")
    requests = q["exception_psci_requests"]
    require(len(requests) == 8 and sum(requests.values()) == 6, "PSCI request counts")
    trials = q["dxe_same_lab_firmware"]
    timer = trials["DXE_before_BDS"]
    masked = trials["DXE_interrupts_masked_no_watchdog"]
    wdt = trials["DXE_interrupts_masked"]
    require(timer["registered_timer_expired"] and timer["psci_handled"] and
            not timer["model_watchdog_armed"] and timer["qmp"] == ["guest-reset"],
            "UEFI timer positive control")
    require(not masked["qmp"] and masked["reset_vector_entries"] == 1 and
            not masked["model_watchdog_armed"] and not masked["registered_timer_expired"] and
            masked["host_elapsed_s"] > timer["host_elapsed_s"] >= 30, "Masked control window")
    require(wdt["model_watchdog_armed"] and not wdt["registered_timer_expired"] and
            not wdt["psci_handled"] and wdt["qmp"] == ["watchdog", "guest-reset"] and
            all(x["reset_vector_entries"] == 2 for x in [wdt, timer]), "Virtual watchdog")
    control = q["volatile_slot_control"]
    require(len(control) == 7 and control["hang_B_not_inhibited"]["selection"] == "B" and
            control["hang_no_timer"]["entries"] == 1, "Alternate slot outcome")
    joined = q["joined_fault_and_second_entry"]
    require(len(joined) == 6 and sum(r["reset_observed"] for r in joined.values()) == 4,
            "Joined trials")
    for name, row in joined.items():
        require(row["entries"] == 1 + int(row["reset_observed"]), "Entry count")
        if name.startswith("exception_"):
            require(row["reset_observed"] and row["memory_survived"] and
                    row["model_selection"] == "A", "Retained model state")
        elif name == "lost_status":
            require(row["reset_observed"] and not row["memory_survived"] and
                    row["model_selection"] == "unknown", "Lost model state")
        else:
            require(not row["reset_observed"] and row["model_selection"] is None, "Guard stop")
    require(q["synthetic_B_config"] and q["assumed_watchdog"] and
            not q["physical_storage"] and not q["actual_android_started"], "Simulation scope")
    print("QEMU | timer, masked IRQ, independent watchdog and slot-selection controls")


def check_tablet(stock, limits):
    require(stock["current_slot"] == stock["next_active_slot"] == "A" and
            stock["boot_and_init_boot_hashes_unchanged"] == 4, "Stock device snapshot")
    ring = stock["warm_boot"]
    rows = ring["time_us_since_firmware_start"]
    times = [t for _, t in rows]
    pauses = [t for label, t in rows if label == "wdt_pause"]
    require(times == sorted(times) and len(pauses) == 2 and
            dict(rows)["osloader"] - pauses[-1] == ring["pause_to_osloader_us"] and
            "explicit_warm_boot" in dict(rows) and ring["current_interval_scanned_to_end"]
            and ring["wdt_resume_mentions"] == 0 and ring["wdt_enabled_at_kernel_entry"] is None,
            "Warm-boot timeline")
    warm = stock["warm_handoff_comparison"]
    sizes = warm["init_boot_ramdisk_bytes"]
    require(warm["slot_header_addresses_agree"] and warm["kernel_start_matches_android"]
            and warm["fdt_start_matches_reservation"] and warm["fdt_reservation_bytes"] ==
            warm["running_fdt_bytes"] == 490411, "Warm boot header and FDT sizes")
    require(sizes["B"] - sizes["A"] == warm["B_minus_A_bytes"] == 298617 and
            not warm["raw_bootconfig_tail_measured"] and warm["B_tail_unknown"]
            and not warm["cold_handoff_observed"], "Per-slot ramdisks and handoff scope")
    clk = stock["android_clock_snapshot"]
    require(clk["counter_clock_hw_enable"] == "?" and not clk["preboot_rate_measured"]
            and clk["applied_hardware_timeout_s"] is None and not clk["hardware_reset_proven"],
            "Unknown hardware state")
    require(all(limits[k] is False for k in ("actual_target_collection_present",
            "appleimage4_load_proven", "amfi_load_proven", "real_o1_watchdog_qualified",
            "native_cold_boot_verified", "real_B_to_A_verified", "device_modified", "flash_ready")),
            "Evidence limits changed")
    print("Tablet | stock A, warm-boot record only | no verified physical fallback")


def check_experiments(directory):
    q = json.loads((directory / "qemu_results.json").read_text(encoding="utf-8"))
    rows = {r["test"]: r for r in q["cases"]}
    require(len(rows) == len(q["cases"]) == q["cases_passed"] == 13 and
            all(r["pass"] for r in rows.values()), "QEMU reference controls")
    require(rows["smc_reset"]["events"] == rows["smc_no_loader"]["events"] and
            rows["smc_reset"]["marker"] == "0xcdef" and
            rows["smc_no_loader"]["marker"] == "0xabcd", "Reset vs. second entry")
    require([e[0] for e in rows["sbsa_expire"]["events"]] == ["WATCHDOG", "RESET"] and
            rows["sbsa_expire"]["marker"] == "0xcdef" and
            not rows["sbsa_feed"]["events"] and not rows["sbsa_idle"]["events"],
            "SBSA watchdog controls")
    tpl = json.loads((directory / "dxe_tpl_results.json").read_text(encoding="utf-8"))
    require([r["interrupted_tpl"] for r in tpl["cases"]] == [4, 8, 16] and
            [r["callback_on_irq_return"] for r in tpl["cases"]] == [1, 0, 0] and
            all(r["total_callbacks_after_restore_to_application"] == 1 for r in tpl["cases"]),
            "Mu priority controls")
    print("Reference outputs | 13 synthetic QEMU controls and 3 host priority cases")


def check_s9():
    path = Path(__file__).parent / "docs" / "s9-frames.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require([int(r["seconds"]) for r in rows] == list(range(0, 126, 5)), "S9 timeline")
    for run, expected in [(15, 8487), (23, 9393)]:
        frames = {int(r["seconds"]): int(r[f"run{run}_frames"]) for r in rows}
        steps = [(frames[t] - frames[t - 5], t) for t in range(5, 126, 5)]
        require(frames[0] == 0 and min(steps)[0] >= 0, "S9 counter reset")
        delta = frames[125] - frames[50]
        require(delta == expected, f"run{run} 75s delta")
        if run == 23:
            require(max(steps) == (667, 100), "run23 peak interval")
        print(f"S9 run{run} | 50-125s: {delta / 75:.2f} fps | best 5s: {max(steps)[0] / 5:.2f} fps")


if __name__ == "__main__":
    check(json.loads(Path(__file__).with_name("measurements.json").read_text(encoding="utf-8")))
    check_s9()
