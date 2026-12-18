from pathlib import Path as P
import hashlib, subprocess, re, os
os.chdir(P(__file__).resolve().parent)
run=subprocess.check_call
run(['gpgv','--keyring','./ts.gpg','InRelease'])
assert re.search(r'^ '+hashlib.sha256(P('Packages').read_bytes()).hexdigest()+r' \d+ main/binary-armhf/Packages$',P('InRelease').read_text(),re.M)
def entries(index):
 for block in index.read_text().split('\n\n'):
  yield dict(re.findall(r'^([\w-]+): (.+)$',block,re.M))
def fetch(url,d):
 p=P(d['Filename']).name
 if not P(p).exists(): run(['curl','-fsSL','--retry','2','--max-time','100',url+d['Filename'],'-o',p])
 assert hashlib.sha256(P(p).read_bytes()).hexdigest()==d['SHA256']
 print(p,d['SHA256'],flush=True)
 run(['dpkg-deb','-x',p,'extra'])
for d in entries(next(P('../../apt/lists').glob('*armhf_Packages'))):
 if d.get('Package') in {'libip4tc2','libip6tc2','libnetfilter-conntrack3','iptables'}: fetch('https://deb.debian.org/debian/',d)
versions=[d for d in entries(P('Packages')) if d.get('Package')=='tailscale' and re.fullmatch(r'\d+\.\d+\.\d+',d['Version'])]
fetch('https://pkgs.tailscale.com/stable/debian/',max(versions,key=lambda d:tuple(map(int,d['Version'].split('.')))))
