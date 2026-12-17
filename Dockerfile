FROM debian:trixie-slim AS gadget
RUN apt-get update && apt-get install -y --no-install-recommends \
    autoconf automake build-essential cmake libconfig-dev libtool pkg-config ca-certificates
COPY src/libusbgx /src/libusbgx
COPY src/gt /src/gt
RUN set -eu; cd /src/libusbgx; autoreconf -fi; ./configure --prefix=/usr; \
    make -j2; make install; make DESTDIR=/stage install; ldconfig; \
    cmake -S /src/gt/source -B /tmp/gt -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_SYSCONFDIR=/etc; \
    cmake --build /tmp/gt -j2; DESTDIR=/stage cmake --install /tmp/gt; \
    test -x /stage/usr/bin/gt
FROM debian:trixie-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN set -eu; test "$(dpkg --print-architecture)" = arm64; \
    printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod 0755 /usr/sbin/policy-rc.d; \
    apt-get update; apt-get install -y --no-install-recommends \
      ca-certificates systemd-sysv udev kmod iproute2 e2fsprogs procps \
      network-manager modemmanager libqmi-utils qrtr-tools rmtfs dnsmasq-base iptables \
      wpasupplicant openssh-server rfkill libconfig11; \
    rm -f /usr/sbin/policy-rc.d; apt-get clean; rm -rf /var/lib/apt/lists/*; \
    passwd -l root; rm -f /etc/ssh/ssh_host_*_key /etc/ssh/ssh_host_*_key.pub; \
    rm -f /var/lib/dbus/machine-id; truncate -s 0 /etc/machine-id
COPY --from=gadget /stage/usr/bin/gt /usr/bin/gt
COPY --from=gadget /stage/usr/lib/ /usr/lib/
COPY --from=gadget /stage/etc/gt/ /etc/gt/
COPY configs/templates/rndis-os-desc.scheme /etc/gt/rndis-os-desc.scheme
COPY configs/system/ /etc/systemd/system/
COPY configs/ssh/00-openstick-key-only.conf /etc/ssh/sshd_config.d/00-openstick-key-only.conf
COPY configs/ssh/first-boot-keys.conf /etc/systemd/system/ssh.service.d/first-boot-keys.conf
COPY configs/usb.nmconnection configs/lte.nmconnection /etc/NetworkManager/system-connections/
COPY scripts/msm-firmware-loader.sh /usr/sbin/msm-firmware-loader.sh
RUN set -eu; ldconfig; ldd /usr/bin/gt > /tmp/gt-ldd; cat /tmp/gt-ldd; ! grep -q 'not found' /tmp/gt-ldd; rm /tmp/gt-ldd; \
    chmod 0600 /etc/NetworkManager/system-connections/*.nmconnection; \
    install -d /lib/firmware/msm-firmware-loader; \
    test ! -e /root/.ssh/authorized_keys; \
    ! grep -R -q -- '--autologin' /etc/systemd/system; \
    test -L /sbin/init; \
    systemctl --root=/ enable NetworkManager.service ModemManager.service ssh.service; \
    printf 'PARTLABEL=userdata / ext4 defaults 0 1\n' > /etc/fstab; \
    printf '%s\n' jz02-debian > /etc/hostname
