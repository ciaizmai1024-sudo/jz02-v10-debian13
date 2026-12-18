from pathlib import Path as P
import re, subprocess, os
os.chdir(P(__file__).resolve().parent.parent)
u=P('out/systemd');u.mkdir(exist_ok=True)
for name,data in re.findall(r"^unit (\S+) <<'EOF'\n(.*?)^EOF$",P('install.sh').read_text(),re.S|re.M):
 p=u/name;p.parent.mkdir(exist_ok=True);p.write_text(data)
for name in ['tailscaled','hysteria2-client','hysteria-client','frpc','frps','dnsmasq','hostapd']:
 p=u/(name+'.service.d')/'80-jz02-limit.conf';p.parent.mkdir(exist_ok=True)
 p.write_text('[Unit]\nStartLimitIntervalSec=300\nStartLimitBurst=3\n'+('ConditionPathExists=/dev/net/tun\n' if name=='tailscaled' else '')+'[Service]\nRestartSec=20s\n')
# Verify unit syntax/order using real host system units, but never load or start them.
v=P('test/verify');v.mkdir(exist_ok=True)
for p in [*u.rglob('*'),P('../private/jz02-usb.service')]:
 if p.is_dir():continue
 dst=v/(p.relative_to(u) if p.is_relative_to(u) else p.name);dst.parent.mkdir(exist_ok=True)
 dst.write_text(p.read_text().replace('/usr/local/lib/jz02-gw/',str(P.cwd())+'/').replace('/usr/local/sbin/jz02-usb-net',str(P.cwd().parent/'usb-net')))
os.environ['SYSTEMD_UNIT_PATH']=str(v.resolve())+':/usr/lib/systemd/system'
subprocess.run(['systemd-analyze','verify','--man=no',*[str(p) for p in v.glob('jz02-*') if p.is_file()]],check=True)
