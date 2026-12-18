/* Guest only: issue the MS OS 1.0 control requests on the virtual USB bus. */
#include <linux/usbdevice_fs.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
int main(int argc, char **argv) {
 unsigned char b[256]={0}; assert(argc==2);
 int fd=open(argv[1],O_RDWR); assert(fd>=0);
 struct usbdevfs_ctrltransfer t={0x80,6,0x03ee,0,18,3000,b};
 assert(ioctl(fd,USBDEVFS_CONTROL,&t)==18);
 assert(!memcmp(b+2,"M\0S\0F\0T\0" "1\0" "0\0" "0\0",14) && b[16]==0xcd);
 t.bRequestType=0xc0;t.bRequest=b[16];t.wValue=0;t.wIndex=4;t.wLength=256;
 int n=ioctl(fd,USBDEVFS_CONTROL,&t);
 assert(n>=40 && b[8]>=1 && b[16]==0 && !memcmp(b+18,"RNDIS\0\0\0",8) && !memcmp(b+26,"5162001\0",8));
 puts("MS_OS_1.0_OK MSFT100 vendor=cd if=0 RNDIS 5162001");
}
