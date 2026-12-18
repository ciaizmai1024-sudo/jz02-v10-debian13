#!/usr/bin/env python3
"""Verify the actual packer with generated fixtures (no private inputs)."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
page = 2048
args = b"root=PARTLABEL=userdata rootwait"
ramdisk = b"fake ramdisk"
dtb = b"\xd0\x0d\xfe\xed" + bytes(60)
kernel = bytearray(64)
struct.pack_into("<I", kernel, 44, len(kernel))
stable = bytearray(page)
stable[:8] = b"ANDROID!"
struct.pack_into("<I", stable, 16, len(ramdisk))
stable[64:64+len(args)] = args

with tempfile.TemporaryDirectory() as directory:
    project = Path(directory)
    public = project/"gateway2"
    private = project/"private"
    out = public/"out"
    trial = out/"poweroff-trial"
    trial.mkdir(parents=True)
    persistent = out/"poweroff-persistent"
    persistent.mkdir()
    private.mkdir()
    code = (root/"pack.py").read_text()
    for name, data in {
        "boot.img": stable, "trial.img": b"placeholder", "production.dtb": dtb, "boot.gz": ramdisk,
    }.items():
        (private/name).write_bytes(data)
        old = "verified('" + name + "','"
        p = code.index(old)+len(old)
        code = code[:p]+hashlib.sha256(data).hexdigest()+code[p+64:]
    (public/"pack.py").write_text(code)
    for where in (trial, out, persistent):
        (where/"zImage").write_bytes(kernel)
    # Keep any standard build output untouched when building the trial.
    (out/"candidate.img").write_bytes(b"sentinel")
    subprocess.run([sys.executable, str(public/"pack.py"), "--poweroff-trial"], check=True)
    assert (out/"candidate.img").read_bytes() == b"sentinel"
    assert sorted(p.name for p in trial.glob("*.img")) == ["RAM-ONLY-NO-FLASH.img"]
    image = (trial/"RAM-ONLY-NO-FLASH.img").read_bytes()
    assert image[64:576].split(b"\0")[0] == args + b" jz02.trial=1 pm8941_pwrkey.jz02_usb_stay_off=1"
    assert image[page:page+len(kernel)+len(dtb)] == kernel+dtb
    subprocess.run([sys.executable, str(public/"pack.py")], check=True)
    assert len(list(out.glob("*.img"))) == 5
    assert all(b"jz02_usb_stay_off" not in f.read_bytes()[64:576] for f in out.glob("*.img"))
    assert (out/"candidate.img").read_bytes()[64:576].split(b"\0")[0] == args
    candidate = persistent/"JZ02-V10-GW2-POWEROFF-CANDIDATE.img"
    stock = (out/"candidate.img").read_bytes()
    subprocess.run([sys.executable, str(public/"pack.py"), "--poweroff-persistent"], check=True)
    data = candidate.read_bytes()
    assert sorted(p.name for p in persistent.glob("*.img")) == [candidate.name]
    assert data[64:576].split(b"\0")[0] == args + b" pm8941_pwrkey.jz02_usb_stay_off=1"
    assert b"jz02.trial" not in data[:page]
    assert data[page:] == stock[page:] and len(data) <= 0xf80000
    expected = f"{hashlib.sha256(data).hexdigest()}  {candidate.name}\n"
    assert (persistent/"SHA256SUMS").read_text() == expected
    assert (out/"candidate.img").read_bytes() == stock
    assert (trial/"RAM-ONLY-NO-FLASH.img").read_bytes() == image
    invalid = subprocess.run([sys.executable, str(public/"pack.py"), "--poweroff-persistent",
                              "--poweroff-trial"], capture_output=True)
    assert invalid.returncode == 2
    assert candidate.read_bytes() == data
    # On a private-file mismatch no artifact should be emitted (or overwritten).
    probe = trial/"RAM-ONLY-NO-FLASH.img"
    (private/"production.dtb").write_bytes(b"bad")
    r = subprocess.run([sys.executable, str(public/"pack.py"), "--poweroff-trial"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "ValueError: production.dtb" in r.stderr
    assert probe.read_bytes() == image
    r = subprocess.run([sys.executable, str(public/"pack.py"), "--poweroff-persistent"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "ValueError: production.dtb" in r.stderr
    assert candidate.read_bytes() == data and (persistent/"SHA256SUMS").read_text() == expected
print("PASS: trial and persistent cmdlines, isolated outputs, SHA256, default preservation and input rejection")
