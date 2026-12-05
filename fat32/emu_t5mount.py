#!/usr/bin/env python3
"""Run the real FAT driver code (build/FAT32zF32.prc 'amdc') under Unicorn: Open, then VolumeMount on a card image.

    python3 emu_t5mount.py IMAGE [--prc PRC] [--dispatch] [--size] [--kb] [--open PATH] [--then IMAGE2] [--trace]
                           [--format [--card-sectors N] [--save PREFIX]] [--save-mounted PREFIX] [--read-all]

IMAGE is a raw copy of the start of the card (tools/carddump.py); reads past its end return zeros and are logged.
For a large card set EMU_COUNT=4000000000 (the mount reads the whole FAT).
Palm OS calls are answered by Python handlers below. Slot driver answers follow the iQue ROM's Mmcsd driver:
SlotCardInfo capabilityFlags = 1, card media type 'sdig' for SD, SlotPowerCheck = 0.
Every OS call is logged with its caller, so the log shows the exact path through the mount.
"""
import os, struct, sys
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_BLOCK, UC_HOOK_MEM_UNMAPPED
from unicorn.arm_const import *

HERE = __file__.rsplit('/', 1)[0]
PRC = sys.argv[sys.argv.index('--prc') + 1] if '--prc' in sys.argv else HERE + '/../build/FAT32zF32.prc'
p = open(PRC, 'rb').read()
_n = struct.unpack('>H', p[76:78])[0]
AMDC = p[struct.unpack('>4sHI', p[78 + 10 * (_n - 1):88 + 10 * (_n - 1)])[2]:]   # last resource = amdc
IMG = bytearray(open(sys.argv[1], 'rb').read())
FAIL = {}                                   # --fail-read SECTOR:ERR  -> SlotCardSectorRead of that sector returns ERR
for i, a in enumerate(sys.argv):
    if a == '--fail-read':
        sec, err = sys.argv[i + 1].split(':'); FAIL[int(sec)] = int(err, 16)
    if a == '--poke':                       # --poke OFFSET:HEXBYTES  patch the image (simulate wrong data read)
        o, hx = sys.argv[i + 1].split(':'); IMG[int(o, 0):int(o, 0) + len(bytes.fromhex(hx))] = bytes.fromhex(hx)
TRACE = '--trace' in sys.argv
MAXCHUNK = int(sys.argv[sys.argv.index('--maxchunk') + 1]) if '--maxchunk' in sys.argv else 1 << 30   # biggest block the heap can give

CB = 0x40000000                      # amdc load address
HOOK8, HOOK4, HOOKI = 0x50000000, 0x51000000, 0x52000000   # [sb-8] table, [sb-4] table, lazy imports
SBA = 0x60001000                     # r9 points here: [sb] = G0, [sb-8] = TB8, [sb-4] = TB4
G0 = 0x60004000
TB8, TB4 = 0x60010000, 0x60020000
LIBG, LIBG2 = 0x61000000, 0x62000000  # module globals ([G0+0x44], [G0+0x4c])
HEAP, HEAP_END = 0x70000000, 0x78000000
STACK = 0x7f000000
RET = 0x7e000000                     # return address for our top-level calls

mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
def mmap(a, n): mu.mem_map(a, n)
mmap(CB, (len(AMDC) + 0xfff) & ~0xfff); mu.mem_write(CB, AMDC)
BXLR = struct.pack('<I', 0xe12fff1e)                       # ARM bx lr
for h in (HOOK8, HOOK4, HOOKI):
    mmap(h, 0x2000); mu.mem_write(h, BXLR * 0x800)
mmap(0x60000000, 0x2000); mmap(G0, 0x1000); mmap(TB8, 0x2000); mmap(TB4, 0x2000)
mmap(LIBG, 0x40000); mmap(LIBG2, 0x40000); mmap(HEAP, HEAP_END - HEAP); mmap(STACK - 0x40000, 0x40000); mmap(RET, 0x1000)
mu.mem_write(RET, struct.pack('<I', 0xe12fff1e))
w32 = lambda a, v: mu.mem_write(a, struct.pack('<I', v & 0xffffffff))
r32 = lambda a: struct.unpack('<I', mu.mem_read(a, 4))[0]
r16 = lambda a: struct.unpack('<H', mu.mem_read(a, 2))[0]
w32(SBA, G0); w32(SBA - 8, TB8); w32(SBA - 4, TB4)
w32(G0 + 0x44, LIBG); w32(G0 + 0x4c, LIBG2)
w32(LIBG + 0x10, HOOKI)
for o in range(0, 0x2000, 4):
    w32(TB8 + o, HOOK8 + o); w32(TB4 + o, HOOK4 + o)

