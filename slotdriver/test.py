#!/usr/bin/env python3
"""Run the new slot driver code from build/MmcsdSDHC12.prc under Unicorn (pip install unicorn).

The driver functions that touch the hardware (send a command, wait, read a response, identify, init) are replaced
by stubs, so this checks the new logic only: two-pass init, CMD8 only in pass 2, the ACMD41 argument, the SDHC
address shift and capacity, and the four address helpers. It says nothing about real cards.
"""
import os, struct, sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import *
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import BUILD, syms

d = open(os.path.join(BUILD, 'MmcsdSDHC12.prc'), 'rb').read()
off = struct.unpack('>I', d[84:88])[0]; end = struct.unpack('>I', d[94:98])[0]
ROMB, LOAD = 0x200be8a8, 0x10040000          # linked address, pretend RAM load address
code = bytearray(d[off:end])
sym = syms(os.path.join(BUILD, 'slotdriver.syms'))
reloc = lambda a: a - ROMB + LOAD
STUB = {0x200bea66: 'wait_status', 0x200be9b6: 'clk_ctl', 0x200bebb8: 'send_cmd', 0x200be9ec: 'read_resp',
        0x200bfcf2: 'identify', 0x200bff26: 'init'}
for a in STUB:
    code[a - ROMB:a - ROMB + 4] = bytes.fromhex('00be7047')      # bkpt ; bx lr
G = 0x30000000; S = G + 0x24; SB = 0x30100000; STACK = 0x30200000; RET = 0x10000000
ok = True


def check(name, got, want):
    global ok
    good = got == want; ok &= good
    print(f'{"PASS" if good else "FAIL"} {name}: got {got!r}' + ('' if good else f' want {want!r}'))


def run(fn, regs=None, setup=None, ret=None):
    """Run one new function. ret: stub name -> r0 value (or list of values, one per call). Returns (mu, log)."""
    ret = {k: (list(v) if isinstance(v, list) else v) for k, v in (ret or {}).items()}
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB); log = []
    mu.mem_map(LOAD & ~0xfff, 0x10000); mu.mem_write(LOAD, bytes(code))
    mu.mem_map(G, 0x1000); mu.mem_map(SB - 0x1000, 0x2000); mu.mem_map(STACK - 0x10000, 0x10000)
    mu.mem_map(RET, 0x1000); mu.mem_write(RET, bytes.fromhex('00be00be'))
    mu.mem_write(SB + 0xc, struct.pack('<I', SB + 0x100)); mu.mem_write(SB + 0x100 + 0x48, struct.pack('<I', G))
    if setup: setup(mu)
    mu.reg_write(UC_ARM_REG_SB, SB); mu.reg_write(UC_ARM_REG_SP, STACK - 0x100); mu.reg_write(UC_ARM_REG_LR, RET | 1)
    for r, v in (regs or {}).items(): mu.reg_write(r, v)
    pc = reloc(sym[fn]) | 1
    while True:
        try:
            mu.emu_start(pc, RET + 0x100, count=20000)
        except Exception as e:
            p = mu.reg_read(UC_ARM_REG_PC)
            if p in (RET, RET + 2): return mu, log
            name = STUB.get(p - LOAD + ROMB)
            if not name: raise RuntimeError(f'stopped at {p:#x}: {e}')
            log.append((name,) + tuple(mu.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)))
            v = ret.get(name, 0); v = v.pop(0) if isinstance(v, list) else v
            mu.reg_write(UC_ARM_REG_R0, v); pc = (p + 2) | 1
            continue
        raise RuntimeError('did not return')


w16 = lambda mu, a, v: mu.mem_write(a, struct.pack('<H', v))
w32 = lambda mu, a, v: mu.mem_write(a, struct.pack('<I', v))
r32 = lambda mu, a: struct.unpack('<I', mu.mem_read(a, 4))[0]
flag = lambda mu: mu.mem_read(S + 0x41, 1)[0]
R = lambda mu, r: mu.reg_read(r)
pass2 = lambda mu: w32(mu, S + 0x40, 0x109)      # shift 9, S+0x41 = 1 (pass 2)
pass1 = lambda mu: w32(mu, S + 0x40, 0x009)

# 1. After CMD0: pass 1 sends nothing new; pass 2 sends CMD8 and records whether the card answered.
mu, log = run('cmd8_after_cmd0', {UC_ARM_REG_R0: 0x10}, pass1)
check('pass 1: no CMD8', ([l[0] for l in log], flag(mu)), (['wait_status'], 0))
mu, log = run('cmd8_after_cmd0', {UC_ARM_REG_R0: 0x10}, pass2, {'wait_status': [0, 0]})
check('pass 2: CMD8 sequence', [l[0] for l in log], ['wait_status', 'clk_ctl', 'send_cmd', 'clk_ctl', 'wait_status', 'read_resp'])
check('pass 2: CMD8 argument', log[2][1:], (8, 0, 0x1aa, 1))
check('pass 2: answered -> flag 1', flag(mu), 1)
mu, log = run('cmd8_after_cmd0', {UC_ARM_REG_R0: 0x10}, pass2, {'wait_status': [0, 2]})
check('pass 2: no answer -> flag 0, no response read', (flag(mu), 'read_resp' in [l[0] for l in log]), (0, False))

