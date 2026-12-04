"""Shared helpers for the build scripts: inputs, the ROM image, toolchains, Palm database writing.

Inputs (not in this repository, see README.md) go in inputs/:
  UpdaterData.PDB          from Garmin's "iQue 3600 English-only Release 6" updater
  FAT32-loader-final.prc   from Grinberg's PowerSDHC FAT32 loader
"""
import hashlib, os, shutil, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
INPUTS = os.path.join(HERE, 'inputs')
BUILD = os.path.join(HERE, 'build')
os.makedirs(BUILD, exist_ok=True)

ROM_SHA256 = '7ef1f90c090b15e7e0f46ab2edd56b03053c6c9873c03511bbcdd9d74e3c9741'
LOADER_SHA256 = '3544e2c9fee80ce22eff093c71588649576486aa7ce0c8d3389a62530ece7a9d'
ROM_BASE = 0x1fff6f5e          # address of ROM byte 0 (English Release 6)

# Fixed creation date in the .prc headers (2026-12-04 00:00 UTC), so a build is byte-for-byte reproducible.
PALM_TIME = 1796342400 + 2082844800


def die(msg):
    sys.exit('error: ' + msg)


def input_file(name, sha):
    p = os.path.join(INPUTS, name)
    if not os.path.exists(p):
        die(f'{p} is missing (see README.md, "What you need")')
    return p


def rom():
    """ROM image of the English Release 6 firmware: every record of UpdaterData.PDB after the first, joined."""
    d = open(input_file('UpdaterData.PDB', None), 'rb').read()
    if d[60:68] != b'dataGRMN':
        die('UpdaterData.PDB is not a Garmin updater data file')
    n = struct.unpack('>H', d[76:78])[0]
    first = struct.unpack('>I', d[78 + 8:78 + 12])[0]        # offset of record 1 (record 0 is a small header)
    r = d[first:]
    if hashlib.sha256(r).hexdigest() != ROM_SHA256:
        die('this UpdaterData.PDB is not the English-only Release 6 ROM the patches were made for')
    return r


def loader():
    d = open(input_file('FAT32-loader-final.prc', None), 'rb').read()
    if hashlib.sha256(d).hexdigest() != LOADER_SHA256:
        die('FAT32-loader-final.prc is not the expected file (sha256 differs)')
    return d


def tool(name, env='LLVM_BIN'):
    """clang/ld.lld/llvm-* from $LLVM_BIN (e.g. an Android NDK's toolchains/llvm/prebuilt/linux-x86_64/bin) or PATH;
    m68k-linux-gnu-* from $M68K_BIN or PATH."""
    d = os.environ.get(env)
    p = os.path.join(d, name) if d else shutil.which(name)
    if not p or not os.path.exists(p):
        die(f'{name} not found: put it on PATH or set {env}')
    return p


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def syms(path):
    out = {}
    for line in open(path):
        f = line.split()
        if len(f) == 3:
            out[f[2]] = int(f[0], 16)
    return out


def thumb_bl(src, dst):
    off = (dst - (src + 4)) >> 1
    assert -(1 << 21) <= off < (1 << 21)
    return struct.pack('<HH', 0xf000 | ((off >> 11) & 0x7ff), 0xf800 | (off & 0x7ff))


def prc(name, attrs, version, typ, creator, resources):
    """Palm resource database. resources = [(type 4 bytes, id, data)]."""
    hdr = bytearray(78)
    hdr[0:32] = name.ljust(32, b'\0')
    struct.pack_into('>HHIIIIIIII', hdr, 32, attrs, version, PALM_TIME, PALM_TIME, 0, 0, 0, 0,
                     int.from_bytes(typ, 'big'), int.from_bytes(creator, 'big'))
    struct.pack_into('>IIH', hdr, 68, 0, 0, len(resources))
    off = 78 + 10 * len(resources) + 2
    table = body = b''
    for t, i, d in resources:
        table += t + struct.pack('>HI', i, off + len(body))
        body += bytes(d)
    return bytes(hdr) + table + b'\0\0' + body


def write(name, data):
    p = os.path.join(BUILD, name)
    open(p, 'wb').write(data)
    print(f'{name}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}')
    return p
