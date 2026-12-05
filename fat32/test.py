#!/usr/bin/env python3
"""Mount small FAT16 and FAT32 card images with build/FAT32zF32.prc in the emulator (emu_t5mount.py) and check the
sizes it reports, then format emulated cards and check what VolumeFormat wrote (formatcheck.py).
Needs mkfs.fat and fsck.fat (dosfstools). Images are made in build/.

This checks the driver code and the fixes only. The real 58 GB card was tested on the device (see README.md).
"""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, '..', 'build')
MKFS = next((p for p in ('/usr/sbin/mkfs.fat', '/sbin/mkfs.fat') if os.path.exists(p)), 'mkfs.fat')
ok = True


def image(name, mib, fat):
    """MBR with one partition from sector 8192 (type 0x0C/0x06), file system made by mkfs.fat."""
    p = os.path.join(BUILD, name)
    part = os.path.join(BUILD, name + '.part')
    sectors = (mib << 11) - 8192
    with open(part, 'wb') as f: f.truncate(sectors * 512)
    subprocess.run([MKFS, '-F', str(fat), '-s', '8' if fat == 32 else '16', '-n', 'TEST', part], check=True, capture_output=True)
    mbr = bytearray(512)
    e = bytes([0, 0, 0, 0, 0x0c if fat == 32 else 0x06, 0, 0, 0]) + (8192).to_bytes(4, 'little') + sectors.to_bytes(4, 'little')
    mbr[446:462] = e; mbr[510:512] = b'\x55\xaa'
    with open(p, 'wb') as f:
        f.write(mbr + bytes(8191 * 512)); f.write(open(part, 'rb').read())
    os.remove(part)
    return p, sectors * 512


for name, mib, fat in (('fat16.img', 64, 16), ('fat32.img', 300, 32)):
    img, size = image(name, mib, fat)
    out = subprocess.run([sys.executable, os.path.join(HERE, 'emu_t5mount.py'), img, '--dispatch', '--size', '--kb'],
                         capture_output=True, text=True, env=dict(os.environ, EMU_COUNT='400000000')).stdout
    mount = re.search(r'VolumeMount returned (\S+)', out)
    vs = re.search(r'VolumeSize returned (\S+): used (\d+) total (\d+)', out)
    kb = re.search(r'CustomControl zF32/1 returned (\S+): used (\d+) KB total (\d+) KB', out)
    good = (mount and mount.group(1) == '0x0' and vs and vs.group(1) == '0x0' and kb and kb.group(1) == '0x0'
            and abs(int(vs.group(3)) - size) < size // 50 and abs(int(kb.group(3)) * 1024 - int(vs.group(3))) < 64 * 1024)
    ok &= bool(good)
    print(f'{"PASS" if good else "FAIL"} FAT{fat} {mib} MiB: mount {mount and mount.group(1)}, '
          f'VolumeSize total {vs and vs.group(3)}, real size {kb and kb.group(3)} KB')
    if not good:
        print(out[-3000:])

# VolumeFormat (t5format.s): a 64 MB card (FAT16 near the FAT12 limit), an exactly 2 GiB card (FAT32 near the
# FAT16 limit) and an 8 GB card. formatcheck.py takes any size; 54 sizes from 4 MB to 64 GB passed.
for n in (131072, 4194304, 15728640):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'formatcheck.py'), str(n)], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr[-2000:]); ok &= r.returncode == 0

print('ALL PASS' if ok else 'SOME FAILED'); sys.exit(0 if ok else 1)
