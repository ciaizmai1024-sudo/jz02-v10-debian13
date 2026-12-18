# gateway2 实机验证报告（脱敏）

日期：2026-12-18。设备：JZ02-V10（MSM8916，四核 Cortex-A53，eMMC 3,875,536,896 字节，约 388 MiB 可用内存），Debian 13.8 ARMHF。序列号、MAC、公网 IPv6、SSID/密码、管理口令与主机名均已脱敏或不出现。

## 状态

- 内核 `6.12.117-jz02-gw2` 已正式刷入并通过重启验证；gw1 为上一稳定版。
- 4G LTE 自动注册拨号、`br0` 双栈网关（USB+Wi-Fi AP 同一局域网）、NAT44/NAT66、DHCP/DNS/RA、Web 管理面板、Wi-Fi 发射功率控制、ZRAM、温控均实机验证。
- 遗留问题见文末，未验证项不标记为通过。

## 安全边界

- 未修改 GPT、`sbl1/aboot/rpm/tz/hyp`、`modem`、`modemst1/2`、`fsg/fsc/persist`。
- 开机由 boot-init 校验 eMMC 与 6 路温度传感器后，将 `mmcblk0p1..p26` 设为只读，仅挂载 `mmcblk0p27`（userdata）。
- 原厂整盘及启动链 SHA256 备份保留在本地，未入库。
- ARM64 不可行结论：原厂 32 位 TrustZone/HYP 不支持切换 AArch64（`scm_elexec_call` 返回 `-4`），通用 tz.mbn 超出原分区容量，故取 ARMHF。

## 内核与 CPU 电源

- gw1→gw2：继承全部功能并将 `INPUT_PM8941_PWRKEY` 改为内建；配置审计 233 项及其依赖通过（`audit.c` 对 6.12 真实 `scripts/kconfig` 核验）。
- 实机：`cpufreq-dt` + schedutil，200/400/800/998.4 MHz 四档切换正常；`cpufreq-cpu0` cooling device 最大状态 3，手动状态 1 将上限降至 800 MHz，解除恢复；四核 WFI cpuidle usage/time 持续增长。
- 温控链：75°C 内核被动降频、82°C `jz02-health` 断射频关机、90°C 临界。压力测试：四核满载 30 s 最低 USBIN 4.944 V、CPU 峰值 70°C；空闲 modem 65–70°C、PMIC 62–69°C 区间，午后曾见 82°C 限流事件（保护去抖内未触发关机），持续高负载热稳定性待长测。
- TSENS：不访问会触发复位的 SROT，改为轮询 TM ready。

## 刷写与镜像

- 物理 `boot`（p22）16 MiB：前 512 KiB lk2nd 区域哈希前后一致；仅更新 `0x80000` 起的虚拟 boot。
- 正式镜像回读 9,142,272 字节 SHA256 与候选一致；约 32 秒 SSH 恢复。

## 4G

- 正常 SIM 注册、外网可达；启动第 33.4 秒 LTE 建立；`live/lte-guard` 阻断旧 `lte-up` 在已连接时的重复激活（原实现在约 125 s 处会重拨），跨 125 s 无重复拨号。
- 110 秒双目标 ping 各 109/110；公网 IPv4/IPv6 均有默认路由（地址动态，未记录）。

## USB 与宿主机

- 实机 Ubuntu：RNDIS + ACM 枚举、DHCP、SSH、Web 正常；NCM/ECM/Win7 模式经 QEMU 验证。
- **macOS 12 Monterey MacBook 实机验证（2026-12-18）**：RNDIS 模式不识别（macOS 无 RNDIS 驱动）；切 NCM 后直接识别为网卡、DHCP 获取 `100.64.66.x`、经 `br0`+4G 上网正常。切换流程（`try`→重启→消费 staged→180s 回退→`confirm`）在设备改插 Mac 后通过热点侧 Wi-Fi SSH 完成，模式已持久化为 NCM。Windows 仍未实机验证。
- 宿主机专用连接不取默认路由/DNS，metric 固定；Tailscale `100.64/10` 防伪造与 `100.64.66.x` 冲突用指定接口/MAC/地址的 ESTABLISHED 回包窄规则解决。

## 双栈 br0

- `br0`：USB `usb0` 与 AP `wlan0` 同一二层域；DHCP、dnsmasq（上游读 NM resolv.conf）、radvd RA（LTE IPv6 默认路由出现前 `AdvDefaultLifetime 0`）、NAT44/NAT66、nftables 仅放行 `br0→wwan*`。
- 宿主机经 USB 策略路由实测 IPv4/IPv6 双栈经 4G 出网；设备内 netns 客户端 DHCP+SLAAC+双栈 ping 通过；重启约 20 秒管理恢复、约 33 秒 LTE 恢复、无故障单元。
- 迁移带回滚：360 秒未确认自动恢复；确认后删除临时旧地址。SSH 迁移先扩后收，新网段仅公钥。

## Web 面板

- 静态 Go ARMv7 二进制，socket-activated；HTTP 只读，HTTPS 写配置（同源 + 口令 + worker 串行、备份、pending、开机 recover）。
- 自签证书 Ed25519 因浏览器兼容弃用，改 ECDSA P-256；8080 自动嗅探 TLS/明文兼容 HTTPS-First。
- 实测：错口令 403、明文 POST 403、非法参数 400、同参不重启 AP、真实 SSID/密码演练后客户端自动重连。
- 发射功率：`iw phy <自动检测> set txpower`（wcn36xx 仅支持 wiphy 级），档位 5 dBm 生效并读回验证；非法 400；外部改回 20 dBm 后 udev 触发 6 秒恢复；三条持久化路径全部实测；4G 出口不受影响。

## 遗留与未验证

- Wi-Fi 客户端首次关联的组播 RA/SLAAC 不可靠（单播 RA 可用），待继续诊断。
- 原版在持续 USB 供电下 `poweroff` 会重新上电。关机试验内核在一台 JZ02-V10 上验证关机后未自行启动、正常重启、断电重插回到原版；默认固件未变，待机电流未测。见 [独立关机试验](POWEROFF.zh.md)。
- 长时间热稳定、Windows USB（Win10/11 RNDIS 路径）、ACM 救援实操、Tailscale/FRP/Hysteria2 部署未验证。