# 2. ACMD41 argument: HCS only when the flag is set; r2/r3 untouched.
for f, want in ((1, 0x4018), (0, 0x18)):
    mu, _ = run('acmd41_arg', {UC_ARM_REG_R2: 0x22, UC_ARM_REG_R3: 0x33}, lambda mu, f=f: mu.mem_write(S + 0x40, bytes([9, f])))
    check(f'ACMD41 flag {f}', tuple(R(mu, x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)), (0x29, want, 0x22, 0x33))

# 3. Two-pass init: the ROM conversation first, the SDHC one only if that fails.
for res, calls, want_r0, want_flag in (([0], 1, 0, 0), ([0x2903, 0], 2, 0, 1), ([0x2903, 0x2904], 2, 0x2904, 1)):
    mu, log = run('init_two', {UC_ARM_REG_R4: 0x44, UC_ARM_REG_R5: 0x55, UC_ARM_REG_R7: 0x77}, pass2, {'init': res})
    check(f'init_two {[hex(x) for x in res]}', ([l[0] for l in log], R(mu, UC_ARM_REG_R0), flag(mu),
          tuple(R(mu, x) for x in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP))),
          (['init'] * calls, want_r0, want_flag, (0x44, 0x55, 0x77, STACK - 0x100)))


# 4. identify hook: shift from CCS (SD only), capacity from CSD v2.
def card(kind, ocr_hw, csd_struct, csize=0, v1cap=0x7a00000):
    def s(mu):
        mu.mem_write(S + 0x0a, bytes([kind])); w16(mu, S + 0x4c, ocr_hw); w16(mu, S + 0x22, csd_struct << 14)
        w16(mu, S + 0x28, (csize >> 16) & 0x3f | 0x5b00); w16(mu, S + 0x2a, csize & 0xffff)
        w32(mu, S + 0x34, v1cap); mu.mem_write(S + 0x40, bytes([0x99, 1]))
    return s
mu, _ = run('identify_hook', setup=card(2, 0x3fc0, 1, 0xed3f))
check('SDHC: shift 0, sectors, flag kept', (mu.mem_read(S + 0x40, 2)[0], r32(mu, S + 0x34), flag(mu), R(mu, UC_ARM_REG_R0)),
      (0, (0xed3f + 1) * 1024, 1, 0))
mu, _ = run('identify_hook', setup=card(2, 0x3f80, 0))
check('SD v1: shift 9, capacity untouched', (mu.mem_read(S + 0x40, 1)[0], r32(mu, S + 0x34)), (9, 0x7a00000))
mu, _ = run('identify_hook', setup=card(1, 0x3fc0, 1, 0x1234))
check('MMC: CCS ignored', (mu.mem_read(S + 0x40, 1)[0], r32(mu, S + 0x34)), (9, 0x7a00000))
mu, _ = run('identify_hook', setup=card(2, 0x3fc0, 1, 0xed3f), ret={'identify': 0x1234})
check('identify error passed through', (R(mu, UC_ARM_REG_R0), r32(mu, S + 0x34)), (0x1234, 0x7a00000))

# 5. Address helpers: sector << shift for reads and writes, address >> shift for the cache flush.
for shift in (9, 0):
    sec = 0x3a5c1f
    sh = lambda mu, shift=shift: w32(mu, S + 0x40, shift)
    mu, _ = run('addr_w1', {UC_ARM_REG_R0: sec}, sh)
    check(f'write 1, shift {shift}', (R(mu, UC_ARM_REG_R7), R(mu, UC_ARM_REG_R0)), ((sec << shift) & 0xffffffff, 0))
    mu, _ = run('addr_w2', {UC_ARM_REG_R0: sec}, sh)
    check(f'write 2, shift {shift}', (R(mu, UC_ARM_REG_R0), R(mu, UC_ARM_REG_R2)), ((sec << shift) & 0xffffffff, SB))
    mu, _ = run('addr_r1', {UC_ARM_REG_R0: sec}, sh)
    check(f'read, shift {shift}', (R(mu, UC_ARM_REG_R0), r32(mu, STACK - 0x100 + 0x20)), ((sec << shift) & 0xffffffff,) * 2)
    def fs(mu, shift=shift): w32(mu, S + 0x40, shift); w16(mu, G + 0x200 + 4, 0xbeef)
    mu, _ = run('addr_f', {UC_ARM_REG_R0: (sec << shift) & 0xffffffff, UC_ARM_REG_R4: G + 0x200}, fs)
    check(f'flush, shift {shift}', (R(mu, UC_ARM_REG_R2), R(mu, UC_ARM_REG_R1)), (sec, 0xbeef))

# 6. Patch sites point at the new code; the SlotCardInfo exit is untouched.
for site, fn in ((0x200c0054, 'init_two'), (0x200c035c, 'init_two'), (0x200bff5c, 'cmd8_after_cmd0')):
    hi, lo = struct.unpack('<HH', code[site - ROMB:site - ROMB + 4])
    o = (hi & 0x7ff) << 11 | (lo & 0x7ff); o -= (1 << 22) if o & (1 << 21) else 0
    check(f'site {site:#x} -> {fn}', site + 4 + 2 * o, sym[fn])
check('SlotCardInfo exit untouched', code[0x200c0334 - ROMB:0x200c0338 - ROMB].hex(), '0fb0f0bc')

print('ALL PASS' if ok else 'SOME FAILED'); sys.exit(0 if ok else 1)
