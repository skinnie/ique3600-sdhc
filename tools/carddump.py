"""Read-only copy of the first N MiB of a card via udisks OpenForBackup (unmount it first). usage: carddump.py sdX MiB out.img"""
import os, sys, gi
gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib
dev, mib, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
r, fdl = bus.call_with_unix_fd_list_sync('org.freedesktop.UDisks2', f'/org/freedesktop/UDisks2/block_devices/{dev}',
    'org.freedesktop.UDisks2.Block', 'OpenForBackup', GLib.Variant('(a{sv})', ({},)), GLib.VariantType('(h)'), 0, 180000, None, None)
f = os.fdopen(fdl.get(r.unpack()[0]), 'rb')
with open(out, 'wb') as o:
    o.write(f.read(mib << 20))
print(out, os.path.getsize(out))
