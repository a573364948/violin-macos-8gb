# 菜单前卡死能否自动恢复？ / Early reset controls

[中文记录](../README.md) · [English report](../README.en.md) · [提供已有实测 / Contribute evidence](https://github.com/a573364948/violin-macos-8gb/issues/3)

**看到复位事件后，还要看程序有没有从入口重新执行。** 这里的两组对照只需电脑。在 QEMU 里删去重新加载入口的条件后，仍能看到相同的 `RESET`，但第二次入口标记消失。另一组测试说明，定时器到期后，回调可能还在排队。

**A reset event alone cannot prove re-entry.** The pair below produces the same QEMU event with different execution markers. The second experiment shows that a timer can expire while its callback is still pending.

## 复测 / Reproduce

在仓库根目录运行。两组脚本相互独立，都将 JSON 写到标准输出。请保留 Python 的断言检查。测试没有平板输入、系统镜像、联网步骤或真实槽位，不能复现 XNU 启动和完整固件测试。

Run either script from the repository root, without Python optimization flags. Both print JSON to stdout. No tablet, system image, network access or real slots are involved. The full firmware and XNU runs summarized in the main report are separate experiments.

### 1. QEMU · 13 cases

Linux x86-64 · Python 3.9+ · `qemu-system-aarch64` 8.2.2 with TCG · Clang with an AArch64 target · `llvm-objcopy` · `/dev/shm`. 最大一项配置 7 GiB 虚拟机内存。The largest case configures 7 GiB of guest RAM.

```sh
python3 -B experiments/qemu_proof.py
```

[脚本 / Script](qemu_proof.py) · [参考输出 / Reference output](qemu_results.json) · [QMP events](https://github.com/qemu/qemu/blob/v8.2.2/qapi/run-state.json#L193-L212) · [SBSA watchdog](https://github.com/qemu/qemu/blob/v8.2.2/hw/watchdog/sbsa_gwdt.c#L193-L218)

| 场景 / Cases | 观察 / Observation |
|---|---|
| `icc_none`, `icc_gic2` | 读 `ICC_SRE_EL1` 触发异常。The register read traps. |
| `icc_gic3_1`, `icc_gic3_10` | 两种 CPU 数均返回 7。Both CPU counts return 7 in this model. |
| `smc_reset` | 来宾复位，出现第二次入口标记。Guest reset, marker `0xcdef`. |
| `smc_no_loader` | 同样的复位事件，只保留首次标记。Same event, only `0xabcd`. |
| `smc_no_reboot` | QEMU 退出。`SHUTDOWN`, exit code 0. |
| `smc_disabled` | EL3 收到请求，未复位。SMC reaches EL3 without a reset. |
| `spin_host_reset` | 主机发起的复位可区分。Host-initiated reset has `guest=false`. |
| `sbsa_idle`, `sbsa_feed` | 未启动或持续喂狗，观察期内均未复位。No reset during either observation window. |
| `sbsa_expire` | `WATCHDOG` → `RESET` → `0xcdef`. |
| `sbsa_expire_no_reboot` | `WATCHDOG` → `SHUTDOWN`. |

这里用 `sbsa-ref` 虚拟看门狗。首页的 DXE 时间对照另用 i6300esb。两种模型都无法给出玄戒 O1 的硬件状态或超时时间。

The `sbsa-ref` watchdog here differs from the i6300esb used for the DXE timing comparison. Neither model establishes XRING O1 hardware state or timing.

### 2. Mu DXE · 3 cases

准备好本地可信的 [Mu Basecore 源码仓库](https://github.com/microsoft/mu_basecore/tree/cfb93724a06ff86ff5ba971413368a7809ee42a5)，需包含链接指定的 Git 提交。脚本用 `git show` 读取两个源文件，提取优先级相关函数，在电脑上编译和运行。

Use a trusted local Git checkout containing the pinned Mu commit, Python 3.9+, Git and a host C compiler available as `cc`. Replace the example path with your checkout. The harness reads the pinned sources using `git show`.

```sh
python3 -B experiments/dxe_tpl_proof.py --mu /path/to/mu_basecore
```

[脚本 / Script](dxe_tpl_proof.py) · [参考输出 / Reference output](dxe_tpl_results.json) · [Mu CoreRestoreTpl](https://github.com/microsoft/mu_basecore/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/MdeModulePkg/Core/Dxe/Event/Tpl.c#L119-L148)

模拟中断返回到优先级 4 时，级别 8 的回调立即执行。返回到 8 或 16 时，回调排队，降到 4 才执行。三种情况各执行一次。用到 Mu 的 `CoreRaiseTpl` 和 `CoreRestoreTpl`，中断和事件分发由测试程序模拟。

The priority-8 callback runs on return to priority 4. On return to 8 or 16 it remains queued until the priority drops to 4. Each case delivers exactly one callback. We compile Mu’s `CoreRaiseTpl` and `CoreRestoreTpl` with simulated interrupts and event dispatch.

比较时先看事件顺序、标记和回调次数。编译器版本或换行格式变化可能改变摘要。Compare events, markers and counts first. Toolchain versions and line endings can affect digests.
