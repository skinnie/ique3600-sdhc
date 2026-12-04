#!/usr/bin/env python3
"""Run SlotPeek's ARM part under Unicorn with a fake slot table; print what it would draw."""
import os, struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import *
arm = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'slotpeek.bin'), 'rb').read()
CB, STK, R9, TBL, G, RET, C68 = 0x100000, 0x300000, 0x1ff00028, 0x1ff01000, 0x00240000, 0x400000, 0x500000
mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
for a, n in ((CB, 0x10000), (STK - 0x10000, 0x10000), (0x1ff00000, 0x10000), (G & ~0xfff, 0x1000), (RET, 0x1000), (C68, 0x1000)): mu.mem_map(a, n)
mu.mem_write(CB, arm); mu.mem_write(R9 + 0xc, struct.pack('<I', TBL)); mu.mem_write(TBL + 0x48, struct.pack('<I', G))
S = G + 0x24
mu.mem_write(S, struct.pack('<I', 1)); mu.mem_write(S + 6, bytes([1, 0, 0, 0, 2, 0x29])); mu.mem_write(S + 0xc, struct.pack('<I', 0x00ff8000))
mu.mem_write(S + 0x34, struct.pack('<I', 0x1e800000)); mu.mem_write(S + 0x40, bytes([9, 0, 0, 0])); mu.mem_write(S + 0x4c, struct.pack('<HH', 0x3f00, 0xff80))
mu.mem_write(C68, bytes.fromhex('1eff2fe1'))    # bx lr
lines = []
def hook(uc, addr, size, _):
    if addr == C68:
        trap = uc.reg_read(UC_ARM_REG_R1); a = uc.reg_read(UC_ARM_REG_R2)
        if trap == 0x220:
            p, n = struct.unpack('>IH', uc.mem_read(a, 6)); lines.append(bytes(uc.mem_read(p, n)).decode())
from unicorn import UC_HOOK_CODE
mu.hook_add(UC_HOOK_CODE, hook, begin=C68, end=C68 + 4)
mu.reg_write(UC_ARM_REG_R9, R9); mu.reg_write(UC_ARM_REG_SP, STK - 0x100); mu.reg_write(UC_ARM_REG_LR, RET)
mu.reg_write(UC_ARM_REG_R0, 0); mu.reg_write(UC_ARM_REG_R1, 0); mu.reg_write(UC_ARM_REG_R2, C68)
mu.emu_start(CB, RET, count=1000000)
print('\n'.join(lines)); print('returned', mu.reg_read(UC_ARM_REG_R0))
rows = lines[1:]
assert lines[0].startswith('SlotPeek 0.2 mem 00240000'), lines
assert len(rows) == 9 and rows[1].startswith('00 01000000 0000'), rows
assert rows[1] == '00 01000000 00000100 0000 0229'.replace(' 0000 0229', ' 00000229'), rows[1]
assert rows[4].startswith('24 ') and rows[5] == '30 00000000 0000801e 00000000', rows
print('PASS')
