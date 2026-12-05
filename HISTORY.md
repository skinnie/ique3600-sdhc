# What happened

The work took about ten days, on one iQue 3600 (Release 6). It is written down here because the failures say as
much about the device as the result does, and because whoever continues will want to avoid repeating them.

## Getting a big card to mount

1. **FAT32 alone is not enough.** The ROM FAT driver ("FATFS", version 10) knows FAT12 and FAT16 only. Palm's
   Tungsten T5 FAT driver, as shipped in Dmitry Grinberg's PowerSDHC, runs on the iQue, but only once it is
   registered under the creator `zF32`. Under the ROM driver's creator `fatf` the iQue's VFS never used it.
2. **The slot driver did not know SDHC.** The ROM SD driver ("Mmcsd", version 8) speaks SD 1.x only. A patched
   copy of it, installed in RAM with a higher version, replaces the ROM one at boot. The changes: CMD8, the
   high-capacity flag in ACMD41, size from a version 2 CSD, and block instead of byte addressing (four places).
3. **Partition type doesn't matter.** An early theory that the T5 driver needs type `0x0B` was wrong: for SD
   cards it skips the type check and picks FAT12/16/32 from the cluster count.
4. With both drivers a 64 GB card (one 58.3 GB FAT32 partition) mounted and Que read the Garmin maps.
5. **Size display.** The T5 driver computed the volume size in 32 bits, so 58 GB showed as 2.3 GB. Fixed in the
   driver (at most 4 GB through the 32-bit Palm call) plus an extra call with the real size, used by Card Info GB.
6. The message "The startup application for this card cannot be run" appeared for every insert of the 64 GB card.
   Creating `/PALM/Launcher` on the card stopped it. The root cause in the FAT driver was not found.

## Breaking old cards, and four hard resets

The first SDHC slot driver (version 9) sent CMD8 and the high-capacity flag to every card. The 64 GB card was
fine, but an old 512 MB SD card was rejected. It took a long time to see the real pattern: that card worked if it
was already in the slot at a reset, and failed whenever it was powered up while the iQue was running, so on
insert and after sleep.

On the way:

- **Hard reset 1 and 2: diagnostics inside the slot driver.** Two test builds wrote marker databases (Data Manager
  calls) from inside the slot driver to record why a card failed. Both hung the iQue at boot. The second was
  expected to be safe because it only wrote when card start-up failed, but a card was in the slot at boot.
  Lesson: never call the Data Manager, or anything the ROM driver does not already call, from a slot driver.
  Read its state from a separate app afterwards instead (that is what SlotPeek does).
- **Wrong guesses.** Version 10 sent the high-capacity flag only to cards that answered CMD8. It didn't help.
  The FAT driver was also suspected, wrongly: with the slot driver alone the 512 MB card was still rejected.
- **SlotPeek showed a healthy card even after a rejection.** The driver retries a failed read by restarting the
  card, and it clears its "failed command" field after every read, so the first SlotPeek could not show it.
- **Hard reset 3: deleting a loaded driver.** Deleting the FAT driver with FileZ while it was loaded gave
  "MemoryMgr.c, Line 3690, Invalid handle", and the iQue did not recover.
- **Hard reset 4: a wake-up hang.** With version 9 installed, switching the iQue on with the 512 MB card in hung
  it completely. The cause was not found; version 12 has not shown it.

**Version 12** starts every card exactly as the ROM driver does and only if that fails tries again with CMD8 and
the high-capacity flag. With it the 512 MB card works on insert and after sleep, and the 64 GB card still mounts
(its start-up takes about two seconds longer, because the first pass waits for a timeout).

## Formatting and FSInfo (after v1.0)

Dmitry Grinberg (PowerSDHC) read the v1.0 README and pointed out that a slot driver must split large writes rather
than fail them, and that the T5 FAT driver formats cards fine, so the FSInfo and partition type problems had to be
ours. Checking that:

- **Large writes.** The iQue's ROM slot driver already splits writes into 128-sector pieces (ROM 0x200c0788). Only
  reads stop at 128 sectors, and the FAT driver never asks for more than that on a normal card. The README's claim
  came from the emulator, whose slot driver stub cut writes too. Fixed in the emulator.
- **The format code.** With the iQue's card metrics, the emulated format, checked with `fsck.fat`, did have the
  problems: FSInfo and the backup boot sector at card sectors 1-8, partition type 6 for FAT32, no 0x55AA boot
  signature, and an exactly 2 GiB card made FAT32 with too few clusters. Most of it is in the T5 code itself (the
  sector numbers 1, 6 and 7 are constants, and the type is copied from the slot driver), and probably never showed
  on the T5 itself, whose internal drive needs no partition table. Version 605 fixes them.
- **FSInfo on every mount.** The same mistake in VolumeMount: the FSInfo sector number was used as a card sector.
  On the device the 64 GB card was mounted many times with version 604, so its sectors 1-2 (in the gap before the
  partition) hold FSInfo copies, and after files were copied to it on the iQue its real FSInfo free count was
  stale. Neither harms the data: the free count is only a hint, and `fsck.fat -a` or Windows chkdsk corrects it.
  Version 605 finds that FSInfo; a card formatted by mkfs.fat has no signature in its sector 2, so the driver
  rewrites the FSInfo once with "free count unknown", which makes the PC count again.

## Smaller lessons

- Test one new driver at a time, and keep the last known-good files on a card the ROM driver can read (a normal
  SD card of 2 GB or less), so you can reinstall after a hard reset.
- An emulator run says the code does what it was written to do. It says nothing about what the card or the OS
  will do on the real device.
- The iQue's own formatter turns an 8 GB card into a 1.5 GB FAT16 volume. Format big cards on a PC.
- After the hard resets the GPS took much longer for its first fix. It recovered by itself later that day.
