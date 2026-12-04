"""Read-only dump of MBR, FAT32 boot sector, FSInfo and FAT[0..2] of a card via udisks OpenForBackup. usage: bootsec.py sdX"""
import os, sys, struct, gi
gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib
dev = sys.argv[1]
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
r, fdl = bus.call_with_unix_fd_list_sync('org.freedesktop.UDisks2', f'/org/freedesktop/UDisks2/block_devices/{dev}',
    'org.freedesktop.UDisks2.Block', 'OpenForBackup', GLib.Variant('(a{sv})', ({},)), GLib.VariantType('(h)'), 0, 180000, None, None)
f = os.fdopen(fdl.get(r.unpack()[0]), 'rb')
mbr = f.read(512)
print('MBR sig', mbr[510:512].hex(), 'first bytes', mbr[:16].hex(), 'boot code non-zero', sum(1 for x in mbr[:440] if x), 'disk sig', mbr[440:446].hex())
for i in range(4):
    e = mbr[446 + 16 * i:462 + 16 * i]
    if e[4]:
        print('part', i, 'boot', hex(e[0]), 'type', hex(e[4]), 'start', struct.unpack('<I', e[8:12])[0], 'size', struct.unpack('<I', e[12:16])[0])
start = struct.unpack('<I', mbr[454:458])[0]
f.seek(start * 512); bs = f.read(512 * 3); b = bs[:512]
u16 = lambda o: struct.unpack('<H', b[o:o + 2])[0]; u32 = lambda o: struct.unpack('<I', b[o:o + 4])[0]
fld = dict(jmp=b[:3].hex(), oem=b[3:11], bps=u16(11), spc=b[13], rsvd=u16(14), nfats=b[16], rootent=u16(17), tot16=u16(19),
    media=hex(b[21]), fatsz16=u16(22), spt=u16(24), heads=u16(26), hidden=u32(28), tot32=u32(32), fatsz32=u32(36),
    extflags=hex(u16(40)), fsver=u16(42), rootclus=u32(44), fsinfo=u16(48), bkboot=u16(50), drv=hex(b[64]), bootsig=hex(b[66]),
    label=b[71:82], fstype=b[82:90], sig=b[510:512].hex())
for k, v in fld.items(): print(f'  {k} = {v}')
fi = bs[512 * fld['fsinfo']:512 * fld['fsinfo'] + 512]
print('FSInfo lead', fi[:4], 'struc', fi[484:488], 'free', struct.unpack('<I', fi[488:492])[0], 'next', struct.unpack('<I', fi[492:496])[0], 'trail', fi[508:512].hex())
f.seek(512); s1 = f.read(1024); print('absolute sectors 1-2 non-zero bytes:', sum(1 for x in s1 if x), 'lead', s1[:4], 'struc', s1[484:488], 'trail', s1[508:512].hex(), 'free', struct.unpack('<I', s1[488:492])[0], 'next', struct.unpack('<I', s1[492:496])[0])
clus = (fld['tot32'] - (fld['rsvd'] + fld['nfats'] * fld['fatsz32'])) // fld['spc']; print('clusters', clus)
for n in range(fld['nfats']):
    f.seek((start + fld['rsvd'] + n * fld['fatsz32']) * 512); fat = f.read(16)
    print(f'FAT{n} first entries', ' '.join(f'{struct.unpack("<I", fat[i:i+4])[0]:08x}' for i in range(0, 16, 4)))
