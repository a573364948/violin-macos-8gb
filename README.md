# 小米平板 7S Pro 8 GB 版 · macOS 移植记录

[English](README.en.md) · [测量数据](measurements.json) · [离线核对](check.py) · [同机型交流](https://github.com/a573364948/violin-macos-8gb/issues/1)

**2026-12-28 21:12（北京时间）｜小米平板 7S Pro 12.5，8 GB + 256 GB，玄戒 O1，`violin` / `O81A`**

我们在一台平板的 Android 系统内核对了内存和分区，在 QEMU 中运行了自编译的 XNU 内核。**平板尚未冷启动这套 UEFI 或 XNU，也没有进入 macOS 桌面。** 这里发布测量结果和复算工具，不提供刷机包。

**最新联测**　把引导前检查和自编译 XNU 串在同一次 QEMU 启动中，回放实测内存分配时能进入 XNU，随后仍在 Image4 接口注册前崩溃。未改动的运行时设备树和人为冲突两组输入都在交接前停止。

上游资料写的「8 GiB XNU 窗口」，能否直接用于总内存只有 8 GiB 的平板？

**不能直接套用。** 上游的 [板级配置](https://github.com/liang1228/UniXNU-violin/blob/a098e1f93b9424e20e7449a4d91c9d0248af3c5b/board.toml) 从第二段内存起点划出 11.75 GiB 给 UEFI。我们这台平板的第二段总共只有 4 GiB，末尾还有 8 KiB 保护区。

## 真机与模拟器分别做到了哪一步

| 环境 | 已核实的结果 | 还缺什么 |
|---|---|---|
| 真机 Android 17，`OS4.0.6.0.XOTCNXM` | 运行时设备树中有 46 个保留区节点。取得 9 个连续内存分配池（CMA）的位置和大小 | 多次冷启动后分配是否相同 |
| 真机 Android 内运行 ARM64 检查程序 | 单看设备树，6 个池的位置待定。加入本次分配记录后，3.75 GiB 候选窗口未发现冲突 | Android 启动后的分配结果无法证明下次固件交接时的布局 |
| 真机存储 | 主备 GPT 的表头和条目校验通过，80 个分区项一致。`boot_b` 全长 96 MiB，读回、备份和已核验的原厂镜像一致 | 自定义引导失败后返回 Android 的全过程未实测 |
| 电脑交叉编译，玄戒 O1 硬件目标 | 已生成 4 MiB UEFI 固件，`PcdViolinQemuTest=0`，配置内存为 3.75 GiB | 尚未上机。[定时复位](https://github.com/liang1228/uefi-violin/blob/3d3c271134112473363ab51a3f62996f451a2383/Platforms/Xiaomi/ViolinPkg/Drivers/ViolinAutoResetDxe/ViolinAutoResetDxe.c#L32-L43) 不保证下次能回到 Android |
| 电脑 QEMU，10 个虚拟 CPU | 3.75 GiB UEFI、3 GiB XNU 配置编译完成。测试程序通过 10 项交接检查 | 交接检查未覆盖真实 UFS、屏幕或触控 |
| 电脑 QEMU，真实 XNU | 直接加载和 Android v4 封装再解包两条路径均进入 Darwin 25.5.0，随后在同一处崩溃 | Image4 接口注册、后续服务和用户空间启动均未通过 |

## 这台样机的内存

地址区间采用左闭右开形式，右端地址不属于该区间。表内 CMA 只记录一次 Android 启动。

| 内存段 | 起始地址 | 结束地址（不含） | 容量 | CMA |
|---|---|---|---:|---:|
| Bank 0 | `0x0` | `0xC0000000` | 3 GiB | 224 MiB |
| Bank 1 | `0x100000000` | `0x200000000` | 4 GiB | 0 MiB |
| Bank 2 | `0x800000000` | `0x840000000` | 1 GiB | 656 MiB |

最容易误读的是第三段的 **656 MiB**。这 6 个池在设备树中只给出了大小和允许分配的范围。允许范围与第二段相交，但本次 Linux 实际把它们全部放在第三段。加上第一段的 224 MiB，合计 880 MiB。第二段 CMA 为零也不代表整段都可用。

模拟器中的 UEFI 窗口为 `[0x100000000, 0x1F0000000)`，XNU 窗口为 `[0x100000000, 0x1C0000000)`。两者有包含关系，容量不能相加。实际启动必须重新检查固件传入的设备树、保留表、引导数据和栈的占用。

## 存储容量也影响适配

本机 LU2 的逻辑块大小为 4096 字节。`userdata` 首尾 LBA 为 3,138,056 和 64,495,607，**两端都计入**，共 251,320,532,992 字节，约 234.06 GiB。上游配置的末尾 LBA 为 129,089,527，超出本机 LU2。

上游 [Stage 8D 实机脚本](https://github.com/liang1228/UniXNU-violin/blob/a098e1f93b9424e20e7449a4d91c9d0248af3c5b/scripts/stage8d/run_live_stage8d.py#L130-L207) 会检查约 364.44 GiB 处的存储内容，随后还有写分区和切槽操作。等待 Android 返回超时会提前退出。请勿把它当作通用备份工具或自动恢复保证。

**B 槽复核。** 第二次从平板完整读回 `boot_b`，100,663,296 字节与两份备份及已校验的原厂镜像逐字节一致。恢复演练只在电脑内存中进行。截断、改动和不完整复制都被识别，完整复制后内容一致，相邻块未变化。这次复核未写入平板分区、重启或切槽。

## 怎样理解测试结果

**最新一轮把检查提前到 BootShim 写入交接记录之前。** QEMU 中的 31 个场景均符合预期，28 个停止，3 个进入交接测试程序。检查程序在 8 处预放标记，覆盖固件、日志、交接记录和载荷区域。30 个场景的标记在检查前后都完整，另 1 个故意破坏标记的场景被识别并停止。这项检查只覆盖选定位置。

| QEMU 测试 | 场景数 | 按预期停止 | 进入交接程序 |
|---|---:|---:|---:|
| 3 GiB 初始窗口 | 23 | 21 | 2 |
| 3.75 GiB，加入 Android 数据 | 26 | 23 | 3 |
| 3.75 GiB，提前到交接记录写入前 | 31 | 28 | 3 |

三轮复用了相同场景，不能累计为独立测试次数。最后一轮去掉了还没有交接记录时无法执行的 1 项检查，增加 6 项入口异常测试。3 个进入交接程序的场景里，2 个是人工对照，1 个是实测数据回放。下表列出后两轮共同使用的 Android 相关输入。

| QEMU 输入 | 引导前检查 | 使用交接测试程序 | 另行换成自编译 XNU 联测 |
|---|---|---|---|
| 未改动的 Android 运行时设备树 | `UNRESOLVED_DYNAMIC` | 缺少位置，停止 | 交接前停止 |
| 人工构造的内存冲突 | `FIXED_OVERLAP` | 检出冲突，停止 | 交接前停止 |
| 加入本次 Android 分配位置的副本 | `SIM_WINDOW_CLEAR` | 进入测试程序 | 进入 XNU，Image4 报错 |

硬件目标的 4 MiB 固件已核对固件卷头校验和及 34 个内部文件。这个文件本身**不含 BootShim 和上述模拟器检查**。定时复位依赖 UEFI 定时服务，返回 A 槽还需要单独的 [ViolinAndroidReturn](https://github.com/liang1228/uefi-violin/blob/3d3c271134112473363ab51a3f62996f451a2383/Platforms/Xiaomi/ViolinPkg/Applications/ViolinAndroidReturn/ViolinAndroidReturn.c#L21-L48) 程序。早期卡死后的恢复路径尚未验证。

目标配置为 `macos-27.3-26C5035r`。目前实际执行的是跳过原版扩展预链接的自编译内核。两条路径均输出：

```text
Darwin Kernel Version 25.5.0
image4 interface not available @kern_trustcache.c:592
```

### Image4 排查进度

使用 [XnuPrelink 的名称配对工具](https://github.com/UniXNU/XnuPrelink/blob/0ac4483f0ae82dda136c6fb831e43ddeb7924c30/fileset_names.py#L92-L154) 对照本次启动的内核后，AppleImage4、AMFI 和 corecrypto 三者引用的内核目标按名称均能配对。还需分别验证二进制接口、实际载入和运行时注册。

| 统计范围 | 结果 |
|---|---|
| 配置清单直接列出的 73 个组件 | 72 个有可执行条目，1 个只有配置 |
| 包含依赖的 91 个组件 | 2 个目标按名称未配对，引用方都是 FairPlayIOKit |
| 完整内核集合 | 共 3,856 个目标，匹配 3,430 个函数和 287 个数据目标，139 个未配对 |

以上三行统计范围不同。不能由 2 个未配对目标推断本次崩溃原因。上游 [#458](https://github.com/UniXNU/UniXNU/issues/458) 讨论的是更晚的服务启动错误，和这里的报错需要分开定位。

## 复算与交流

下载仓库后，在目录中运行 `python check.py`。只需要 Python 3.9 或更高版本，脚本仅读取旁边的 JSON。它核对内存区间、CMA 汇总、分区容量、三轮测试计数和符号统计，不连接平板，也不重跑模拟器。

欢迎在 [Issues](https://github.com/a573364948/violin-macos-8gb/issues) 分享其他 8 GB、12 GB、16 GB 样机的对照结果。最想知道的是，**8 GB 版在不同冷启动中，是否仍将这 6 个池全部分配到 Bank 2？** 请附系统版本、内存与存储规格、测试环境、各段容量和 CMA 汇总即可。请勿上传序列号、账号、原始设备树、完整日志、分区备份、固件或系统镜像。

## 参考版本

- [UniXNU 主仓库](https://github.com/UniXNU/UniXNU/tree/32f40716dffe7b051b6412dc8330e80bb00a63ca) · [violin 板级移植](https://github.com/liang1228/UniXNU-violin/tree/a098e1f93b9424e20e7449a4d91c9d0248af3c5b) · [uefi-violin](https://github.com/liang1228/uefi-violin/tree/3d3c271134112473363ab51a3f62996f451a2383)
- [小米公开的 O1 保留区定义](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/99a9aff00a2856f065954672660bd0fe0ad0a064/xring-dts/O1/soc/xring_o1_reserved_memory.dtsi) · [Mu-XringO1 的动态内存解析](https://github.com/ayyy7128/Mu-XringO1/blob/d2056215c99dee6fc2facd9a0a2dd2490889603b/Silicon/Xring/O1Pkg/Include/O1DynamicRam.h)
- [小米平板 6S Pro 的内存交接记录](https://github.com/UniXNU/UniXNU-sheng/blob/68e4e530477c6629341bcb4603cd3306bd337d9f/reports/macos27-abl-memory.md)仅供比较，两台设备使用不同芯片。

独立测试记录。感谢上游维护者公开代码和实测资料。
