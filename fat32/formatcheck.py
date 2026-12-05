"""python3 formatcheck.py SECTORS: format an emulated card of that many sectors with build/FAT32zF32.prc
(VolumeFormat, with the iQue ROM slot driver's card metrics), mount it again, and check the result: MBR type and
signature, boot sector signature, BPB size and hidden sectors, cluster count against the FAT type, FSInfo and backup
boot sector inside the partition, nothing written to sectors 1-8 of the card, no writes by the mount, fsck.fat -n.
FMT_PRC=path checks another build; METRICS=powersdhc gives the card metrics PowerSDHC's slot driver reports
(size only: the FAT driver then picks partition start, geometry, FAT type and cluster size). Needs fsck.fat (dosfstools). Files are made in build/ and removed.
Prints PASS or FAIL and exits 0 or 1."""
import os, re, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, '..', 'build')
n = int(sys.argv[1]); pre = os.path.join(B, f'chk{n}')
img = pre + '.img'; open(img, 'wb').truncate(64 << 20)
out = subprocess.run([sys.executable, os.path.join(HERE, 'emu_t5mount.py'), img, '--prc', os.environ.get('FMT_PRC', os.path.join(B, 'FAT32zF32.prc')), '--dispatch', '--format',
                      '--card-sectors', str(n), '--save', pre, '--size'], capture_output=True, text=True,
                     env=dict(os.environ, EMU_COUNT='4000000000')).stdout
ok = 'VolumeFormat returned 0x0' in out and 'VolumeMount returned 0x0' in out
mountw = out.split('VolumeMount returned')[1].split('sector writes:')[1].splitlines()[0].strip()
card = open(pre + '.card', 'rb'); mbr = card.read(512)
typ = mbr[450]; start, size = struct.unpack('<II', mbr[454:462])
card.seek(start * 512); bs = card.read(512)
spc = bs[13]; rsvd, nfat = struct.unpack('<H', bs[14:16])[0], bs[16]
root = struct.unpack('<H', bs[17:19])[0]; tot = struct.unpack('<H', bs[19:21])[0] or struct.unpack('<I', bs[32:36])[0]
fsz = struct.unpack('<H', bs[22:24])[0] or struct.unpack('<I', bs[36:40])[0]
clus = (tot - rsvd - nfat * fsz - (root * 32 + 511) // 512) // spc
kind = 12 if clus < 4085 else 16 if clus < 65525 else 32
fat32 = struct.unpack('<H', bs[22:24])[0] == 0
problems = []
if (32 if fat32 else 16 if kind == 16 else 12) != kind: problems.append(f'layout FAT{32 if fat32 else "12/16"} but {clus} clusters = FAT{kind}')
want = {12: (1,), 16: (4,) if size < 65536 else (6,), 32: (0x0c,)}[kind]
if typ not in want: problems.append(f'MBR type {typ:#x}, want {want}')
if mbr[510:512] != b'\x55\xaa': problems.append('MBR no 55AA')
if bs[510:512] != b'\x55\xaa': problems.append('boot sector no 55AA')
if tot != size: problems.append(f'BPB total {tot} != partition size {size}')
if struct.unpack('<I', bs[28:32])[0] != start: problems.append('hidden sectors != start')
if fat32:
    card.seek((start + 1) * 512); fi = card.read(512)
    if fi[:4] != b'RRaA' or fi[484:488] != b'rrAa' or fi[510:512] != b'\x55\xaa': problems.append('FSInfo bad')
    card.seek((start + 6) * 512)
    if card.read(512) != bs: problems.append('backup boot sector differs')
    card.seek((start + 7) * 512)
    if card.read(4) != b'RRaA': problems.append('backup FSInfo bad')
card.seek(512); gap = card.read(512 * 8)
if any(gap) and start > 9: problems.append('sectors 1-8 written')
if mountw != '[]': problems.append('mount wrote ' + mountw)
fsck = subprocess.run(['/usr/sbin/fsck.fat', '-n', pre + '.part'], capture_output=True, text=True)
fl = [l for l in fsck.stdout.splitlines() if not l.startswith('fsck.fat') and not l.startswith(pre + '.part:')]
if fsck.returncode != 0 or fl: problems.append('fsck: ' + ' / '.join(fl) + f' rc {fsck.returncode}')
print(f'{"PASS" if ok and not problems else "FAIL"} {n} sectors: start {start} type {typ:#04x} FAT{kind} {clus} clusters '
      f'x {spc}' + (' | ' + '; '.join(problems) if problems else '') + ('' if ok else ' | format/mount failed'))
for f in (img, pre + '.card', pre + '.part'): os.remove(f)
sys.exit(0 if ok and not problems else 1)
