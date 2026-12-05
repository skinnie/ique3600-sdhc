# iQue 3600 SDHC

Patches that let a Garmin iQue 3600 (Palm OS 5.2.1) use SD cards bigger than 2 GB: SDHC and SDXC cards formatted
as FAT32. On one iQue a 64 GB card works, and Que reads Garmin maps from it.

> [!WARNING]
> **Use at your own risk.** These are unofficial patches to the iQue's own system software, made by reverse
> engineering. While they were developed the test iQue froze, needed four hard resets (which erase everything on
> it), lost cards after sleep, and needed its screen recalibrated. You may see the same or worse.
>
> **The authors are not responsible for freezes, resets, shutdowns, data loss, damaged cards or any hardware
> problem** that comes from using anything in this repository. Back up your iQue (HotSync) and your cards first.
> Only try this if you are ready to hard reset the device.
>
> It has been tried on **one** iQue 3600 only. Nothing here is supported by Garmin or Palm.

## What it is

Three files to install on the iQue, all built from original software you supply yourself:

| File | What it does |
|---|---|
| `MmcsdSDHC12.prc` | The iQue's own SD slot driver, taken from its ROM, with SDHC support added. Installed in RAM, it replaces the ROM driver. Old cards get exactly the commands the ROM driver sends them; only cards that don't answer those get the SDHC start-up. |
| `FAT32zF32.prc` | Palm's FAT driver from the Tungsten T5 (FAT12, FAT16 and FAT32), from Dmitry Grinberg's PowerSDHC package, renamed so the iQue loads it next to its own FAT driver ("FAT32 zF32 605"), with a fix for card sizes over 4 GB and fixes for formatting and the FAT32 FSInfo sector (below). |
| `CardInfoGB.prc` | A copy of the iQue's Card Info app that shows the real size of cards over 4 GB (the original stops at 4 GB). Optional. |

`SlotPeek.prc` is a developer tool that shows the slot driver's internal state on screen. You don't need it, and
this version (0.2) has only run in the emulator.

The patch sources are in this repository. The Garmin and Palm code they patch is not, so you build the files
yourself from the original downloads (see below).

## What was tested, and what wasn't

On one iQue 3600 (Palm OS 5.2.1, Release 6, EFIGS model), November and December 2026, with all three files installed:

| Card | Result |
|---|---|
| 512 MB SD (Lexar, FAT16) | Works when inserted while running and after sleep/wake. |
| 64 GB SDXC, one 58.3 GB FAT32 partition | Works when inserted while running and after sleep/wake. Que reads Garmin maps (`/GARMIN/*.img`). Card Info GB shows about 58 GB. |
| 8 GB SDHC (no-name), one 7.5 GB FAT32 partition | Mounts when inserted while running; Card Info GB shows about 7.5 GB. When it is already in the slot at a soft reset it usually fails ("cannot recognize"; the select command, CMD7, gets no answer); take it out and put it back. The card already misbehaved in another device, and on a PC its first reads failed too, so this is put down to the card. |

<p>
  <img src="docs/cardinfo-64gb.jpg" width="300" alt="Card Info GB on the iQue: 58.0 GB free of 58.2 GB on the 64 GB card">
  <img src="docs/filez-64gb.jpg" width="300" alt="FileZ on the iQue listing the 64 GB card: Garmin maps in /GARMIN and the .prc files in /INSTALL">
</p>

The 64 GB card in the iQue: Card Info GB with the real size, and FileZ showing Garmin maps on it.

Not tested:
- copying big files onto a FAT32 card from the iQue (reading works; the iQue did write small files to the 512 MB card);
- cards over 64 GB, exFAT (not supported: format as FAT32), more than one card brand per size;
- other ROM releases, or any other Palm device. The build only accepts the English Release 6 ROM.

## Known problems

- **Format cards on a PC (below), not on the iQue, until formatting on the device has been tested.** If the iQue
  offers to format a card, tap Cancel. Without the FAT32 driver the iQue's own FAT driver made an 8 GB card into a
  1.5 GB FAT16 volume. Which of the two FAT drivers the iQue uses to format when both are installed has not been
  checked. The FAT32 driver's format code had several bugs (see "How it works"); version 605 fixes them and its
  results pass `fsck.fat` in the emulator for 54 card sizes from 4 MB to 64 GB, but it has not formatted a card
  on the device yet.
