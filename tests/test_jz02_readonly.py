import gzip
import hashlib
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

GW = Path(__file__).resolve().parents[1] / 'gateway2'
RO = GW / 'readonly'
sys.path.insert(0, str(GW))
from readonly.archive import add_overlay_init

loader = importlib.machinery.SourceFileLoader('jz02_ota', str(RO/'jz02-ota'))
ota = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(ota)

def arm_fixture():
    data = bytearray(84)
    data[:7] = b'\x7fELF\x01\x01\x01'
    struct.pack_into('<HH', data, 16, 2, 40)
    struct.pack_into('<I', data, 28, 52)
    struct.pack_into('<I', data, 36, 0x5000400)
    struct.pack_into('<HH', data, 42, 32, 1)
    struct.pack_into('<I', data, 52, 1)
    return data

class Archive(unittest.TestCase):
    def test_preserves_original_initramfs_and_appends_alternate_only(self):
        old = b'old'
        ram = add_overlay_init(old, arm_fixture())
        self.assertEqual(ram[:4], b'old\0')
        payload = gzip.decompress(ram[4:])
        names = {}
        off = 0
        while off < len(payload):
            self.assertEqual(payload[off:off+6], b'070701')
            f = [int(payload[idx:idx+8], 16) for idx in range(off+6, off+110, 8)]
            off += 110
            name = payload[off:off+f[11]-1].decode()
            off += f[11]
            off += -off % 4
            names[name] = payload[off:off+f[6]]
            off += f[6]
            off += -off % 4
        self.assertEqual(set(names), {'jz02-ro', 'jz02-ro/init', 'jz02-ro/busybox', 'jz02-ro/boot-select.sh', 'jz02-ro/boot-guards.sh', 'TRAILER!!!'})
        self.assertEqual(names['jz02-ro/init'], (RO/'init.sh').read_bytes())
    def test_wrong_arch_and_dynamic_rejected(self):
        for pos, code in ((18, 62), (52, 3), (36, 0)):
            bb = arm_fixture()
            struct.pack_into('<H', bb, pos, code)
            with self.assertRaises(ValueError):
                add_overlay_init(b'old', bb)
    def test_actual_boot_packer_keeps_trial_and_separate_output(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            gw = p/'gateway2'
            stock = gw/'out'
            ro = stock/'readonly-lab'
            ro.mkdir(parents=True)
            priv = p/'private'
            priv.mkdir()
            shutil.copytree(RO, gw/'readonly')
            code = (GW/'pack.py').read_text()
            base = bytearray(2048)
            base[:8] = b'ANDROID!'
            ram = b'old ramdisk'
            struct.pack_into('<I', base, 16, len(ram))
            cmdline = b'root=PARTLABEL=userdata rdinit=/init rw'
            base[64:64+len(cmdline)] = cmdline
            for name, data in {'boot.img': base, 'trial.img': b'fixture', 'production.dtb': b'\xd0\x0d\xfe\xed', 'boot.gz': ram}.items():
                (priv/name).write_bytes(data)
                old = "verified('" + name + "','"
                i = code.index(old)+len(old)
                code = code[:i]+hashlib.sha256(data).hexdigest()+code[i+64:]
            (priv/'busybox-armhf-static').write_bytes(arm_fixture())
            (gw/'pack.py').write_text(code)
            kern = bytearray(64)
            struct.pack_into('<I',kern,44,len(kern))
            (ro/'zImage').write_bytes(kern)
            (stock/'candidate.img').write_bytes(b'unchanged')
            subprocess.run([sys.executable, str(gw/'pack.py'), '--readonly-lab'], check=True, capture_output=True)
            image = (ro/'READONLY-LAB-RAM-ONLY.img').read_bytes()
            self.assertEqual((stock/'candidate.img').read_bytes(), b'unchanged')
            self.assertEqual(image[64:576].split(b'\0')[0], b'root=PARTLABEL=userdata rdinit=/jz02-ro/init rw pm8941_pwrkey.jz02_usb_stay_off=1')
            n = struct.unpack_from('<I', image, 16)[0]
            self.assertEqual(image[4096:4096+n], add_overlay_init(ram, arm_fixture()))
            self.assertIn(hashlib.sha256(image).hexdigest(), (ro/'SHA256SUMS').read_text())

class Slots(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.root = Path(self.d.name)
        self.a = 'a'*64
        self.blob = b'hsqs' + b'fixture' * 40
        self.b = hashlib.sha256(self.blob).hexdigest()
        ota.write_state(self.root, self.a, '-', '0')
    def boot(self, sync_fails=False):
        fake = self.root/'bb'
        fake.write_text('#!/bin/sh\ncase "$1" in sync) exit ' + str(int(sync_fails)) + ';; *) exec "$@";; esac\n')
        fake.chmod(0o755)
        return subprocess.check_output(['/bin/sh', '-ec', 'store=$1; bb=$2; . "$3"; read_state; select_boot; echo "$selected"', 'boot',
                                        str(self.root), str(fake), str(RO/'boot-select.sh')], text=True).strip()
    def stage(self):
        with mock.patch.object(ota, 'source', return_value=io.BytesIO(self.blob)):
            ota.stage(self.root, 'https://example.invalid/image', self.b)
    def test_update_attempted_once_and_falls_back_after_power_loss(self):
        self.stage()
        self.assertEqual(ota.read_state(self.root), (self.a,self.b,'0'))
        self.assertEqual(self.boot(), self.b)
        self.assertEqual(ota.read_state(self.root), (self.a,self.b,'1'))
        self.assertEqual(self.boot(), self.a)
        with self.assertRaises(ValueError):
            ota.confirm(self.root, self.a)
        ota.cancel(self.root, self.a)
        self.assertEqual(ota.read_state(self.root), (self.a,'-','0'))
    def test_confirmation_only_after_pending_boot(self):
        self.stage()
        with self.assertRaises(ValueError):
            ota.confirm(self.root, self.b)
        self.assertEqual(self.boot(), self.b)
        with self.assertRaises(ValueError):
            ota.cancel(self.root, self.b)
        ota.confirm(self.root, self.b)
        self.assertEqual(self.boot(), self.b)
        with self.assertRaises(ValueError):
            ota.prune(self.root, self.b, self.b)
    def test_fsync_failure_does_not_boot_candidate(self):
        self.stage()
        self.assertEqual(self.boot(sync_fails=True), self.a)
        self.assertEqual(ota.read_state(self.root), (self.a,self.b,'0'))
    def test_bad_digest_or_missing_slot_preserves_active(self):
        with mock.patch.object(ota, 'source', return_value=io.BytesIO(self.blob)):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                ota.stage(self.root, 'fixture', 'c'*64)
        self.assertEqual(ota.read_state(self.root), (self.a,'-','0'))
        self.assertFalse(list(self.root.glob('*.sqfs')))
        self.stage()
        (self.root/f'{self.b}.sqfs').unlink()
        self.assertEqual(self.boot(), self.a)
    def test_input_url_restrictions(self):
        for url in ('http://example.invalid/image', 'https://user@example.invalid/a', 'https://example.invalid/a#x'):
            with self.assertRaises(ValueError):
                ota.source(url)
        with self.assertRaises(ValueError):
            ota.NoRedirect().redirect_request(None,None,302,None,None,'https://example.invalid')

class BootGuards(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        block = self.root/'class/block'
        (block/'mmcblk0/queue').mkdir(parents=True)
        (block/'mmcblk0/size').write_text('7569408\n')
        (block/'mmcblk0/queue/logical_block_size').write_text('512\n')
        (block/'mmcblk0p27').mkdir()
        (block/'mmcblk0p27/uevent').write_text('PARTNAME=userdata\n')
        for i in range(6):
            zone = self.root/f'class/thermal/thermal_zone{i}'
            zone.mkdir(parents=True)
            (zone/'temp').write_text('55000\n')
            (zone/'type').write_text(f'test-{i}\n')
        self.bb = self.root/'bb'
        self.bb.write_text("""#!/bin/sh
if [ "$1" = blockdev ]; then
    printf '%s %s\n' "$2" "${3##*/}" >> "$LOG"
    case "$2:${3##*/}" in
        "--setro:$FAIL_SET") exit 1;;
        "--getro:$FAIL_GET") echo 0;;
        --getro:*) echo 1;;
    esac
else
    exec "$@"
fi
""")
        self.bb.chmod(0o700)
    def run_guard(self, name, fail_set='', fail_get=''):
        return subprocess.run(['/bin/sh', '-c',
            'bb=$1; sys=$2; dev=/dev; export LOG=$3 FAIL_SET=$4 FAIL_GET=$5; . "$6"; "$7"',
            'guards', str(self.bb), str(self.root), str(self.root/'log'), fail_set, fail_get,
            str(RO/'boot-guards.sh'), name], capture_output=True).returncode
    def test_emmc_geometry(self):
        self.assertEqual(self.run_guard('check_storage'), 0)
        (self.root/'class/block/mmcblk0/size').write_text('123\n')
        self.assertNotEqual(self.run_guard('check_storage'), 0)
    def test_protects_exactly_partitions_one_to_twenty_six(self):
        self.assertEqual(self.run_guard('protect_partitions'), 0)
        self.assertEqual((self.root/'log').read_text().splitlines(),
                         [f'{action} mmcblk0p{n}' for n in range(1,27) for action in ('--setro','--getro')])
    def test_rejects_failed_switch_and_failed_readback(self):
        self.assertNotEqual(self.run_guard('protect_partitions', fail_set='mmcblk0p2'), 0)
        self.assertNotEqual(self.run_guard('protect_partitions', fail_get='mmcblk0p3'), 0)
    def test_requires_six_usable_temperatures(self):
        self.assertEqual(self.run_guard('check_temperatures'), 0)
        p = self.root/'class/thermal/thermal_zone5/temp'
        for sample in ('80000\n', '0\n', 'invalid\n'):
            p.write_text(sample)
            self.assertNotEqual(self.run_guard('check_temperatures'), 0)
        shutil.rmtree(p.parent)
        self.assertNotEqual(self.run_guard('check_temperatures'), 0)
    def test_fixed_usb_rejects_mutations(self):
        for action in ('try', 'confirm', 'rescue', 'share'):
            p = subprocess.run(['/bin/sh', str(RO/'usb-fixed'), action, 'on'], capture_output=True)
            self.assertEqual(p.returncode, 2, action)