heap = [HEAP]
allocs = {}
def alloc(n, why):
    a = (heap[0] + 15) & ~15
    heap[0] = a + max(n, 1)
    allocs[a] = n
    mu.mem_write(a, b'\0' * max(n, 1))
    return a

def cstr(a, n=80):
    b = bytes(mu.mem_read(a, n)); return b.split(b'\0')[0].decode('latin1')

def fcc(v): return struct.pack('>I', v).decode('latin1')

writes = []
READALL = '--read-all' in sys.argv          # slot driver that reads every sector asked for
SPARSE = {}                                  # sectors written beyond the image end
CARD_SECTORS = int(sys.argv[sys.argv.index('--card-sectors') + 1]) if '--card-sectors' in sys.argv else 0
def sector_rw(write, sector, buf, countp):
    # As the iQue ROM Mmcsd driver: SectorWrite (0x200c0788) loops in pieces of 128 and writes them all;
    # SectorRead (0x200c00b0 -> 0x200bf7c6) reads at most 128 and returns that count.
    n = r32(countp) if write or READALL else min(r32(countp), 0x80)
    w32(countp, n)
    off = sector * 512
    if write:
        data = bytes(n * 512) if buf == 0 else bytes(mu.mem_read(buf, n * 512))   # NULL buffer = write zeros
        writes.append((sector, n))
        for i in range(n):
            o2 = off + i * 512
            if o2 + 512 <= len(IMG): IMG[o2:o2 + 512] = data[i * 512:i * 512 + 512]
            else: SPARSE[sector + i] = data[i * 512:i * 512 + 512]
        return 0
    if sector in FAIL: return FAIL[sector]
    if off + n * 512 > len(IMG):
        mu.mem_write(buf, b''.join(SPARSE.get(sector + i, bytes(IMG[off + i * 512:off + i * 512 + 512]).ljust(512, b'\0'))
                                   for i in range(n)))
        return 0
    mu.mem_write(buf, bytes(IMG[off:off + n * 512]))
    return 0