- The screen may go to sleep right after you insert a card. The iQue is fine; press power to wake it.
- After installing, the digitizer needed a new calibration (Prefs → Digitizer). It may have been the resets.
- The original Card Info shows at most 4 GB. Use Card Info GB.
- With an empty card the iQue may say "The startup application for this card cannot be run". Creating the
  folder `/PALM/Launcher` on the card stops it.
- **Never delete one of these drivers while it is loaded** (for example with FileZ): the iQue crashed with
  "MemoryMgr.c, Line 3690, Invalid handle" and needed a hard reset. To remove them, hard reset.

## What you need

1. `UpdaterData.PDB` from Garmin's iQue 3600 software update **iQue3600English-only_Release6** (the zip contains
   `Updater.prc`, `UpdaterData.PDB` and a text file), on Garmin's
   [iQue 3600 software page](https://www8.garmin.com/support/collection.jsp?product=010-00264-00). The build checks
   its SHA-256.
2. `FAT32-loader-final.prc` from **PowerSDHC** by Dmitry Grinberg, listed on PalmDB (palmdb.net, PowerSDHC page).
3. A Linux PC with Python 3, `pip install unicorn` (for the tests), `dosfstools`, an LLVM toolchain with
   `clang`, `ld.lld`, `llvm-objcopy`, `llvm-nm`, `llvm-objdump` (any recent LLVM, or an Android NDK's
   `toolchains/llvm/prebuilt/linux-x86_64/bin`), and for Card Info GB the 68k binutils
   (Debian/Ubuntu: `binutils-m68k-linux-gnu`).

Put the two files in `inputs/`, then:

```sh
LLVM_BIN=/path/to/llvm/bin ./build.sh
```

The `.prc` files appear in `build/`. With the expected inputs the build is reproducible; these are the SHA-256
sums it should print:

| File | SHA-256 |
|---|---|
| `MmcsdSDHC12.prc` | `2d528e4c49e3d9d3c0ed2afda32e786928453c6616acfa69fdf803814ef3fb6f` |
| `FAT32zF32.prc` | `97097af4f6bf45282c959eb7269a4087c19c52f63a706054115d21277983face` |
| `CardInfoGB.prc` | `af83477d95f0873188bf0e70559a88f7fc66cf340c22326970d94928dc83d1e0` |

The code in `MmcsdSDHC12.prc` and `CardInfoGB.prc` is identical to the files tested on the device (only the creation
dates in the headers differ). `FAT32zF32.prc` is version 605, with the format and FSInfo fixes; the device tests above
were done with version 604 (tag `v1.0`), which is 605 without those fixes.

## Installing

1. HotSync a full backup.
2. Copy `MmcsdSDHC12.prc`, `FAT32zF32.prc` and `CardInfoGB.prc` to the iQue (HotSync install, or copy them onto a
   card the iQue can already read and use a file manager such as FileZ to copy them to internal memory).
3. Take the card out and soft reset.
4. Insert the big card.

Install the slot driver alone first if you want to be careful: with it, a normal SD card must still work when
inserted while the iQue is running and after sleep. Then add the other two and soft reset again.

If you installed the FAT driver from release v1.0 ("FAT32 zF32", version 604): version 605 is called
"FAT32 zF32 605", so it installs next to it. The iQue is expected to use the higher version, as it does with slot
drivers, but for FAT drivers that hasn't been checked yet. Don't delete 604 while it is loaded (see Known problems).

## Preparing a card

FAT32, one partition. What worked: an MBR partition table, one primary partition starting at sector 8192 (4 MiB),
type `0x0C`, FAT32 with 32 KB clusters. On Linux, for example (replace `/dev/sdX`, this erases the card):

```sh
sudo parted -s /dev/sdX mklabel msdos mkpart primary fat32 4MiB 100%
sudo parted -s /dev/sdX set 1 lba on      # partition type 0x0C
sudo mkfs.fat -F 32 -s 64 -n IQUE /dev/sdX1
```

Windows only formats cards up to 32 GB as FAT32; bigger cards need another tool.

## How it works

- **Slot driver** (`slotdriver/cave.s`): the ROM driver talks to SD cards the way the SD 1.x standard did. SDHC
  cards need the CMD8 command first and the "high capacity" flag in ACMD41, they report their size differently
  (CSD version 2), and they are addressed by block rather than by byte. The patch adds those steps and turns the
  four places that multiply a sector number by 512 into a shift that is 9 for old cards and 0 for SDHC.
  Card start-up runs in two passes: first exactly as the ROM does, then, only if that fails, with CMD8 and the
  flag. Earlier versions sent CMD8 to every card; an old 512 MB card then failed whenever it was powered up while
  the iQue was running (inserted, or after sleep).
- **FAT driver** (`fat32/t5size.s`): the T5 driver works on the iQue as it is, once its creator is `zF32`. Its
  volume-size call worked out the size in 32 bits, so 58 GB showed as 2.3 GB. The patch does it in 64 bits,
  reports at most 4 GB through the normal Palm call (which is 32-bit), and adds a call that gives the real size.
- **FAT driver, FSInfo and formatting** (`fat32/t5format.s`, version 605). The T5 driver took the FSInfo sector
  number from the boot sector (1) as a sector of the card, not of the partition. On every mount of a FAT32 card it
  read card sector 1, found no FSInfo there, wrote one there, and kept its free-space count there, so the
  partition's own FSInfo was never used (on a card partitioned like the one above, sectors 1-2 lie in the unused
  gap before the partition, so no data was hit). Its format code, run in the emulator with the iQue's card
  metrics and checked with `fsck.fat`, had more: FSInfo, the backup boot sector and the backup FSInfo went to card
  sectors 1, 6 and 7; the partition type was the slot driver's (6, FAT16) also for FAT32; the boot sector had no
  0x55AA signature; and FAT12/16/32 was chosen from a cluster count that left out the FATs, so an exactly 2 GiB
  card got FAT32 with 65,515 clusters (FAT32 needs at least 65,525); near the FAT12/16 limit (cards of about
  64 MB) the same could give FAT16 with too few clusters. Version 605 puts those sectors in the partition, writes type 0x0C for FAT32 (0x01/0x04/0x06 for
  FAT12/16), adds the signature, and halves the cluster size when the count would fall near a limit.
  `fat32/formatcheck.py SECTORS` formats an emulated card of any size and checks the result.
