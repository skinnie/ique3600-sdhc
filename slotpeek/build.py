#!/usr/bin/env python3
"""Build build/SlotPeek.prc: a 68k launcher (code 1) that PceNativeCalls the ARM code (slotpeek.c) appended to it."""
import os, struct, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import BUILD, PALM_TIME, tool, run
HERE = os.path.dirname(os.path.abspath(__file__))
O, ELF, BIN = (os.path.join(BUILD, 'slotpeek' + x) for x in ('.o', '.elf', '.bin'))
run(tool('clang'), '--target=armv4t-none-eabi', '-marm', '-O2', '-ffreestanding', '-fno-builtin', '-fropi', '-ffixed-r9',
    '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '-c', os.path.join(HERE, 'slotpeek.c'), '-o', O)
run(tool('ld.lld'), '-T', os.path.join(HERE, 'link.ld'), '-e', 'entry', O, '-o', ELF)
run(tool('llvm-objcopy'), '-O', 'binary', '-j', '.text', ELF, BIN)
out = subprocess.run([tool('llvm-objdump'), '-h', ELF], capture_output=True, text=True).stdout
assert ' .data ' not in out or ' 00000000 ' in out.split(' .data ')[1][:30], 'unexpected writable data:\n' + out
arm = open(BIN, 'rb').read()

def w(*h): return b''.join(struct.pack('>H', x) for x in h)
m68k = bytearray()
m68k += w(0x4E56, 0xFFF0)                    # link.w a6,#-16
m68k += w(0x486E, 0xFFF8, 0x486E, 0xFFF4, 0x486E, 0xFFFC)   # pea globals, prevGlobals, appInfo
m68k += w(0x4E4F, 0xA08F)                    # SysAppStartup
m68k += w(0x4FEF, 0x000C)                    # lea 12(a7),a7
m68k += w(0x4A40)                            # tst.w d0
bne_exit = len(m68k); m68k += w(0x6600)      # bne.s exit   (patched)
m68k += w(0x206E, 0xFFFC, 0x4A50)            # movea.l appInfo,a0; tst.w (a0) (appInfo->cmd)
bne_skip = len(m68k); m68k += w(0x6600)      # bne.s skip   (patched)
m68k += w(0x42A7)                            # clr.l -(a7)  userData
lea = len(m68k); m68k += w(0x41FA, 0x0000)   # lea arm(pc),a0 (patched)
m68k += w(0x2F08)                            # move.l a0,-(a7)
m68k += w(0x4E4F, 0xA45A)                    # PceNativeCall
m68k += w(0x508F)                            # addq.l #8,a7
skip = len(m68k)
m68k += w(0x2F2E, 0xFFF8, 0x2F2E, 0xFFF4, 0x2F2E, 0xFFFC)   # push globals, prevGlobals, appInfo
m68k += w(0x4E4F, 0xA090)                    # SysAppExit
m68k += w(0x4FEF, 0x000C)
exit_ = len(m68k)
m68k += w(0x7000, 0x4E5E, 0x4E75)            # moveq #0,d0; unlk a6; rts
while len(m68k) % 4: m68k += b'\x4e\x71'     # nop pad
armoff = len(m68k)
m68k[bne_exit + 1] = exit_ - (bne_exit + 2)
m68k[bne_skip + 1] = skip - (bne_skip + 2)
struct.pack_into('>h', m68k, lea + 2, armoff - (lea + 2))
code1 = bytes(m68k) + arm

res = [(b'code', 1, code1), (b'tAIN', 1000, b'SlotPeek\0'), (b'tver', 1000, b'0.2\0')]
now = PALM_TIME
hdr = bytearray(78); hdr[:32] = b'SlotPeek'.ljust(32, b'\0')
struct.pack_into('>HHIIIIIIII', hdr, 32, 0x0001, 1, now, now, 0, 0, 0, 0,
                 int.from_bytes(b'appl', 'big'), int.from_bytes(b'SlPk', 'big'))
struct.pack_into('>IIH', hdr, 68, 0, 0, len(res))
off = 78 + 10 * len(res) + 2; table = body = b''
for t, i, d in res:
    table += t + struct.pack('>HI', i, off + len(body)); body += d
    while (off + len(body)) % 4: body += b'\0'
open(os.path.join(BUILD, 'SlotPeek.prc'), 'wb').write(bytes(hdr) + table + b'\0\0' + body)
print('SlotPeek.prc', os.path.getsize(os.path.join(BUILD, 'SlotPeek.prc')), 'bytes; arm blob', len(arm), 'at code+', armoff)
