# JZ02-V10：USB 持续供电下关机又上电（试验修复）

## 现象与依据

现有实机报告记录 PM8916 的 **PON_REASON1=0x50、POFF_REASON1=0x02、POFF_REASON2=0x00**。下电原因是 PS_HOLD；再次上电锁存了 USB 充电输入与外部电源线触发。这更符合“系统已执行关机、PMIC 又被持续供电触发”，不是 systemd 把 `init 0` 当成重启。它不能单独证明该板能够屏蔽这两路触发、也不能证明 USB 5 V 被断开。

- [Linux 6.12.117 PS_HOLD 通知](https://github.com/gregkh/linux/blob/v6.12.117/drivers/input/misc/pm8941-pwrkey.c)
- [Linux 6.12.117 MSM PS_HOLD 拉低逻辑](https://github.com/gregkh/linux/blob/v6.12.117/drivers/power/reset/msm-poweroff.c)
- [Qualcomm 下游 QPNP PON 驱动](https://android.googlesource.com/kernel/msm/+/531569ea4cbca2ef480d95d0f7186368517aef51/drivers/input/misc/qpnp-power-on.c)和[触发源枚举](https://android.googlesource.com/kernel/msm/+/android-8.0.0_r0.29/include/linux/qpnp/power-on.h)

## 试验改动

只在明确传入 `pm8941_pwrkey.jz02_usb_stay_off=1`、设备树是 JZ02‑V10、父节点是 PM8916 PON、地址是 0x800 且为 Gen1 primary subtype 时启用。收到 `SYS_POWER_OFF` 且现有 PS_HOLD 配置成功之后，通过寄存器 0x880 仅屏蔽 USB_CHG 和 CBLPWR_N 两位，并读回验证。失败则尝试恢复这两位的原值，原关机流程仍继续。保留其他唤醒位、重启路径以及原有温控阈值和保护逻辑。不做启动时写寄存器，不改 eMMC 分区、基带、GPT、底层引导或热点配置。

该改动关的是 PMIC 的上电触发，不是切断外部 USB 的 5 V。PMIC 掩码在该板上能否压住持续供电触发、拔插后是否恢复、实际待机电流，必须实测。试验过程中可能需要**彻底断开所有供电**后再插入才能开机。

## 构建与验收

在能够复现现役 gw2 的本地构建环境，用同一份 6.12.117 源码（包括现役 TSENS 修复）、工具链及本地已校验的 `private/` 输入。运行 `bash gateway2/build.sh poweroff-trial`，仅生成 `gateway2/out/poweroff-trial/RAM-ONLY-NO-FLASH.img`。不复制或上传 private 输入。常规构建不应用这份补丁，不会生成带该参数的镜像。

仅供有物理断电和回退条件的台架验证：用**已经确认的 lk2nd 内存启动能力**试跑，禁止 flash。这个镜像沿用 gw2 的 root 和服务，不是只读救援镜像；需要单独授权后再用。先确认 UART/日志、温控、管理访问和已知稳定系统的冷启动恢复可用。用外部电流计确认关机后设备真的进入低功耗、持续供电至少 60 秒不再枚举或回到系统；再断开全部供电，重新插入，确认原 gw2 能正常启动。另验证正常 reboot 仍可用。台架失败或没有恢复条件，不发布、不部署、不启用该参数。

2026-12-18，单台 JZ02-V10 实机试启动：用户确认持续 USB 供电时关机后未自行上电，正常重启可用，完全断电重插回到原版系统。未刷写试验镜像；未测关机电流或长时间待机。

离线回归：
- `python3 gateway2/test/poweroff-trial.py <Linux 6.12.117 的 pm8941-pwrkey.c>`：将补丁应用到真实源文件，替换寄存器访问为假 PMIC，验证启用门槛、位掩码、读写失败回退和重启隔离。
- `python3 gateway2/test/poweroff-pack.py`：用合成数据验证试验镜像只写独立目录、普通镜像不携带试验参数、校验不匹配时拒绝打包。不是实际固件编译或硬件测试。

## 持久版候选（先内存试启动，不是发布包）

在同一台原构建机使用同一份已验证的 ARMHF Linux 6.12.117（含 TSENS 修复）和私有输入，运行 `bash gateway2/build.sh poweroff-persistent`。它使用独立源码副本和输出目录 `out/poweroff-persistent/`，不修改默认镜像或试验镜像。目录里的 `JZ02-V10-GW2-POWEROFF-CANDIDATE.img` 和 `SHA256SUMS` 仅作验证；内核版本为 `6.12.117-jz02-gw2-pon`，开启关机掩码但不包含 `jz02.trial=1`。

1. 保留并核验当前能启动的 **Debian gw2** 启动镜像作为回退件，而不是 Android 原厂 boot。若备份的是整个物理 boot 分区，其中包含前 512 KiB 的 lk2nd，不可作为虚拟 boot 的刷写输入。
2. 用 `sha256sum -c SHA256SUMS` 校验候选镜像。只在手边能断电、能从 Bootloader 恢复的情况下，用已确认的 lk2nd `fastboot boot` 内存试启动。因为没有试验标志，不依赖原 trial timer 自动重启；用物理断电回到已安装版本。
3. 核验内核版本、命令行、USB 管理、温控和现有服务，再测试正常重启、持续供电关机和断电恢复。未完成验收前不刷写。将来获批准的更新只针对 lk2nd 虚拟 boot，并须读回验证；不改引导、GPT、基带或 userdata。