def args(k):
    regs = [mu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
    sp = mu.reg_read(UC_ARM_REG_SP)
    return regs + [r32(sp + 4 * i) for i in range(k - 4)] if k > 4 else regs[:k]

class Stop(Exception): pass
TICKS = [1000]

def os_call(table, off):
    lr = mu.reg_read(UC_ARM_REG_LR) - CB - 1
    a = args(6)
    name, ret = None, 0
    if table == 8:
        if off == 0x5b0: name = f'MemSet({a[0]:#x},{a[1]:#x},{a[2]})'; mu.mem_write(a[0], bytes([a[2] & 0xff]) * a[1])
        elif off == 0x558: name = f'MemMove({a[0]:#x},{a[1]:#x},{a[2]})'; mu.mem_write(a[0], bytes(mu.mem_read(a[1], a[2])))
        elif off == 0x4c0:
            x, y = bytes(mu.mem_read(a[0], a[2])), bytes(mu.mem_read(a[1], a[2]))
            ret = 0 if x == y else (1 if x > y else -1); name = f'MemCmp({x!r},{y!r})'
        elif off == 0x424: name = f'FtrGet({fcc(a[0])},{a[1]}) -> not found'; ret = 0x0c02
        elif off == 0x4bc:
            ret = alloc(a[1], 'chunk') if a[1] <= MAXCHUNK else 0
            name = f'MemChunkNew(heap {a[0]}, {a[1]} bytes, attr {a[2]:#x}) = {ret:#x}'
        elif off == 0x4b8: name = f'MemChunkFree({a[0]:#x})'
        elif off == 0x9a4:   # TxtConvertEncoding(new, state, src, &srcBytes, srcEnc, dst, &dstBytes, dstEnc, ...): ASCII copy
            b = args(8); n = r16(b[3])
            if b[5]: mu.mem_write(b[5], bytes(mu.mem_read(b[2], n))); mu.mem_write(b[6], struct.pack('<H', n))
            name = f'TxtConvertEncoding({cstr(b[2], n)!r}, {n} bytes, enc {b[4]} -> {b[7]})'
        elif off == 0x928: TICKS[0] += 1; ret = TICKS[0]; name = 'TimGetTicks'
        elif off == 0x97c: name = f'TxtByteAttr({a[0]:#x}) -> 0 (single-byte)'
        elif off == 0x798:
            ret = 0
            while mu.mem_read(a[0] + ret, 1)[0]: ret += 1
            name = f'StrLen("{cstr(a[0], ret + 1)}")'
        elif off == 0x584: ret = alloc(a[0], 'ptr'); name = f'MemPtrNew({a[0]}) = {ret:#x}'
        elif off == 0x598: name = f'MemPtrSetOwner({a[0]:#x},{a[1]})'
        elif off == 0x27c:
            print(f'  [{lr:#06x}] ErrDisplayFileLineMsg("{cstr(a[0])}", line {a[1]} ({a[1]:#x}), "{cstr(a[2])}")  -> FATAL ALERT on device')
            raise Stop()
        elif off == 0x120: name = f'DmCreateDatabase("{cstr(a[0])}", {fcc(a[1])}, {fcc(a[2])}, resDB {a[3]})'
        elif off == 0x6dc: name = f'SlotPowerCheck(lib {a[0]}, slot {a[1]}, flags {a[2]}, rd {a[3]}, wr {a[4]})'
        elif off == 0x6c4: name = f'SlotCardSectorRead(sector {a[2]}, x{r32(a[4])})'; ret = sector_rw(False, a[2], a[3], a[4])
        elif off == 0x6c8: name = f'SlotCardSectorWrite(sector {a[2]}, x{r32(a[4])})'; ret = sector_rw(True, a[2], a[3], a[4])
        elif off == 0x6ac: name = 'SlotCardLowLevelFormat -> 0 (the iQue driver erases nothing)'
        elif off == 0x6b4:   # SlotCardMetrics, filled as the iQue ROM Mmcsd driver does (FUN_200c0612)
            t = CARD_SECTORS or len(IMG) // 512
            spb = 0x10 if t < 0x3f60 else 0x20 if t < 0x1fb000 else 0x40
            pt = 1 if t < 0x7fa8 else 4 if t < 0x10000 else 6
            start = next(v for lim, v in ((0x1f60, 0x1b), (0x3f60, 0x19), (0x7fa8 - 0xe8, 0x39), (0xfd80, 0x33), (0x1fb00, 0x27),
                                          (0x3f600, 0x5f), (0x7ec00, 0x5f), (0xfd800, 0xe1), (1 << 32, 0xe3)) if t < lim)
            if os.environ.get('METRICS') == 'powersdhc':   # PowerSDHC's slot driver: size and sector size only
                spb, pt, start = 0, 0, 0
                mu.mem_write(a[2], struct.pack('<IHHHHBBBBII', t, 512, 0, 0, 0, 0, 0, 0xff, 0, 0, 0))
            else:
                mu.mem_write(a[2], struct.pack('<IHHHHBBBBII', t, 512, 0, 0, 0, spb, pt, 0, 0, start, t - start))
            name = f'SlotCardMetrics -> {t} sectors, {spb} per block, type {pt}, start {start}'
        elif off == 0x6b0: name = 'SlotCardMediaType -> sdig'; w32(a[2], 0x73646967)
        elif off == 0x6a4:
            name = 'SlotCardInfo -> capabilityFlags 1'
            mu.mem_write(a[2], struct.pack('<I', 1) + b'\0' * (4 + 32 * 3))
    elif table == 'I':
        if off == 0x74: name = 'import+0x74 ()'; ret = 0x1234
        elif off == 0x38:   # copy a 68k (big-endian) struct to native, per descriptor bytes (count<<4 | size), 0 = end
            dst, src, desc = a[1], a[2], a[3]
            d = desc; so = 0
            while True:
                c = mu.mem_read(d, 1)[0]; d += 1
                if c == 0: break
                cnt, sz = c >> 4, c & 0xf
                for _ in range(cnt):
                    v = bytes(mu.mem_read(src + so, sz)); mu.mem_write(dst + so, v[::-1]); so += sz
            name = f'import+0x38 copy68k({so} bytes)'
    if name is None:
        print(f'  [{lr:#06x}] UNHANDLED table {table} +{off:#x} args {[hex(x) for x in a[:5]]}')
        raise Stop()
    print(f'  [{lr:#06x}] {name}' + (f' = {ret:#x}' if ret and off not in (0x4bc, 0x584) else ''))
    mu.reg_write(UC_ARM_REG_R0, ret & 0xffffffff)

def hook_code(uc, addr, size, _):
    try:
        if HOOK8 <= addr < HOOK8 + 0x2000: os_call(8, addr - HOOK8)
        elif HOOK4 <= addr < HOOK4 + 0x2000: os_call(4, addr - HOOK4)
        elif HOOKI <= addr < HOOKI + 0x2000: os_call('I', addr - HOOKI)
    except Stop:
        uc.emu_stop(); stopped[0] = True
stopped = [False]
mu.hook_add(UC_HOOK_CODE, hook_code, begin=HOOK8, end=HOOKI + 0x2000)
blocks = []
def hook_block(uc, addr, size, _):
    if CB <= addr < CB + len(AMDC): blocks.append(addr - CB)
mu.hook_add(UC_HOOK_BLOCK, hook_block)
def hook_bad(uc, access, addr, size, value, _):
    print(f'  !! unmapped access {addr:#x} at pc {uc.reg_read(UC_ARM_REG_PC) - CB:#x}'); return False
mu.hook_add(UC_HOOK_MEM_UNMAPPED, hook_bad)

def call(thumb_off, *a, arm=False):
    stopped[0] = False; blocks.clear()
    for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), a): mu.reg_write(r, v)
    mu.reg_write(UC_ARM_REG_SB, SBA); mu.reg_write(UC_ARM_REG_SP, STACK - 0x100); mu.reg_write(UC_ARM_REG_LR, RET)
    for i, v in enumerate(a[4:]): w32(STACK - 0x100 + 4 * i, v)          # arguments 5 and up on the stack
    try:
        mu.emu_start(CB + thumb_off if arm else CB + thumb_off | 1, RET, count=int(os.environ.get("EMU_COUNT", 50_000_000)))
    except UcError as e:
        print(f'  !! {e} at pc {mu.reg_read(UC_ARM_REG_PC) - CB:#x}, last blocks', ' '.join(f'{b:x}' for b in blocks[-12:]))
        return None
    if stopped[0]: return None
    return mu.reg_read(UC_ARM_REG_R0)

