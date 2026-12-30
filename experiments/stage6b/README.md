# Stage 6B · 整帧暂存测试 / Staged framebuffer test

[云端和本地统一测试 / Cloud and local checks](../../ci/README.md)

在本目录用 Linux 或 WSL 的 g++ 运行。无需平板、系统镜像或 Apple SDK。Run from this directory on Linux or WSL with a C++20 compiler.

```sh
g++ -std=c++20 -O2 -pthread test_half_fb.cpp -o /tmp/violin-6b
/tmp/violin-6b
```

预期输出 / Expected output

```text
PASS_HALF_FB_6B codes=65536 reference=5M padded_tail_cases=57 negative=pass full=3200x2136 threads=4 byte_exact=1 staged=1 publish_once=1 padded_dst=1 failed_bands=4 overlap=reject two_worker_exact=1
```

[ViolinHalfFb.h](ViolinHalfFb.h) 实现半精度像素转换、分段写入和整帧复制。[test_half_fb.cpp](test_half_fb.cpp) 用主机线程模拟提交顺序，核对全部半精度位型、行填充、迟到线程及各段失败情形。测试不访问真实显示控制器，无法测量撕裂或帧率。

The host harness checks byte equality and publication ordering in memory. It does not exercise the kernel driver or panel. [Contribute test cases or review the design](https://github.com/a573364948/violin-macos-8gb/issues/4).

## Sources · BSD-2-Clause-Patent

- [NativeHalfCodes.h · UniXNU](https://github.com/UniXNU/UniXNU/blob/32f40716dffe7b051b6412dc8330e80bb00a63ca/drivers/GopFramebuffer/NativeHalfCodes.h)
- [ViolinFastFbCore.h · UniXNU-violin](https://github.com/liang1228/UniXNU-violin/blob/a098e1f93b9424e20e7449a4d91c9d0248af3c5b/drivers/ViolinGopProbe/ViolinFastFbCore.h)
- [License and notices](LICENSE)
