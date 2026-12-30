# Violin host checks

[GitHub Actions](https://github.com/a573364948/violin-macos-8gb/actions/workflows/host.yml)

在仓库根目录运行 `python3 -B ci/host.py`。需要 Python 3.10+ 和支持 C++20 的 GCC 或 Clang，可用 CXX 指定编译器。运行过程无需网络、SDK、设备或系统镜像。

- 核对已公开的历史记录。此步骤不会启动 QEMU。
- 用独立合成用例检查硬件时基、四段采样顺序、任务数量与延迟边界。它们只定义预期行为，不运行设备驱动。
- 运行 6B 的实际像素转换代码。2 和 4 线程分别与参考全帧逐字节比对。整帧暂存发布和分段失败检查仍用 4 线程。

GitHub 在 main 推送、拉取请求或手动触发时测试 Linux x64、Linux ARM64 和 macOS ARM64。Codex Cloud 可使用同一命令复查。记录提交号、架构、编译器、退出状态和 PASS_HOST_ONLY。失败时保留首个失败检查。请勿把主机运行时间换算成平板帧率。

Run `python3 -B ci/host.py` at the repository root. Use Python 3.10+ and a C++20 compiler with pthread support. Results cover published records, synthetic timing rules and framebuffer correctness only. Physical scanout, GPU performance and recovery require separate hardware tests.

快速检查可单独运行 `python3 -B ci/test_replay.py`。覆盖 16 种四段采样组合、帧预算边界和 2592 组模拟等待观测。空窗无比例，失败单计。回包时达到目标仅表示两次观测不同，不能推定 GPU 完成时刻或更改错误返回。这里使用独立合成规则，未包含真机日志、设备驱动或固件。

## 历史真机回放

运行 `python3 -B ci/history.py`，或由 `ci/host.py` 自动执行。输入仅含数字化投影，未包含原始日志、设备身份、地址、绝对时间、分区内容或私有源码。历史异常属于预期样本。HISTORY_PASS 表示复现了已记录的行为，并不证明故障已修复。

- trials 为早期探针与分阶段试启动的回执，字段依次为路径类型、四分区匹配位、槽位证据、文件加密证据、按相对秒数排列的事件。恢复观察不重复发起试验。controls 为早期检查，guards 为辅助记录的行数、意向和应答计数及恢复标记。不推断自动回退。
- sessions 按独立会话保存相对毫秒和本会话内的等待序号。正数表示进入，负数表示退出，零表示提交异常。每组附独立解析器的配对数、中位数、最大值、未关闭数、异常数。前 31 组为 6D 之前的基线，随后 7 组是独立对照。只比较观测分布，未按时间重叠归因。
- usb 保存实测频率、包数、四段屏幕计数、内存试验、累计同步快照、结束原因和对应版本的采样频率配置。失败单计，空段不插值。内存试验不能代替屏幕任务。frames 为另一来源的逐任务计时，不与窗口总数相加。
- markers 记录控制台标记出现次数，重复打印不代表多次启动。ips 仅保留报告类别，二进制元数据不计作崩溃。原始档案由本地生成器读取并去重。新增样本须保留既有对照分组。

No device access. A passing replay verifies the historical observations and rejection rules, not GPU performance, frame rate, or recovery on new hardware.

## 6E 离线开发实验

在仓库根目录运行以下命令，均不访问设备。默认 CI 入口 `python3 -B ci/host.py` 会运行快速回放、故障注入、模拟、参数搜索及既有正确性检查。

| 命令 | 用途 |
|---|---|
| `python3 -B ci/fast6e.py` | 无需编译，历史回放、固定种子故障测试和分布模拟 |
| `python3 -B ci/fast6e.py --deep --search` | 10,000 轮变异和 C++20 搜索，可通过 CXX 指定编译器 |
| `python3 -B ci/lab6e.py filtered.log` | 仅在本地读取已过滤的完整 6E USB 文本，不上传日志 |

六个时钟锚点须有共同时间区间。三条缓存路径按提交前、WAIT_SYNC 成功后、等待成功后排列。请求字节除以遍历耗时仅反映软件处理量。等待退出原因可能和故障类别重叠，四条异常样本并非完整列表。异常类型依次为证据不足、停止、致命故障、回包仍未达标、回包达到目标。预筛不包含应用移动和物理显示确认。6E USB 数组可追加第八项，含时钟及预筛标志、缓存计数、等待计数和脱敏异常类别及观察间隔。缺失和分叉流留在本地。

等待模型从 6D 前有有效配对的会话按会话有放回抽样，每次取七组，重复 500 次。输出模拟分布的中间 90% 范围，与 6D 七组独立对照。内存模型使用 6D 前五组同规格均值的中位数，保留后两组评估误差。已知历史的回测不代表未来版本的预测准确率。无 GPU 或面板仿真。

搜索使用 3200×2136 合成输入，遍历两种工作线程数、四种分块高度和两种分配策略，加上每种线程数的原始等分基准。每项预热一次，随机交错测五次。每次按字节对照串行转换结果，包含线程创建和合并时间，排除校验、显示写入和扫描。排名只供主机筛选，不改驱动，不按共享运行器速度判定通过。编译与测试耗时不包含 GitHub 排队。

### 四个常驻线程的复核

在 Linux 或 macOS 运行 `python3 -B ci/pool6e.py`。测试 3200×256 红蓝交替、同尺寸随机输入、3200×2136 随机输入。红蓝图逐像素对照已知结果，随机图对照单线程同算法。分块 16、32、64 行分别与等分对照。每组预热四帧，随后四轮交替 ABBA 和 BAAB，每两帧配对。共 180 帧，其中 72 对参与比较。比值小于 1 表示动态分配用时更短。

dispatch_us 从派发到首个工作线程开始，span_us 为首个开始到最后结束，tail_us 为最后结束到主线程观察到完成。各列分别取中位数。min_busy 是实际拿到分块的最少线程数。主机使用条件变量，设备内存试验使用休眠轮询，两端时间不可直接换算。主机排序不自动修改设备配置。
