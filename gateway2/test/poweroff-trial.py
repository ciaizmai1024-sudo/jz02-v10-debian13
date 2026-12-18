#!/usr/bin/env python3
"""Test the exact patched notifier with a fake PMIC, no devices or register I/O."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
source = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as dirname:
    d = Path(dirname)
    driver = d / "drivers/input/misc/pm8941-pwrkey.c"
    driver.parent.mkdir(parents=True)
    driver.write_bytes(source.read_bytes())
    patch = root / "patches/pm8916-jz02-usb-poweroff.patch"
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1", "-i", str(patch)],
                   cwd=d, check=True)
    code = driver.read_text()
    definitions = code[code.index("#define PON_REV2"):code.index("struct pm8941_data")]
    notifier = code[code.index("static bool jz02_usb_stay_off"):
                    code.index("static irqreturn_t pm8941_pwrkey_irq")]
    assert re.search(r"module_param_named\([^\n]+bool, 0\)", notifier)
    harness = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1U << (n))
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define SYS_RESTART 1
#define SYS_HALT 2
#define SYS_POWER_OFF 3
#define NOTIFY_DONE 0
#define REBOOT_WARM 4
#define module_param_named(...)
#define MODULE_PARM_DESC(...)
#define dev_err(...) do {} while (0)
#define dev_warn(...) do {} while (0)
#define dev_info(...) do {} while (0)
struct notifier_block { int unused; };
struct device { struct device *parent; const char *of_node; };
struct pm8941_pwrkey {
    struct device *dev;
    unsigned baseaddr, revision, subtype;
    void *regmap;
    struct notifier_block reboot_notifier;
};
static bool board = true;
static unsigned regs[0x900], trigger_reads, trigger_writes, pshold_writes;
static unsigned fail_pshold, fail_read, fail_write;
static bool mask_ignored;
static int reboot_mode;
static void usleep_range(unsigned a, unsigned b) { (void)a; (void)b; }
static bool of_machine_is_compatible(const char *s)
{ return board && !strcmp(s, "openstick,jz02-v10"); }
static bool of_device_is_compatible(const char *n, const char *s)
{ return !strcmp(n, s); }
static int regmap_read(void *m, unsigned a, unsigned *v)
{
    (void)m;
    assert(a == 0x880);
    if (++trigger_reads == fail_read) return -EIO;
    *v = regs[a];
    return 0;
}
static int regmap_update_bits(void *m, unsigned a, unsigned mask, unsigned value)
{
    (void)m;
    assert(a < sizeof(regs)/sizeof(regs[0]));
    if (a == 0x880) {
        ++trigger_writes;
        assert(mask == 0x50);
        assert((regs[0x85a] & 15) == 4 && (regs[0x85b] & 0x80) == 0x80);
        if (trigger_writes == fail_write) return -EIO;
        if (mask_ignored) return 0;
    } else {
        assert(a == 0x85a || a == 0x85b);
        if (++pshold_writes == fail_pshold) return -EIO;
    }
    regs[a] = (regs[a] & ~mask) | (value & mask);
    return 0;
}
'''
    checks = r'''
static struct device parent = {.of_node = "qcom,pm8916-pon"};
static struct device dev = {.parent = &parent};
static struct pm8941_pwrkey key;
static void reset(void)
{
    memset(regs, 0, sizeof(regs));
    regs[0x880] = 0xff;
    key = (struct pm8941_pwrkey){.dev=&dev, .baseaddr=0x800, .revision=1, .subtype=1};
    trigger_reads = trigger_writes = pshold_writes = 0;
    fail_pshold = fail_write = fail_read = 0;
    mask_ignored = false;
    reboot_mode = 0;
    board = true;
    parent.of_node = "qcom,pm8916-pon";
    jz02_usb_stay_off = true;
}
static void run(unsigned long code)
{ assert(pm8941_reboot_notify(&key.reboot_notifier, code, 0) == NOTIFY_DONE); }
int main(void)
{
    reset(); run(SYS_POWER_OFF); assert(regs[0x880] == 0xaf && trigger_writes == 1);
    reset(); jz02_usb_stay_off = false; run(SYS_POWER_OFF); assert(!trigger_reads);
    reset(); run(SYS_RESTART); assert(!trigger_reads && (regs[0x85a] & 15) == 7);
    reset(); reboot_mode = REBOOT_WARM; run(SYS_RESTART); assert(!trigger_reads && (regs[0x85a] & 15) == 1);
    reset(); run(SYS_HALT); assert(!trigger_reads && (regs[0x85a] & 15) == 4);
    reset(); board = false; run(SYS_POWER_OFF); assert(!trigger_reads);
    reset(); parent.of_node = "qcom,pm8998-pon"; run(SYS_POWER_OFF); assert(!trigger_reads);
    reset(); key.subtype = 4; run(SYS_POWER_OFF); assert(!trigger_reads);
    reset(); regs[0x880] = 0x80; run(SYS_POWER_OFF); assert(trigger_reads == 1 && !trigger_writes);
    for (unsigned i=1; i<=3; ++i) {
        reset(); fail_pshold = i; run(SYS_POWER_OFF); assert(!trigger_reads);
    }
    reset(); fail_read = 1; run(SYS_POWER_OFF); assert(!trigger_writes);
    reset(); fail_read = 2; run(SYS_POWER_OFF); assert(trigger_writes == 2 && regs[0x880] == 0xff);
    reset(); fail_write = 1; run(SYS_POWER_OFF); assert(trigger_writes == 2 && regs[0x880] == 0xff);
    reset(); mask_ignored = true; run(SYS_POWER_OFF); assert(trigger_writes == 2 && regs[0x880] == 0xff);
    puts("PASS: 16 cases; opt-in, wake-mask scope, readback/restore, unchanged reboot and shutdown on errors");
}
'''
    test_c = d / "test.c"
    test_c.write_text(harness + definitions + notifier + checks)
    exe = d / "test"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-parameter", str(test_c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