DISPATCH = '--dispatch' in sys.argv          # call through the library dispatch table, as the iQue VFS does
ent = lambda k: 0x24 + 4 * k
if DISPATCH:
    print('APIVersion (dispatch 4):'); r = call(ent(4), arm=True); print(f'  = {r}')
print('Open:')
r = call(ent(0), 5, arm=True) if DISPATCH else call(0x10a, 5)
print(f'Open returned {r:#x}' if r is not None else 'Open stopped')
if DISPATCH:
    TYP = alloc(4, 'fstype')
    print('FilesystemType (dispatch 6):'); r = call(ent(6), TYP, arm=True); print(f'  = {r}, type {fcc(r32(TYP))}')

def save(pre):
    """PREFIX.card (the whole card) and PREFIX.part (partition 1), sparse files."""
    total = CARD_SECTORS or len(IMG) // 512
    start, size = struct.unpack('<II', IMG[454:462])
    for name, first, n in (('.card', 0, total), ('.part', start, size)):
        with open(pre + name, 'wb') as f:
            f.truncate(n * 512)
            lo, hi = first * 512, min(len(IMG), (first + n) * 512)
            if hi > lo: f.seek(0); f.write(IMG[lo:hi])
            for sec, d in SPARSE.items():
                if first <= sec < first + n: f.seek((sec - first) * 512); f.write(d)
    print(f'saved {pre}.card ({total} sectors) and {pre}.part (start {start}, {size} sectors)')

