# gateway2 — JZ02-V10 车载网关（实机验证）

本目录是在 JZ02-V10 实机上实际部署并验证的完整方案：Linux 6.12.117 `-jz02-gw2` 内核、用户态服务、双栈 `br0` 网关和 Web 管理面板。证据与遗留问题见 `REPORT.zh.md`。

## 组成

- 内核：`build.sh` + `base.config` + `out/kernel.config`（最终 .config）、`out/diffconfig`、`out/dependencies.tsv`、`out/gw1-to-gw2.diff`、`out/tsens-baseline.patch`（TSENS 修复补丁）、`jz02-wfi.c`（板型限定 CPUIdle WFI 驱动）、`audit.c`/`check-board`（配置与板型审计）。
- 用户态：`install.sh`（离线整套装）与 `live/install-online.sh`（保留现有拨号配置的增量装）、`usb-net`/`usb-boot`/`usb-lan`（ConfigFS USB Gadget：NCM/ECM/RNDIS/ACM、Win7 独立 RNDIS 模式，当前持久 NCM，见下文「宿主机兼容」）、`zram-start`、`panel`（旧 shell 只读状态页，已被 `dual/web` Go 面板取代）、`serial-ssh`（ACM 串口 SSH 救援）。
- LTE：`jz02-lte`、`lte/prepare.sh`（安装 mobile-broadband-provider-info、离线校验，绝不启动数据呼叫）、`live/lte-guard` + `live/final/80-gw2-guard.conf`（防止 `lte-up` 在已连接时重复拨号）。
- 双栈桥接：`dual/prepare|apply|confirm|rollback`（带 360 秒未确认自动回滚）、`dual/router` + `router.nft`（`br0` NAT44/NAT66、防火墙）、`dual/ra-conf` + `jz02-ra.service`（radvd，LTE IPv6 就绪后才宣告默认路由）、`dual/dnsmasq.conf`（DHCP/DNS）。
- Web 面板：`dual/web/`（Go，`go.mod` + `main.go status.go worker.go index.html` + systemd 单元）。HTTP 8080 只读、HTTPS 8080/8443 写配置（同源 Origin + 管理口令 + unix socket worker），支持修改 SSID/密码和 Wi-Fi 发射功率（auto/0/3/5/8/10/15/20 dBm，自动检测 `wlan0` 背后 PHY，失败自动回退，开机/PHY 重建/热点重启三条持久化路径），带客户端列表与温度/功率历史。
- 测试：`test/`（ARM QEMU 388 MiB 全流程：四种 USB 模式枚举、DHCP、SSH、Web、DNS、NAT、UDC 重绑、WireGuard、Tailscale、ZRAM、QoS）、`live/pon/jz02_pon_read.c`（PM8916 PON 寄存器只读诊断）。

持续供电下关机会重新上电的 PM8916 试验方案见 [关机诊断与试启动](POWEROFF.zh.md)。当前默认固件和刷写模型未变。

另有独立的 [只读系统与 Debian 内更新（RAM 试验）](readonly/README.zh.md)，默认不启用。

## 刷写模型

lk2nd 布局：物理 `boot` 前 512 KiB 为 lk2nd，偏移 `0x80000` 起为 Android 格式内核镜像。更新只写该虚拟 `boot` 区域，原厂 GPT、`sbl1/aboot/rpm/tz/hyp`、`modem`、`modemst1/2`、`fsg/persist` 等一律不动；eMMC 下 `mmcblk0p1..p26` 开机即设只读。新内核先 `fastboot boot` 试启动（`live/try.sh`），正式更新仅 `fastboot flash boot` 且回读 SHA256 校验。

## 占位符

本仓库不含设备唯一标识。原文中的序列号与 MAC 已替换为占位符，实际使用请替换：

| 占位符 | 含义 |
|---|---|
| `1234abcd` | 本机 fastboot 序列号（`fastboot devices` 查看） |
| `123456789012` | USB Gadget 序列号字符串 |
| `02:00:00:00:00:01` / `02:00:00:00:00:02` | 设备/主机 USB 网口 MAC |
| `02:00:00:00:00:AA` | 设备 AP BSSID（`iw dev wlan0 info` 查看） |
| `aa:bb:cc:dd:ee:ff` | 测试客户端 MAC 示例 |
| `enx020000000002` | 宿主机 USB 网口名（随 MAC 变化） |
| `fe80::1111:2222:3333:4444` | 网关链路本地地址示例（`ip -6 addr show br0` 查看） |

替换后 `SHA256SUMS` 与文件实际哈希不再一致，属预期。

### 写操作验证 = 热点密码

- 无独立管理口令文件。所有 HTTPS 写操作（改 SSID、改密码、发射功率）验证字段填写**当前热点密码**，面板实时从热点配置 `[wifi-security] psk=` 读取比对（支持 NM 的 `\s`、`\\` 转义），常量时间比较。
- 改密码时：验证字段填旧密码，新密码留 8–63 位 ASCII；生效后新密码即写入门槛。
- 历史遗留的 `/etc/jz02-web/token` 已废弃删除。

### 宿主机兼容（USB）

| 系统 | 支持情况 | 建议模式 |
|---|---|---|
| macOS 11+ | **实机验证（macOS 12 Monterey MacBook）**：NCM 直接识别为网卡，DHCP 拿 `100.64.66.x`，经 4G 上网正常 | `ncm`（当前持久模式） |
| Linux | `cdc_ncm`/`cdc_ether`/`rndis` 内核内建，即插即用 | `ncm` |
| Win10/11 | 原生 RNDIS；NCM 无可靠内置类驱动（有时经 WU 拉到，不可依赖） | `jz02-usb try rndis && reboot` |
| Win7 | 需独立 INF（可由 `usb-net` 的 `os_desc` 字段生成：MSFT100 / vendor code `0xcd` / `RNDIS/5162001`），单功能模式兼容性最好 | `jz02-usb try win7 && reboot` |

- 切换命令：`jz02-usb try <模式>` 后重启；180 秒内未 `jz02-usb confirm` 自动回退原模式，不会失联；Wi‑Fi 热点与 4G 不受影响，任何时候可从热点侧 SSH 纠正。
- macOS 无通用 CDC-ACM 问题不影响上网；串口救援建议在 Linux/Windows 上使用。
- USB 接在其它宿主机时，本宿主机仍可经设备热点（SSID 例 `1234`）做管理：需保留指定接口、源 `100.64.66.1` 的 ESTABLISHED 回包规则（参考 `dual/ubuntu-jz02-reply` 的同样思路，接口换成 Wi‑Fi 网卡）。

## 地址约定

管理网：`br0` = `100.64.66.1/24` + `fd64:66::1/64`（DHCP 池 `.10–.254`，租约 6 h）。宿主机侧 USB 静态 `100.64.66.2`/`fd64:66::2`，`route-metric` 大、不取默认路由与 DNS（`live/final/JZ02-USB-management.nmconnection`）。`100.64.0.0/10` 与 Tailscale 冲突时按 `dual/ubuntu-jz02-reply` 的窄规则放行指定接口/MAC/地址的已建立回包，勿全局放行。
