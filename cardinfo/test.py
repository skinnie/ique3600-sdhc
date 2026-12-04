#!/usr/bin/env python3
"""Unicorn (68k) test of CardInfoGB's code 1: new_volsize and new_units, with the Palm traps stubbed."""
import os, struct, sys
B = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build')
from unicorn import Uc, UC_ARCH_M68K, UC_MODE_BIG_ENDIAN, UC_HOOK_INTR, UC_HOOK_CODE
from unicorn.m68k_const import *
d = open(os.path.join(B, 'CardInfoGB.prc'), 'rb').read()
n = struct.unpack('>H', d[76:78])[0]
ents = [struct.unpack('>4sHI', d[78 + 10 * i:88 + 10 * i]) for i in range(n)]
k = next(i for i, e in enumerate(ents) if e[0] == b'code' and e[1] == 1)
code = d[ents[k][2]:ents[k + 1][2]]
syms = {l.split()[2]: int(l.split()[0], 16) for l in open(os.path.join(B, 'cardinfo.syms')) if len(l.split()) == 3}
CB, STK, DATA, RET = 0x10000, 0x80000, 0x90000, 0x60000
ok = True
def check(name, got, want):
    global ok; g = got == want; ok &= g; print(('PASS' if g else 'FAIL'), name, got if g else f'{got!r} want {want!r}')

def run(entry, stack_args, traps, a5=None):
    mu = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN); mu.ctl_set_cpu_model(UC_CPU_M68K_M68000)   # default model is ColdFire
    mu.mem_map(CB, 0x10000); mu.mem_write(CB, code); mu.mem_map(STK - 0x10000, 0x10000); mu.mem_map(DATA, 0x10000); mu.mem_map(RET, 0x1000)
    sp = STK - 0x100 - len(stack_args) - 4
    mu.mem_write(sp, struct.pack('>I', RET) + stack_args)
    mu.reg_write(UC_M68K_REG_A7, sp); mu.reg_write(UC_M68K_REG_A5, DATA + 0x8000)
    calls = []
    def code_hook(uc, addr, size, _):
        if addr >= CB and bytes(uc.mem_read(addr, 2)) == b'\x4e\x4f':            # trap #15 + selector word: emulate, skip
            trap = struct.unpack('>H', uc.mem_read(addr + 2, 2))[0]
            traps(uc, trap, uc.reg_read(UC_M68K_REG_D2) & 0xff, uc.reg_read(UC_M68K_REG_A7), calls)
            uc.reg_write(UC_M68K_REG_PC, addr + 4)
    mu.hook_add(UC_HOOK_CODE, code_hook)
    mu.emu_start(CB + entry, RET, count=100000)
    return mu, calls, sp

r32 = lambda mu, a: struct.unpack('>I', mu.mem_read(a, 4))[0]
r16 = lambda mu, a: struct.unpack('>H', mu.mem_read(a, 2))[0]
U, T = DATA + 0x100, DATA + 0x104

def vfs(sizes, custom):
    def h(uc, trap, sel, sp, calls):
        assert trap == 0xa348
        if sel == 31:
            vol, up, tp = r16(uc, sp), r32(uc, sp + 2), r32(uc, sp + 6); calls.append(('size', vol, up, tp))
            uc.mem_write(up, struct.pack('>I', sizes[0])); uc.mem_write(tp, struct.pack('>I', sizes[1])); uc.reg_write(UC_M68K_REG_D0, 0)
        elif sel == 1:
            fs, api, s, vp, lp = r32(uc, sp), r32(uc, sp + 4), r16(uc, sp + 8), r32(uc, sp + 10), r32(uc, sp + 14)
            calls.append(('custom', fs, api, s, r16(uc, vp), r16(uc, lp)))
            if custom: uc.mem_write(vp, struct.pack('>II', *custom)); uc.reg_write(UC_M68K_REG_D0, 0)
            else: uc.reg_write(UC_M68K_REG_D0, 0x2a04)
        else: raise RuntimeError(sel)
    return h
