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
