#!/usr/bin/env python3
"""Build build/MmcsdSDHC12.prc: the iQue 3600's own SD slot driver ("Mmcsd", libs/mmsd, ROM version 8) taken from
the Release 6 ROM, with the SDHC changes in cave.s, as version 12 so it replaces the ROM driver when installed.

The driver code is copied out of the ROM; build refuses to patch if any patch site differs from what is expected.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import *

HERE = os.path.dirname(os.path.abspath(__file__))
rom = rom()
def rd(a, n): return rom[a - ROM_BASE:a - ROM_BASE + n]

AMDC = (0x200be8a8, 0x200c1aec)      # resource data ranges in the ROM
AMDD = (0x200c1af4, 0x200c1b40)
AMDI = (0x200c1b48, 0x200c1b60)
CAVE = AMDC[1]                       # new code is appended after the original

# Assemble cave.s, linked at CAVE, with the driver's own functions as symbols.
o, elf, bin_, sym = (os.path.join(BUILD, 'slotdriver' + x) for x in ('.o', '.elf', '.bin', '.syms'))
run(tool('clang'), '--target=armv4t-none-eabi', '-mthumb', '-c', os.path.join(HERE, 'cave.s'), '-o', o)
run(tool('ld.lld'), f'-Ttext={CAVE:#x}', '-e', '0', '--defsym=wait_status=0x200bea67', '--defsym=clk_ctl=0x200be9b7',
    '--defsym=send_cmd=0x200bebb9', '--defsym=read_resp=0x200be9ed', '--defsym=identify=0x200bfcf3',
    '--defsym=init=0x200bff27', o, '-o', elf)
run(tool('llvm-objcopy'), '-O', 'binary', '-j', '.text', elf, bin_)
with open(sym, 'w') as f:
    import subprocess
    f.write(subprocess.run([tool('llvm-nm'), elf], check=True, capture_output=True, text=True).stdout)
cave, s = open(bin_, 'rb').read(), syms(sym)

# site -> (expected original 4 bytes, new function)
SITES = {
    0x200bff5c: (thumb_bl(0x200bff5c, 0x200bea66), 'cmd8_after_cmd0'),   # bl wait_status after CMD0
    0x200bfef2: (bytes.fromhex('18212920'),        'acmd41_arg'),        # movs r1,#0x18; movs r0,#0x29
    0x200c0002: (thumb_bl(0x200c0002, 0x200bfcf2), 'identify_hook'),     # bl identify
    0x200bec9a: (bytes.fromhex('47020020'),        'addr_w1'),           # lsls r7,r0,#9; movs r0,#0
    0x200beddc: (bytes.fromhex('40024a46'),        'addr_w2'),           # lsls r0,r0,#9; mov r2,sb
    0x200bf836: (bytes.fromhex('40020890'),        'addr_r1'),           # lsls r0,r0,#9; str r0,[sp,#0x20]
    0x200bf09c: (bytes.fromhex('420aa188'),        'addr_f'),            # lsrs r2,r0,#9; ldrh r1,[r4,#4]
    0x200c0054: (thumb_bl(0x200c0054, 0x200bff26), 'init_two'),          # bl init (re-init after a failed read)
    0x200c035c: (thumb_bl(0x200c035c, 0x200bff26), 'init_two'),          # bl init (SlotCardInfo)
}

code = bytearray(rd(AMDC[0], AMDC[1] - AMDC[0]))
assert code[4:8] == b'\x24\0\0\0' and code[0x14:0x20] == b'rbildsmmcdma', 'not the Mmcsd code resource'
for site, (orig, fn) in SITES.items():
    k = site - AMDC[0]
    if bytes(code[k:k + 4]) != orig:
        die(f'{site:#x}: expected {orig.hex()} found {code[k:k + 4].hex()}')
    code[k:k + 4] = thumb_bl(site, s[fn])
code += cave

out = prc(b'Mmcsd SDHC 12', 0x0001 | 0x0008, 12, b'libs', b'mmsd',
          [(b'amdc', 0, code), (b'amdd', 0, rd(AMDD[0], AMDD[1] - AMDD[0])), (b'amdi', 0, rd(AMDI[0], AMDI[1] - AMDI[0]))])
write('MmcsdSDHC12.prc', out)
