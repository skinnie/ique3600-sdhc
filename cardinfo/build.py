#!/usr/bin/env python3
"""Build build/CardInfoGB.prc: the iQue 3600 ROM app "Card Info" (4.53G, 68k) with volume sizes kept in KB, so cards
over 4 GB show their real size ("58.2 GB"). The real numbers come from FAT32zF32.prc (VFSCustomControl
'zF32'/'zF32'/1); with any other FAT driver the app shows what the ROM app shows.

It is its own app ("Card Info GB", creator cinG) next to the ROM one, so nothing in ROM is replaced.
Needs the 68k GNU binutils (Debian/Ubuntu: binutils-m68k-linux-gnu) on PATH or in $M68K_BIN.
"""
import hashlib, os, struct, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import *

HERE = os.path.dirname(os.path.abspath(__file__))
rom = rom()
DB = 0x44effa                         # ROM offset of the Card Info database header

# Read the app's resources out of the ROM (Palm OS 5 ROM database header, little-endian).
h = rom[DB:DB + 0x60]
assert h[:32].split(b'\0')[0] == b'Card Info'
R = []
for i in range(struct.unpack('<H', h[0x4c:0x4e])[0]):
    e = rom[DB + 0x50 + 12 * i:DB + 0x5c + 12 * i]
    typ, rid, ptr = e[:4][::-1], struct.unpack('<H', e[4:6])[0], struct.unpack('<I', e[8:12])[0]
    o = ptr - ROM_BASE - 4                                  # resource pointers are 4 bytes past the data start
    ch = rom[o - 8:o]; size = struct.unpack('<I', ch[:4])[0] & 0xffffff; slack = ch[3] & 0xf
    R.append([typ, rid, bytearray(rom[o:o + size - 8 - slack])])
code = next(r[2] for r in R if r[0] == b'code' and r[1] == 1)
assert len(code) == 0x2978 and hashlib.sha256(code).hexdigest().startswith('52151616d1aa3def')

# Assemble patch.s, appended at the end of code 1.
o, elf, bin_, sym = (os.path.join(BUILD, 'cardinfo' + x) for x in ('.o', '.elf', '.bin', '.syms'))
run(tool('m68k-linux-gnu-as', 'M68K_BIN'), '-m68000', os.path.join(HERE, 'patch.s'), '-o', o)
run(tool('m68k-linux-gnu-ld', 'M68K_BIN'), '-Ttext=0x2978', '--defsym=orig_units=0x9aa', '--defsym=_start=0', o, '-o', elf)
run(tool('m68k-linux-gnu-objcopy', 'M68K_BIN'), '-O', 'binary', '-j', '.text', elf, bin_)
open(sym, 'w').write(subprocess.run([tool('m68k-linux-gnu-nm', 'M68K_BIN'), elf], check=True, capture_output=True, text=True).stdout)
cave, s = open(bin_, 'rb').read(), syms(sym)
assert s['new_volsize'] == 0x2978


def jsr_pc(site, target):            # jsr d16(pc): 4eba dddd, displacement from site+2
    return b'\x4e\xba' + struct.pack('>h', target - (site + 2))


def put(site, old, new):
    old = bytes.fromhex(old); assert code[site:site + len(old)] == old, hex(site); assert len(new) == len(old)
    code[site:site + len(new)] = new


put(0x0e24, '741f4e4fa348', jsr_pc(0xe24, s['new_volsize']) + b'\x4e\x71')   # VFSVolumeSize -> sizes in KB
put(0x0aa0, '4ebaff08', jsr_pc(0xaa0, s['new_units']))                        # "free" text
put(0x0aaa, '4ebafefe', jsr_pc(0xaaa, s['new_units']))                        # "of total" text
put(0x187a, '0cb00004c4000826', bytes.fromhex('0cb0000001310826'))           # used >= 0x4c400 bytes -> >= 0x131 KB
put(0x1928, '4ebaef54', bytes.fromhex('202f0004'))                           # AdjustedUsedValue(total, used) -> used
put(0x1934, '4ebaf074', jsr_pc(0x1934, s['new_units']))                       # "used" text
code += cave
for r in R:
    if r[0] == b'tAIN':
        r[2][:] = b'Card Info GB\0'

write('CardInfoGB.prc', prc(b'Card Info GB', 0x0001 | 0x0008, 1, b'appl', b'cinG', R))
