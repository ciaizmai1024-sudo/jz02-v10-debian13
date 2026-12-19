# JZ02-V10 只读系统和 Debian 内更新（草稿，先 RAM 验证）

这条路径只支持已知的 JZ02-V10 ARMHF gw2，独立于原版、关机试验和关机持久版生成流程。**目前只生成 RAM 试验启动镜像，不刷写，不发布固件，也不在生产设备自动更新。** 保留现役 boot、GPT、基带与底层引导，试验失败可完全断电重插回原版。试验需要能物理断电、串口或其它备用管理通道，以及已校验的同一台设备全盘备份。

## 运行模型

- SquashFS 系统主体只读，根文件系统的临时修改放在 48 MiB 的 tmpfs OverlayFS 上；journal 设为易失，最多 8 MiB。写满 RAM 层会收到 ENOSPC，不能把临时层当长期存储，也不要在运行层做 apt 全量升级。
- 不改 GPT，不新建分区。在现有 ext4 userdata 上另设 root 专用 OTA 目录，作为系统镜像和授权配置的可写存储。**不等于 eMMC 零写入**：热点/LTE 的 NetworkManager 配置、Web 配置、SSH（含 root 授权密钥）、Tailscale 状态会保留。其它修改默认下次不保留。例如在试验模式更改防火墙配置文件、安装包，应通过制作下一版 rootfs 持久化。保留的 Web 历史或服务状态仍可能写盘。
- 主机替换系统文件时只写新镜像与状态，不覆盖当前镜像。显式指定通过可信独立渠道核对的 SHA-256，支持本地完整 SquashFS 或无重定向的 HTTPS URL。该 CLI 只给设备 root 使用，不增加网页上传认证、远程 API、自动下载或自动重启发布流程。散列不是发行签名，不能把不可信站点发布的文件和同站的哈希当成可信更新。
- 待启用镜像最多试一次：启动前把尝试标记同步到 eMMC，镜像哈希或挂载失败则回已确认镜像；两个都不能用时尝试原厂包中沿用的 Debian `/init`。启动后需管理员通过 SSH 验证业务并主动确认；systemd 正常启动而 4 分钟未确认会重启，回上一个已确认镜像。若内核或 PID 1 卡死而无法执行计时器，则要人工断电重启，不能把它宣传成硬件看门狗。
- 这是 **重启生效的系统更新**，不替换运行中的内核，也不在线写 eMMC 的 boot 设备。OTA 更新的是 SquashFS 用户态；内核 / initramfs 更新仍走独立的 lk2nd 流程。
- 镜像单个不超过 700 MiB，下载每块都检查空间，留至少 128 MiB。旧文件不会自动删除；保留上一版，在空间需要时用 `prune` 指定不再需要的 SHA。对已确认版本更新配置的结果不会因 rootfs 回滚而倒退，不允许不兼容的配置格式迁移。

- Alternate init 会在挂载 userdata 前核对 eMMC 容量与扇区大小、逐个设置并回读 p1–p26 的只读标记，并等至少六路温度读数有效且低于 80°C。检查失败则走原 Debian init，不启动只读候选。不改变原有内核或健康服务的温控策略。
- RAM 试验的 USB 固定为 CDC‑NCM；不带入旧的 USB 切换或救援标志，`jz02-usb` 只允许查询。USB 共享保留离线根树中明确设置的 on/off（未设置则关闭），不能在线切换。现役 Debian 不受影响。

## 构建与台架验收

1. 在原 ARMHF 构建机、与现役 GW2 相同的私有输入和 TSENS 内核树上构建。另备 Debian ARMHF **静态 BusyBox**（须有 sh、mount、loop 支持、switch_root、blockdev、sha256sum、realpath 等 applet；用可信 Debian 包取得），放入 `private/busybox-armhf-static`。运行 `bash gateway2/build.sh readonly-lab`。产物和校验文件在 `gateway2/out/readonly-lab/`，不覆盖默认构建，不上传私有文件。内核版本后缀保留 `-jz02-gw2` 以兼容现有 USB 与 zram 单元，识别只读模式应检查挂载和 OTA 状态，而不是只看 uname。
2. 从设备已有备份**只读提取并复制**一份到原构建机的独立离线 Debian ARMHF 根树，保留所有权、ACL、扩展属性和硬链接。不要把正在使用的根目录、带挂载点的树或原始整盘文件交给打包器。制作前检查 `fstab`、现役服务及自定义密码/令牌；脚本清理部分常见路径，不能保证镜像不含别处的秘密。以构建机 root 跑 `gateway2/readonly/prepare-root OFFLINE_TREE NEW_IMAGE.sqfs`，需要 squashfs-tools。这会修改离线树并输出 gzip SquashFS 及 SHA；包只能私下传输。
3. 在台架上的**原版 Debian**中，将 `jz02-ota` 与已核验的首个 SquashFS 放到本地私有目录。明确允许对 userdata 写入测试文件后，以设备 root 跑 `python3 ./jz02-ota seed /安全路径/首版.sqfs 已核验的SHA256`；该命令仅在 `/dev/mmcblk0p27` 原始根上初始化数据目录和配置副本，不改 boot。用 `sha256sum -c SHA256SUMS` 核验构建机上的 RAM 镜像，并通过已确认的 lk2nd **仅用 `fastboot boot`** 启动 `READONLY-LAB-RAM-ONLY.img`。
4. 验证 `findmnt -no SOURCE,FSTYPE,OPTIONS /` 为 overlay，测试热点、USB、LTE、SSH、温度与电源，确认独立的配置写入能持久，而普通根文件改动在下次只读试启动后消失。通过管理通道访问后检查 `jz02-ota status`，不要仅以 "SSH 有响应" 判断服务都正常。
5. 更新：以 root 执行 `jz02-ota stage /本地/新版本.sqfs 已核验的SHA256`（也可用最终 HTTPS URL）。它不会自行重启。**此 PR 只提供 RAM 启动镜像**，试验时重启会先回到现役系统，需重新进 lk2nd 并执行同一个 `fastboot boot` 才会执行待更新选槽；尚未部署常驻只读引导。检查 `status` 中 `pending` 与 `running` 一致、`attempted=1` 且管理/网关服务正常后，执行 `jz02-ota confirm`。不确认、再次只读启动时须回到原 active，之后用 `jz02-ota cancel` 清掉失败的排队条目。
6. 验收还包括：候选损坏、关机/拔电发生在写入过程中、断电重插、候选不确认回滚以及旧版本正常联网。只在有人可现场恢复的情况下做。源码和离线通过不等于已在实机验证，不授权常驻刷写。

离线检查：`python3 -m unittest discover -s tests`，另跑 `python3 gateway2/test/poweroff-pack.py` 验证既有模式不变。
