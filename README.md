# 小米平板 7S Pro 8 GB 版 · macOS 移植记录

[English](README.en.md) · [测量数据](measurements.json) · [离线核对](check.py) · [可复测的 16 项对照](experiments/README.md)

## 2027-01-02 · 内屏切到 144 Hz，桌面 75 秒平均 125.24 帧/秒

8 GB 真机在 macOS 27.3 下从 120 Hz 切到 144 Hz，面板时序校准值为 **144.335 Hz**。同取第 50–125 秒，桌面帧计数从 run15 的 113.16 帧/秒升至 run23 的 **125.24 帧/秒**，最高 5 秒平均 133.40 帧/秒。较长的第 35–125 秒内，帧缓冲平均每秒翻转 112.44 次。

本轮限时 180 秒，结束后已核验恢复原厂 Android A。动态刷新率仍在开发，尚未验证长时间运行和无撕裂显示。暂无公开刷机包。

[真机记录与统计口径](docs/progress-2027-01-02.md) · [每 5 秒的累计帧数](docs/s9-frames.csv) · [参与开发 #4](https://github.com/a573364948/violin-macos-8gb/issues/4)

## 历史记录

## 2026-12-30 · 真机进入 Finder，欢迎一起开发

在 8 GB 版内屏上看到了 Finder 桌面，手指能打开“设置”。拖动和滚动仍有横条，系统会重启。5M 和 6A 试验后均已恢复原厂 Android A。6B 整帧暂存方案已通过离线测试，已发出真机试启动指令，效果待核实，暂无可刷包。

**[参与开发 #4](https://github.com/a573364948/violin-macos-8gb/issues/4)** · [真机记录与性能数据](docs/progress-2026-12-30.md) · [不用平板就能跑的 C++ 测试](experiments/stage6b/)

欢迎研究显示同步、GPU 调度或补充测试。

## 2026-12-29 更新 · [首次实机引导前的独立复核](docs/progress-2026-12-29.md)

已核对 Android A 冷热启动内存布局。B 槽有启动分区备份，但没有证据支持把 B 当作完整的 Android 救援系统。最小固件能请求复位，自身不会切回 A。**尚未在真机启动自编译固件，当前没有可刷包。** 详见新记录中的复位、选槽、回执与系统加载问题。下方保留 12 月 28 日的实验基线。

**2026-12-28（北京时间）｜小米平板 7S Pro 12.5，8 GB + 256 GB，玄戒 O1，`violin` / `O81A`**

自编译的 Darwin 25.5.0 内核已经能以 `MH_FILESET` 格式在 QEMU 里运行，补齐标准构建步骤后，已进入安全扩展加载，现停在 Image4 接口未注册。模拟器里还观察到，固件发出复位请求、程序再次进入、下一次选到 A 槽是三个可以分开验证的结果。

**真机仍运行原厂 Android。尚未在平板上启动自编译 UEFI 或 XNU，未验证故障后自动返回 Android，也没有进入 macOS 桌面。** 本仓库只提供脱敏结果和电脑端测试，无刷机包。

## 需要社区帮助的两个问题

| 问题 | 我们已看到 | 哪种资料最有帮助 |
|---|---|---|
| [#2 Image4 和 AMFI 注册](https://github.com/a573364948/violin-macos-8gb/issues/2) | 独立内核和完成标准构建的开源集合都进入了信任缓存初始化，两个接口指针均为空 | 同版本正常构建的检查记录，以及从发现扩展、启动到注册接口的事件顺序 |
| [#3 菜单前卡死后能否自动回 A 槽](https://github.com/a573364948/violin-macos-8gb/issues/3) | 屏蔽中断后，固件定时器没有触发复位。独立虚拟看门狗能复位，下一槽位取决于保留的状态 | 玄戒 O1 冷启动时的看门狗计数证据，或能区分复位原因、实际启动槽位及 Android 启动完成的记录 |

有其中一段资料就可以点题目回复。请注明机型、版本、测试环境和是否有人为干预。公开代码链接或已有脱敏摘要即可，无需为此刷机、切槽或制造故障。请保留正常安全检查，勿上传密钥、设备标识、原始日志、闭源组件和镜像。

## 内核进展

目标配置为 `macos-27.3-26C5035r`。下表中的八位字符是对应输入文件的 SHA-256 前缀。

| 输入和环境 | 实际观测 |
|---|---|
| 独立 XNU `7280c884`，QEMU virt，8 GiB、10 个虚拟 CPU | 五个断点命中三个，顺序为扩展扫描 → 信任缓存初始化 → 崩溃。AppleImage4 和 AMFI 的注册函数均未命中，两个指针在三处均为空。终点为 `image4 interface not available @kern_trustcache.c:592` |
| 用同批开源目标文件重新链接，独立可执行文件 `06778762` | 原参数能复现先前的 `.noctf` 文件 `9b3db427`。采用[集合链接选项](https://github.com/UniXNU/UniXNU/blob/32f40716dffe7b051b6412dc8330e80bb00a63ca/patches/xnu-12377/arm64e-threaded-starts.patch#L8-L18)后，两次重链逐字节相同，得到 451,958 条分段重定位记录和 117,457 个链式修正项 |
| 空白页构造的双层文件头，单独测试[原版 DarwinBoot 解析器](https://github.com/UniXNU/DarwinBoot/blob/e27fa7b0708023282b7bc9850e2b913efe96b51c/DarwinBootPkg/Driver/DarwinBoot.c#L236-L284) | 内外入口地址一致，10 个错误样例全部被拒绝。这里只检查文件结构 |
| 把 `06778762` 和一个不可执行的布局标记装入 `MH_FILESET`，QEMU 首次执行 | 出现 `vm_page_bootstrap`，随后报 `FIPS Kernel POST Failed (-2074)! @corecrypto_kext.c:342`。这一轮没有出现旧内核的 Image4 报错，复测对照 `4b0ef324` 停在同一位置 |
| 补齐上游标准构建步骤后生成的集合 `27c62a11`，26,083,328 字节 | 出现 `Loading security extensions.`，随后命中扫描 → 信任缓存初始化 → `kern_trustcache.c:592`。两个注册函数均未命中，两个接口指针在观测点都为空 |

以上模拟输入都没有载入真实的 AppleImage4 和 AMFI 扩展。重新按名称核对后，91 个依赖成员中有 82 个文件索引、7 个内核资源和 2 个仅含配置的成员。名称匹配无法证明二进制接口兼容，也无法说明扩展已执行。参见 [XNU 的扩展扫描逻辑](https://github.com/apple-oss-distributions/xnu/blob/ac9718fb1af618d5ce8678d0dc6e8a58f252216f/libsa/bootstrap.cpp#L505-L557)。

## 菜单前复位与 A 槽回退

QEMU 8.2.2 的 AArch64 virt 平台上，同一份测试固件在进入引导菜单前停住。下表为电脑端测得的时间，不能用于预测平板硬件超时。

| 固件中断 | 独立虚拟看门狗 i6300esb | 观测结果 |
|---|---|---|
| 正常 | 关闭 | 30.063 秒，定时回调触发复位，再次进入复位入口 |
| 屏蔽 | 关闭 | 观察 33.012 秒，未复位 |
| 屏蔽 | 开启 | 1.302 秒，`WATCHDOG` → `RESET` → 再次进入复位入口 |

另有 33 个菜单前场景，其中 25 个提前停止，5 个在 EL3 观察到复位请求，3 个到达固件入口。另测的 8 个异常场景中，6 个发出 PSCI 复位请求。各组场景有重叠，不能相加，也不能把发出请求计作恢复成功。

在模拟槽位状态得以保留的三种故障中，复位后都选到了 A。丢失状态时无法判定。另一项对照中，B 仍可启动时再次选到了 B。上述实验没有访问真实存储或启动 Android。[独立复测脚本](experiments/README.md)还展示了相同的复位事件如何对应两种不同的入口执行结果。

### 原厂系统只读观察

- 当前和下次启动均指向 A。A、B 的 `boot` 和 `init_boot` 四个分区各自与此前摘要一致。两槽 `vendor_boot` 头的加载地址一致，设备树预留范围正好为 490,411 字节，与运行时设备树等长。B 的 `init_boot` 内存盘比 A 大 298,617 字节，B 的实际启动配置尾部尚未测得。
- 这次**热启动**的日志区间有 17,699 字节、197 条带时间戳的记录。两次看门狗暂停后，到该区间结束未见恢复记录。Android 报告 WDT0 计数时钟为 32,764 Hz，硬件启用栏为 `?`。这些数据无法判断冷启动交接时是否仍在计数。
- [小米驱动](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/99a9aff00a2856f065954672660bd0fe0ad0a064/xring-modules/drivers/wdt/dw_wdt.c#L242-L290)分别处理启用和解除暂停。[Mu 固件](https://github.com/microsoft/mu_basecore/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/MdeModulePkg/Core/Dxe/DxeMain/DxeMain.c#L789-L816)在首次尝试退出启动服务时，先请求停止定时器，再核对内存映射键。这段时间内是否有独立保护仍待确认。

## 为什么需要单独适配 8 GB 版

上游资料写的「8 GiB XNU 窗口」，能否直接用于总内存只有 8 GiB 的平板？

**不能直接套用。** 上游的 [板级配置](https://github.com/liang1228/UniXNU-violin/blob/a098e1f93b9424e20e7449a4d91c9d0248af3c5b/board.toml) 从第二段内存起点划出 11.75 GiB 给 UEFI。我们这台平板的第二段总共只有 4 GiB，末尾还有 8 KiB 保护区。

## 前期测量和联测基线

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

## 前期引导检查和独立内核测试

**第三轮把检查提前到 BootShim 写入交接记录之前。** QEMU 中的 31 个场景均符合预期，28 个停止，3 个进入交接测试程序。检查程序在 8 处预放标记，覆盖固件、日志、交接记录和载荷区域。30 个场景的标记在检查前后都完整，另 1 个故意破坏标记的场景被识别并停止。这项检查只覆盖选定位置。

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

目标配置为 `macos-27.3-26C5035r`。这组早期测试采用未预链接原版扩展的独立内核。直接加载和 Android v4 封装回读均出现以下输出。

```text
Darwin Kernel Version 25.5.0
image4 interface not available @kern_trustcache.c:592
```

### 独立内核的静态名称核对

使用 [XnuPrelink 的名称配对工具](https://github.com/UniXNU/XnuPrelink/blob/0ac4483f0ae82dda136c6fb831e43ddeb7924c30/fileset_names.py#L92-L154) 对照本次启动的内核后，AppleImage4、AMFI 和 corecrypto 三者引用的内核目标按名称均能配对。还需分别验证二进制接口、实际载入和运行时注册。

| 统计范围 | 结果 |
|---|---|
| 配置清单直接列出的 73 个组件 | 72 个有可执行条目，1 个只有配置 |
| 包含依赖的 91 个组件 | 2 个目标按名称未配对，引用方都是 FairPlayIOKit |
| 完整内核集合 | 共 3,856 个目标，匹配 3,430 个函数和 287 个数据目标，139 个未配对 |

以上三行统计范围不同。不能由 2 个未配对目标推断本次崩溃原因。上游 [#458](https://github.com/UniXNU/UniXNU/issues/458) 讨论的是更晚的服务启动错误，和这里的报错需要分开定位。

## 复算与交流

下载仓库后，在目录中运行 `python check.py`。只需要 Python 3.9 或更高版本，脚本读取仓库内的三份 JSON，核对内存与分区、内核输入与断点顺序、复位与槽位结果，以及两组对照的计数。它不连接平板，也不重跑模拟器。需要实际重跑 13 项 QEMU 对照和 3 项固件回调测试，请看[复测说明](experiments/README.md)。

内存布局的讨论继续在 [#1](https://github.com/a573364948/violin-macos-8gb/issues/1) 收集 8 GB、12 GB、16 GB 样机的对照结果。**8 GB 版在不同冷启动中，是否仍将这 6 个池全部分配到 Bank 2？** 请附系统版本、内存与存储规格、测试环境、各段容量和 CMA 汇总即可。请勿上传序列号、账号、原始设备树、完整日志、分区备份、固件或系统镜像。

## 参考版本

- [UniXNU 主仓库](https://github.com/UniXNU/UniXNU/tree/32f40716dffe7b051b6412dc8330e80bb00a63ca) · [violin 板级移植](https://github.com/liang1228/UniXNU-violin/tree/a098e1f93b9424e20e7449a4d91c9d0248af3c5b) · [uefi-violin](https://github.com/liang1228/uefi-violin/tree/3d3c271134112473363ab51a3f62996f451a2383)
- [小米公开的 O1 保留区定义](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/99a9aff00a2856f065954672660bd0fe0ad0a064/xring-dts/O1/soc/xring_o1_reserved_memory.dtsi) · [Mu-XringO1 的动态内存解析](https://github.com/ayyy7128/Mu-XringO1/blob/d2056215c99dee6fc2facd9a0a2dd2490889603b/Silicon/Xring/O1Pkg/Include/O1DynamicRam.h)
- [小米平板 6S Pro 的内存交接记录](https://github.com/UniXNU/UniXNU-sheng/blob/68e4e530477c6629341bcb4603cd3306bd337d9f/reports/macos27-abl-memory.md)仅供比较，两台设备使用不同芯片。

独立测试记录。感谢上游维护者公开代码和实测资料。