args = struct.pack('>HII', 7, U, T)
mu, calls, sp = run(syms['new_volsize'], args, vfs((73318400, 513015808), None))
check('fallback: bytes>>10', (r32(mu, U), r32(mu, T)), (73318400 >> 10, 513015808 >> 10))
check('calls', calls, [('size', 7, U, T), ('custom', 0x7a463332, 0x7a463332, 1, 7, 8)])
check('stack balanced', mu.reg_read(UC_M68K_REG_A7), sp + 4)
mu, calls, sp = run(syms['new_volsize'], args, vfs((0, 0xffffffff), (3400000, 61098144)))
check('driver KB values used', (r32(mu, U), r32(mu, T)), (3400000, 61098144))

def strs(uc, trap, sel, sp, calls):
    assert trap == 0xa2de                                   # StrPrintF(buf, fmt, ...)
    buf, fmt = r32(uc, sp), r32(uc, sp + 4)
    f = bytes(uc.mem_read(fmt, 32)).split(b'\0')[0].decode(); a = sp + 8; out = ''; i = 0
    while i < len(f):
        if f[i] == '%':
            if f[i + 1:i + 3] == 'lu': out += str(r32(uc, a)); a += 4; i += 3; continue
            if f[i + 1] == 's': out += bytes(uc.mem_read(r32(uc, a), 16)).split(b'\0')[0].decode(); a += 4; i += 2; continue
        out += f[i]; i += 1
    uc.mem_write(buf, out.encode() + b'\0'); calls.append(out)
BUF = DATA + 0x200
def units(kb):
    def setup_strings(uc):
        pass
    mu = None
    # unit name pointers the original routine reads: -$17a(a5) Bytes, -$170 KB, -$166 MB
    def traps(uc, trap, sel, sp, calls): strs(uc, trap, sel, sp, calls)
    m = Uc  # placeholder
    mu, calls, sp = run_units(kb, traps)
    return calls[-1]
def run_units(kb, traps):
    mu = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN); mu.ctl_set_cpu_model(UC_CPU_M68K_M68000)   # default model is ColdFire
    mu.mem_map(CB, 0x10000); mu.mem_write(CB, code); mu.mem_map(STK - 0x10000, 0x10000); mu.mem_map(DATA, 0x10000); mu.mem_map(RET, 0x1000)
    A5 = DATA + 0x8000
    for off, s, at in ((-0x17a, b'Bytes\0', 0x300), (-0x170, b'KB\0', 0x310), (-0x166, b'MB\0', 0x320)):
        mu.mem_write(DATA + at, s); mu.mem_write(A5 + off, struct.pack('>I', DATA + at))
    sp = STK - 0x100 - 12
    mu.mem_write(sp, struct.pack('>III', RET, BUF, kb)); mu.reg_write(UC_M68K_REG_A7, sp); mu.reg_write(UC_M68K_REG_A5, A5)
    calls = []
    def code_hook(uc, addr, size, _):
        if addr >= CB and bytes(uc.mem_read(addr, 2)) == b'\x4e\x4f':
            trap = struct.unpack('>H', uc.mem_read(addr + 2, 2))[0]
            traps(uc, trap, 0, uc.reg_read(UC_M68K_REG_A7), calls); uc.reg_write(UC_M68K_REG_PC, addr + 4)
    mu.hook_add(UC_HOOK_CODE, code_hook)
    try: mu.emu_start(CB + syms['new_units'], RET, count=200000)
    except Exception as e: print('  stopped at', hex(mu.reg_read(UC_M68K_REG_PC) - CB), e); raise
    assert mu.reg_read(UC_M68K_REG_A7) == sp + 4
    return mu, calls, sp
for kb, want in ((61098144, '58.2 GB'), (1048576, '1.0 GB'), (2097151, '1.9 GB'), (4194304, '4.0 GB'), (500992, None), (300, None), (0, None)):
    got = units(kb); print(f'  {kb} KB -> "{got}"')
    if want: check(f'{kb} KB', got, want)
print('ALL PASS' if ok else 'SOME FAILED')
