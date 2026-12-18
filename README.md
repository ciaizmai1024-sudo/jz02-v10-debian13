# JZ02-V10 Debian 13

Experimental Debian 13 Trixie AArch64 build for JZ02-V10 (MSM8916, eMMC 3,875,536,896 bytes).
This is an isolated repository, derived from [OpenStick-Builder](https://github.com/kinsamanka/OpenStick-Builder) at `07424bf01cfb32347870b239e81326c808a40aa8`; its upstream history is not modified. Third-party sources retain their own licenses.

**No flash release exists yet.** The exact stock GPT remains unchanged. Never use the upstream Fastboot GPT flash procedure on this device. Stock Fastboot on the tested hardware accepts a transfer but rejects the RAM boot command. The Android factory DTBs are not suitable as-is for the mainline kernel. The current candidate boot tree is a build product for offline evaluation only.

The source contains no factory backup, proprietary factory partition payload, device UUID, household credential, or device serial. Unit-specific serials and MACs in `gateway2/` are replaced by documented placeholders. Baseline artifacts may be built with the manually triggered GitHub Actions job or locally using `scripts/build-ci.sh` on Ubuntu with Docker, AArch64 execution support, Android sparse tools and e2fsprogs. Output files carry an OFFLINE marker and are not a factory recovery bundle, a FlashTool package, or valid inputs for the stock bootloader.

**Status update (2026-12-18):** a production gateway stack (kernel `6.12.117-jz02-gw2`, dual-stack `br0` router with LTE WAN, and a web management panel with HTTPS write access and Wi-Fi TX power control) has been installed and validated on the physical device. The USB Ethernet function runs in CDC-NCM mode and is validated on macOS 12 (native recognition, no driver). See `gateway2/README.zh.md` and `gateway2/REPORT.zh.md` for the validated component set and open issues.

- Boot capacity 16 MiB; the existing userdata partition is about 2.45 GiB.
- Independent read-only GPT verification and source-level hardware checks are in `tests/`.
- Factory recovery, GPT and boot-chain partitions are not modified by build or CI.
- Wi-Fi and cellular autoconnect are not preconfigured. The generic artifact locks password accounts and has no authorized key; it must first be provisioned locally before device use.
