#!/usr/bin/env python3
"""Build build/FAT32zF32.prc: Palm's Tungsten T5 FAT driver ("FAT32 modification for T5 build 34", version 548),
taken out of Grinberg's PowerSDHC FAT32 loader, renamed "FAT32 zF32 605" (type libf, creator zF32, version 605),
with the volume-size fix and the real-size call that Card Info GB uses (t5size.s) and fixes for VolumeFormat
(t5format.s). Version 604 ("FAT32 zF32") had no format fixes; the new name lets it be installed next to 604.

Why creator zF32: as 'fatf' (the ROM FAT driver's creator) the iQue's VFS did not use the driver; as 'zF32' it is
registered next to the ROM driver and VFSVolumeMount tries both. The T5 driver mounts FAT12, FAT16 and FAT32.

Why the size fix: the original VolumeSize multiplies clusters x sectors/cluster x bytes/sector in 32 bits, so a
58 GB card showed as 2.3 GB. The VFS API is a 32-bit byte count, so the fix returns at most 4 GB there and adds
VFSCustomControl('zF32', 'zF32', 1) with the real used/total sizes in KB.
"""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import *

HERE = os.path.dirname(os.path.abspath(__file__))

# 1. The driver database embedded in the loader (resource 0, type 'fdrv').
d = loader()
assert d[78:82] == b'fdrv'
off = struct.unpack('>I', d[84:88])[0]; end = struct.unpack('>I', d[94:98])[0]
src = bytearray(d[off:end])
assert src[60:68] == b'LiBFzF32' and b'FAT32 modification for T5 build 34' in src
assert struct.unpack('>H', src[34:36])[0] == 548
n = struct.unpack('>H', src[76:78])[0]
ents = [struct.unpack('>4sHI', src[78 + 10 * i:88 + 10 * i]) for i in range(n)]
assert [e[0] for e in ents] == [b'tSTR', b'amdi', b'amdd', b'amdc']
amdc_off = ents[3][2]
code = bytearray(src[amdc_off:]); assert len(code) == 0xe144

# 2. Assemble t5size.s and t5format.s at the end of the driver code.
o, o2, elf, bin_, sym = (os.path.join(BUILD, 't5size' + x) for x in ('.o', 'format.o', '.elf', '.bin', '.syms'))
run(tool('clang'), '--target=armv4t-none-eabi', '-mthumb', '-c', os.path.join(HERE, 't5size.s'), '-o', o)
run(tool('clang'), '--target=armv4t-none-eabi', '-mthumb', '-c', os.path.join(HERE, 't5format.s'), '-o', o2)
run(tool('ld.lld'), '-Ttext=0xe144', '-e', '0', '--defsym=pack_boot_orig=0xa05d', o, o2, '-o', elf)
run(tool('llvm-objcopy'), '-O', 'binary', '-j', '.text', elf, bin_)
import subprocess
open(sym, 'w').write(subprocess.run([tool('llvm-nm'), elf], check=True, capture_output=True, text=True).stdout)
cave, s = open(bin_, 'rb').read(), syms(sym)
assert s['size_tail'] == 0xe144


def thumb_b(src, dst):
    off = (dst - (src + 4)) >> 1; assert -1024 <= off < 1024
    return struct.pack('<H', 0xe000 | (off & 0x7ff))


# 3. VolumeSize tail (0xe32): bl size_tail ; movs r0,#0 ; b 0xc06 (the function's exit).
SITE = 0xe32
assert code[SITE:SITE + 8] == bytes.fromhex('a06f02380b90216f')
code[SITE:SITE + 8] = thumb_bl(SITE, 0xe144) + bytes.fromhex('0020') + thumb_b(SITE + 6, 0xc06)

# 4. FSInfo sector in VolumeMount and VolumeFormat fixes (t5format.s): site -> (original bytes, replacement).
FORMAT = {
    0x1470: ('02376065', thumb_bl(0x1470, s['fsinfo_absolute'])),          # adds r7,#2 ; str r0,[r4,#0x54] (mount)
    0x5a3e: ('2bd1', bytes.fromhex('c046')),                              # bne 0x5a98 (not 'sdig') -> nop: MMC too
    0x5a64: ('21498842', thumb_bl(0x5a64, s['choose_type'])),             # ldr r1,=4084 ; cmp r0,r1
    0x5a68: ('01d8', thumb_b(0x5a68, 0x5b98)),                            # bhi -> b (type chosen)
    0x5c82: ('58783071', thumb_bl(0x5c82, s['mbr_type'])),                # ldrb r0,[r3,#1] ; strb r0,[r6,#4]
    0x5e9e: (thumb_bl(0x5e9e, 0xa05c).hex(), thumb_bl(0x5e9e, s['pack_boot'])),
    0x5f2e: ('331c0122', thumb_bl(0x5f2e, s['fsinfo_sector'])),           # adds r3,r6,#0 ; movs r2,#1
    0x5fd6: ('231c0622', thumb_bl(0x5fd6, s['backup_boot_sector'])),      # adds r3,r4,#0 ; movs r2,#6
    0x6004: ('029b0722', thumb_bl(0x6004, s['backup_fsinfo_sector'])),    # ldr r3,[sp,#8] ; movs r2,#7
}
for site, (old, new) in FORMAT.items():
    assert code[site:site + len(new)] == bytes.fromhex(old), (hex(site), code[site:site + len(new)].hex())
    code[site:site + len(new)] = new
code += cave

# 5. CustomControl (library entry 5): the dispatch stub's literal now points at 'custom', which hands every other
#    call on to the original function.
STUB = 0xd3c0 + 0x10 * 5
assert code[STUB:STUB + 12] == bytes.fromhex('04c09fe50fc08ce01cff2fe1')
orig = STUB + 12 + struct.unpack_from('<i', code, STUB + 12)[0]; assert orig == 0x9e7
struct.pack_into('<i', code, STUB + 12, s['custom'] - (STUB + 12))
struct.pack_into('<i', code, s['custom_lit'], orig - (s['custom_pc'] + 8))

# 6. Header: name, attributes (resource DB, backup), version 605, type libf, creator zF32. Dates as in the loader.
hdr = bytearray(src[:amdc_off])
hdr[0:32] = b'FAT32 zF32 605'.ljust(32, b'\0')
struct.pack_into('>H', hdr, 32, 0x0001 | 0x0008)
struct.pack_into('>H', hdr, 34, 605)
hdr[60:68] = b'libfzF32'
write('FAT32zF32.prc', bytes(hdr) + bytes(code))