- **Large transfers.** The iQue's slot driver reads at most 128 sectors per request and reports how many it read;
  writes of any length it splits into 128-sector pieces itself (ROM 0x200c0788). The FAT driver reads at most one
  cluster at a time (64 sectors here), one FAT sector at a time and the FAT12/16 root directory in one read
  (32 sectors for the usual 512 entries; over 2048 entries would need more than 128). The emulator
  (`fat32/emu_t5mount.py`) does the same. An earlier version of this README said writes were cut to 128
  sectors; that was a mistake in the emulator, not the iQue's behaviour.
- **Card Info GB** (`cardinfo/patch.s`, 68000 assembly): asks for that real size and shows "58.2 GB".

The tests (`*/test.py`) run the new code in the Unicorn emulator with the hardware calls stubbed out, and
`fat32/emu_t5mount.py` runs the real FAT driver against card images. They check the logic, not real cards.

`HISTORY.md` describes what was tried, what failed and why.

## Credits

This builds on other people's work:

- **PowerSDHC** by Dmitry Grinberg: showed that big SD cards can work on Palm OS 5, and its FAT32 loader is the
  source of the FAT driver used here. Thanks also to **PalmDB**, which hosts it.
- **Palm**: the Tungsten T5 FAT driver ("FAT32 modification for T5 build 34").
- **Garmin**: the iQue 3600 ROM and its SD slot driver, which the slot driver patch modifies.
- **SD Association**: the SD Physical Layer Simplified Specification, for CMD8, ACMD41 and the version 2 CSD.
- **Linux kernel MMC/SD driver**: a reference for the SDHC start-up sequence.
- Tools: **Ghidra** (reading the ROM driver), **Capstone** (disassembly), **Unicorn** (the emulator tests),
  **LLVM/clang** (ARM code), **GNU binutils** (68k code), **dosfstools** (test images), **udisks** (card access
  on Linux), and **FileZ** (installing files on the iQue).

Palm and Garmin own the code that these patches modify. This project is not affiliated with Palm, Garmin or any of
the projects above.

## Licence

MIT for the files in this repository (see `LICENSE`), with no warranty. It does not cover the Garmin and Palm
software the patches are applied to.
