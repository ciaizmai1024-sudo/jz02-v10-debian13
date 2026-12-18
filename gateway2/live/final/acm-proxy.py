import os,sys,tty,termios,select,time
from pathlib import Path
assert Path('/sys/bus/usb/devices/1-10/serial').read_text().strip()=='123456789012'
fd=os.open('/dev/ttyACM0',os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
tty.setraw(fd,termios.TCSANOW)
os.set_blocking(fd,True)
if '--resume-banner' in sys.argv:
 os.write(1,b'SSH-2.0-OpenSSH_10.0p2 Debian-7+deb13u4\r\n')
while True:
 r,_,_=select.select([0,fd],[],[],25)
 if not r: break
 for src in r:
  dst=1 if src==fd else fd
  data=os.read(src,8192)
  if not data: sys.exit(0)
  while data: data=data[os.write(dst,data):]
