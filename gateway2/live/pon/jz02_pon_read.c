// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/of.h>
static int __init read_pon(void)
{
 struct device *d;
 struct regmap *map;
 unsigned int on,off1,off2;
 int ret=-ENODEV;
 d=bus_find_device_by_name(&platform_bus_type,NULL,"200f000.spmi:pmic@0:pon@800");
 if (!d) return -ENODEV;
 if (!d->parent || !of_device_is_compatible(d->of_node,"qcom,pm8916-pon")) goto out;
 map=dev_get_regmap(d->parent,NULL);
 if (!map) goto out;
 ret=regmap_read(map,0x808,&on);
 if (!ret) ret=regmap_read(map,0x80c,&off1);
 if (!ret) ret=regmap_read(map,0x80d,&off2);
 if (!ret) pr_info("jz02-pon-read: PON_REASON1=%02x POFF_REASON1=%02x POFF_REASON2=%02x\n",on,off1,off2);
out:
 put_device(d);
 return ret;
}
static void __exit done(void) {}
module_init(read_pon);
module_exit(done);
MODULE_LICENSE("GPL");