if '--format' in sys.argv:            # --format: VolumeFormat (dispatch 25) on the card first, then mount what it wrote
    print('VolumeFormat:')
    FP = alloc(16, 'fparams'); mu.mem_write(FP, struct.pack('>HHIHH', 1, 0, 0x6c696273, 7, 1))
    r = call(ent(25), FP, arm=True)
    print(f'VolumeFormat returned {r:#x}' if r is not None else 'VolumeFormat stopped')
    print('sector writes:', [(s_, n_) for s_, n_ in writes][:40], '...' if len(writes) > 40 else '', len(writes), 'writes')
    writes.clear()
    if '--save' in sys.argv: save(sys.argv[sys.argv.index('--save') + 1])

print('VolumeMount:')
PARAMS = alloc(16, 'params')        # VFSSlotMountParamType, big-endian (68k)
mu.mem_write(PARAMS, struct.pack('>HHIHH', 1, 0, 0x6c696273, 7, 1))   # volRefNum 1, 'libs', slotLibRefNum 7, slotRefNum 1
r = call(ent(26), PARAMS, arm=True) if DISPATCH else call(0x1150, PARAMS)
path = [b for b in blocks if 0x1150 <= b < 0x1890]
print(f'VolumeMount returned {r:#x}' if r is not None else 'VolumeMount stopped')
print('mount blocks:', ' '.join(f'{b:x}' for b in path))
print('sector writes:', writes)
if '--save-mounted' in sys.argv: save(sys.argv[sys.argv.index('--save-mounted') + 1])

if '--then' in sys.argv:             # --then IMG2: VolumeUnmount (dispatch 27), swap the card image, mount again
    print('VolumeUnmount:'); r = call(ent(27), 1, arm=True); print(f'VolumeUnmount returned {r:#x}' if r is not None else 'VolumeUnmount stopped')
    IMG[:] = open(sys.argv[sys.argv.index('--then') + 1], 'rb').read()
    print('VolumeMount (second card):')
    mu.mem_write(PARAMS, struct.pack('>HHIHH', 1, 0, 0x6c696273, 7, 1))
    r = call(ent(26), PARAMS, arm=True)
    print(f'VolumeMount returned {r:#x}' if r is not None else 'VolumeMount stopped')

if '--size' in sys.argv:             # VolumeSize(volRefNum, &used, &total) after the mount
    U = alloc(4, 'used'); T = alloc(4, 'total')
    r = call(ent(31), 1, U, T, arm=True) if DISPATCH else call(0xbec, 1, U, T)
    print(f'VolumeSize returned {r:#x}: used {r32(U)} total {r32(T)} free {r32(T) - r32(U)}' if r is not None else 'VolumeSize stopped')

for i, a in enumerate(sys.argv):     # --open PATH: FileOpen(volRefNum, path, vfsModeRead, &fileRef) after the mount
    if a == '--open':
        p = sys.argv[i + 1].encode() + b'\0'; P = alloc(len(p) + 3 & ~3, 'path'); mu.mem_write(P, p); FR = alloc(4, 'fileref')
        r = call(ent(8), 1, P, 2, FR, arm=True) if DISPATCH else None
        print(f'FileOpen {sys.argv[i + 1]} returned {r:#x} ref {r32(FR):#x}' if r is not None else f'FileOpen {sys.argv[i + 1]} stopped')

if '--kb' in sys.argv:               # 'zF32'/1 through CustomControl (dispatch 5): real sizes in KB for Card Info GB
    V = alloc(8, 'kb'); L = alloc(4, 'kblen'); mu.mem_write(V, struct.pack('>HHI', 1, 0, 0)); mu.mem_write(L, struct.pack('>H', 8))
    r = call(ent(5), 0x7a463332, 1, V, L, arm=True)
    u, t = struct.unpack('>II', mu.mem_read(V, 8))
    print(f'CustomControl zF32/1 returned {r:#x}: used {u} KB total {t} KB = {t / 1048576:.2f} GB' if r is not None else 'CustomControl stopped')
    mu.mem_write(V, struct.pack('>HHI', 5, 0, 0)); r = call(ent(5), 0x7a463332, 1, V, L, arm=True)
    print(f'CustomControl zF32/1, unknown volume: {r:#x}' if r is not None else 'CustomControl stopped')
    r = call(ent(5), 0x12345678, 1, V, L, arm=True)
    print(f'CustomControl other creator (original code): {r:#x}' if r is not None else 'CustomControl (original) stopped')
