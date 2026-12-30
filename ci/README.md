# Violin host checks

[GitHub Actions](https://github.com/a573364948/violin-macos-8gb/actions/workflows/host.yml)

在仓库根目录运行 `python3 -B ci/host.py`。需要 Python 3.10+ 和支持 C++20 的 GCC 或 Clang，可用 CXX 指定编译器。运行过程无需网络、SDK、设备或系统镜像。

- 核对已公开的历史记录。此步骤不会启动 QEMU。
- 用独立合成用例检查硬件时基、四段采样顺序、任务数量与延迟边界。它们只定义预期行为，不运行设备驱动。
- 运行 6B 的实际像素转换代码。2 和 4 线程分别与参考全帧逐字节比对。整帧暂存发布和分段失败检查仍用 4 线程。

GitHub 在 main 推送、拉取请求或手动触发时测试 Linux x64、Linux ARM64 和 macOS ARM64。Codex Cloud 可使用同一命令复查。记录提交号、架构、编译器、退出状态和 PASS_HOST_ONLY。失败时保留首个失败检查。请勿把主机运行时间换算成平板帧率。

Run `python3 -B ci/host.py` at the repository root. Use Python 3.10+ and a C++20 compiler with pthread support. Results cover published records, synthetic timing rules and framebuffer correctness only. Physical scanout, GPU performance and recovery require separate hardware tests.

快速检查可单独运行 `python3 -B ci/test_replay.py`。覆盖 16 种四段采样组合、帧预算边界和 2592 组模拟等待观测。空窗无比例，失败单计。回包时达到目标仅表示两次观测不同，不能推定 GPU 完成时刻或更改错误返回。这里使用独立合成规则，未包含真机日志、设备驱动或固件。
