# JZ02-V10 最小内存启动诊断候选：仅离线验证，禁止刷写

这是供已验证可加载 Linux 内核、initramfs 和 DTB 的引导器使用的文件集合，不是 Android boot 镜像、EDL 恢复包或整盘镜像。它不包含引导器，不改变 GPT，不包含基带或用户备份。原厂 Fastboot 已拒绝内存启动；没有在本机确认能加载此候选的引导路径。请不要把这些文件写入任何分区。

诊断用设备树禁用了两处 MMC 控制器和两处 remoteproc。最小 ARM64 /init 只向控制台及内核日志写标记、随后等待，不会挂载分区、联网或启动 shell。预期标记为 `JZ02V10_RAM_PROBE: INIT_OK (no storage mounted)`。控制台为候选设备树沿用的 ttyMSM0，V10 的实际 UART 接线、可见性、内核启动均未验证。

构建在项目根目录使用 `bash diagnostics/ram-probe/build.sh <固定内核 APK> <新输出目录>`。需要 AArch64 GNU binutils、Python 3、device-tree-compiler、GNU tar、sha256sum；构建会检查上游 APK 的固定哈希。内核来源与项目的 Debian 离线构建相同，来自 postmarketOS Linux 6.6-r5 (GPLv2)，内核版权及对应源码见项目主页 https://gitlab.postmarketos.org/postmarketOS/pmaports 。诊断源码不需要原厂备份；任何后续真机操作需单独确认。

原始 APK：https://mirror.postmarketos.org/postmarketos/v24.06/aarch64/linux-postmarketos-qcom-msm8916-6.6-r5.apk

可用 `python3 diagnostics/ram-probe/test.py <输出目录>` 复查归档和 AArch64 /init 的输出；需要 qemu-user 和 readelf。这是用户态模拟，不等于启动 Linux 内核或验证 UART。
