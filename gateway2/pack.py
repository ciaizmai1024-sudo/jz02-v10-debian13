from pathlib import Path as P
import argparse, hashlib, os, struct
if not __debug__:
 raise SystemExit('pack.py requires Python assertions enabled')
os.umask(0o077)
os.chdir(P(__file__).resolve().parent)
parser=argparse.ArgumentParser()
mode=parser.add_mutually_exclusive_group()
mode.add_argument('--poweroff-trial',action='store_true',
                    help='pack only an opt-in diagnostic RAM-boot image')
mode.add_argument('--poweroff-persistent',action='store_true',
                  help='pack an explicit persistence candidate for RAM validation first')
mode.add_argument('--readonly-lab',action='store_true')
options=parser.parse_args()
out=P('out/poweroff-persistent' if options.poweroff_persistent else
      'out/poweroff-trial' if options.poweroff_trial else 'out/readonly-lab' if options.readonly_lab else 'out')
trial_param=b'pm8941_pwrkey.jz02_usb_stay_off'
def verified(name,sha):
 data=(P('../private')/name).read_bytes()
 if hashlib.sha256(data).hexdigest()!=sha: raise ValueError(name)
 return data
stable=verified('boot.img','3f9402f42499d0ac5f9386e412965077da5e116265301758f117d76609397acd')
verified('trial.img','7095cf71b323d9fd3ecb398a1144d679724e0a2a4bc43b04137191006c4d0f3a')
dtb=verified('production.dtb','322cbeb6c15a35b1706df800cadc24c9e59f2dc7bb1a58e2107d77ff112476c7')
r=verified('boot.gz','d97db983ab9526304e256ebf73a0df76a9e119b27c5b77d93fe0e8acc8a87cdd')
z=(out/'zImage').read_bytes()
assert struct.unpack_from('<I',z,44)[0]==len(z) and dtb[:4]==bytes.fromhex('d00dfeed')
k=z+dtb
args=stable[64:576].split(b'\0')[0]
assert b'root=PARTLABEL=userdata' in args and b'jz02.trial' not in args and trial_param not in args
if options.poweroff_persistent:
 # Android v0 can also carry a second command line field.
 extra_args=stable[608:1632].split(b'\0')[0]
 assert b'jz02.trial' not in extra_args and trial_param not in extra_args
page=2048
def pad(x):return x+bytes(-len(x)%page)
images=[('trial-a',b' jz02.trial=1 cpuidle.off=1 jz02.usb=ecm'),('trial-b',b' jz02.trial=1 jz02.usb=ecm'),('trial-ncm',b' jz02.trial=1 jz02.usb=ncm'),('trial-usb',b' jz02.trial=1'),('candidate',b'')]
if options.poweroff_trial:
 images=[('RAM-ONLY-NO-FLASH', b' jz02.trial=1 '+trial_param+b'=1')]
elif options.poweroff_persistent:
 images=[('JZ02-V10-GW2-POWEROFF-CANDIDATE', b' '+trial_param+b'=1')]
elif options.readonly_lab:
 from readonly.archive import add_overlay_init
 assert struct.unpack_from('<I',stable,16)[0]==len(r)
 assert args.split().count(b'rdinit=/init') == 1
 assert not any(v.startswith(b'rdinit=') and v != b'rdinit=/init' for v in args.split())
 assert b'rdinit=' not in stable[608:1632].split(b'\0')[0]
 args=b' '.join(b'rdinit=/jz02-ro/init' if v == b'rdinit=/init' else v for v in args.split())
 r=add_overlay_init(r, P('../private/busybox-armhf-static').read_bytes())
 images=[('READONLY-LAB-RAM-ONLY', b' '+trial_param+b'=1')]
for name,extra in images:
 h=hashlib.sha1()
 for item in (k,r,b''):
  h.update(item);h.update(struct.pack('<I',len(item)))
 header=bytearray(stable[:page]);struct.pack_into('<I',header,8,len(k))
 if options.readonly_lab: struct.pack_into('<I',header,16,len(r))
 assert len(args+extra)<512 and struct.unpack_from('<I',header,16)[0]==len(r)
 header[64:576]=(args+extra).ljust(512,b'\0');header[576:608]=h.digest().ljust(32,b'\0')
 img=header+pad(k)+pad(r)
 assert len(img)<=0xf80000 and img[page:page+len(z)]==z
 (out/(name+'.img')).write_bytes(img)
 digest=hashlib.sha256(img).hexdigest()
 if options.poweroff_persistent or options.readonly_lab:
  (out/'SHA256SUMS').write_text(f'{digest}  {name}.img\n', encoding='ascii')
 print(name,len(img),digest)
