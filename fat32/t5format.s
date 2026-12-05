@ Fixes for VolumeFormat and the FAT32 FSInfo sector in the T5 FAT driver (amdc offsets), linked after t5size.s.
@ Found by formatting card images in the emulator (emu_t5mount.py --format) with the iQue ROM slot driver's card
@ metrics and checking the result with fsck.fat, and by mounting PC-formatted FAT32 images:
@   0. VolumeMount kept the FSInfo sector number from the boot sector (1) as an absolute sector number. So the
@      driver read sector 1 of the card, not of the partition, found no FSInfo there, wrote a new one there,
@      and later free-space updates went there too: the partition's real FSInfo was never read or updated.
@   1. FSInfo, the backup boot sector and the backup FSInfo went to absolute sectors 1, 6 and 7, not to the
@      partition's sectors 1, 6 and 7.
@   2. The MBR partition type was the slot driver's (the iQue ROM says 6, FAT16, for every card over 32 MB),
@      also for FAT32.
@   3. The boot sector had no 0x55AA signature.
@   4. FAT12/16/32 was chosen from a cluster count that leaves out the FATs, so near the limits the real count
@      fell on the wrong side (a 2 GiB card got FAT32 with 65515 clusters; FAT32 needs at least 65525).
@ Each site in VolumeFormat gets a BL here. These functions don't touch the stack, so [sp, #n] is the format
@ function's frame: [sp,#0x40] sectors per cluster (byte), [sp,#0x44] partition start, [sp,#0x48] partition
@ size, [sp,#0x3a] sectors per track, [sp,#0x3c] heads (halfwords). r5 = FAT type (1 = 12, 2 = 16, 3 = 32).
    .syntax unified
    .thumb
    .text

@ 0x1470 in VolumeMount, FAT32 boot sector fields (was: adds r7,#2 ; str r0,[r4,#0x54]). r0 = FSInfo sector
@ from the boot sector, r4 = volume record (+0x2e reserved sectors, halfword), [sp,#0x2c] = partition start
@ (0 without a partition table). r1, r2 are free. Every user of [r4+0x54] passes it straight to
@ SlotCardSectorRead/Write. A sector number of 0 or past the reserved area (0xFFFF = none) becomes 1, as every
@ formatter writes it: the driver always reads and, if it finds none, writes an FSInfo there, and sector 0
@ would have been the boot sector.
    .global fsinfo_absolute
    .thumb_func
fsinfo_absolute:
    adds r7, #2
    cmp  r0, #0
    beq  1f
    ldrh r2, [r4, #0x2e]
    cmp  r0, r2
    blo  2f
1:  movs r0, #1
2:  ldr  r1, [sp, #0x2c]
    adds r0, r0, r1
    str  r0, [r4, #0x54]
    bx   lr

@ 0x5a64 (was: ldr r1,=4084 ; cmp r0,r1 ; bhi ... the type choice), then b 0x5b98.
@ r0 = (partition size - 35) / sectors per cluster, the driver's estimate, which counts the FAT sectors as
@ data. The real count is lower by about (FAT sectors)/(sectors per cluster): with one sector per cluster at
@ most 34 for FAT16 near 4085 clusters (2 FATs of 17 sectors) and 1040 for FAT32 near 65525 (2 of 521). In
@ the bands where that matters (128 and 1100 above each limit) the cluster size is halved, which doubles the
@ count and moves it well clear of the limit. The iQue gives 16, 32 or 64 sectors per cluster.
    .global choose_type
    .thumb_func
choose_type:
    movs r5, #1
    ldr  r1, =4084
    cmp  r0, r1
    bls  9f                   @ FAT12: real count <= estimate <= 4084
    movs r5, #2
    adds r1, #128
    cmp  r0, r1
    bls  halve                @ FAT16 could fall under 4085: halve
    ldr  r1, =65524
    cmp  r0, r1
    bls  9f                   @ FAT16: real count <= estimate <= 65524, and > 4084 + 128 - 34
    movs r5, #3
    ldr  r1, =65524 + 1100
    cmp  r0, r1
    bhi  9f                   @ FAT32: real count > 65524
halve:
    add  r3, sp, #0x40
    ldrb r1, [r3]
    cmp  r1, #1
    bls  9f
    lsrs r1, r1, #1
    strb r1, [r3]
9:  bx   lr

@ 0x5c82 (was: ldrb r0,[r3,#1] ; strb r0,[r6,#4]). r6 = MBR partition entry. r1 is live; r0, r2, r3 are free.
@ Type from the FAT type chosen: 0x01 FAT12, 0x04/0x06 FAT16 (partition under / from 32 MB), 0x0C FAT32 (LBA).
@ If the partition ends past cylinder 1023, its end CHS becomes 1023/254/63, as PC tools write it.
    .global mbr_type
    .thumb_func
mbr_type:
    movs r0, #0x0c
    cmp  r5, #3
    beq  1f
    movs r0, #1
    cmp  r5, #1
    beq  1f
    ldr  r2, [sp, #0x48]
    movs r0, #4
    movs r3, #1
    lsls r3, r3, #16
    cmp  r2, r3
    blo  1f                   @ under 65536 sectors (32 MB)
    movs r0, #6
1:  strb r0, [r6, #4]
    ldr  r2, [sp, #0x44]
    ldr  r3, [sp, #0x48]
    adds r2, r2, r3
    subs r2, #1               @ last sector
    add  r3, sp, #0
    ldrh r0, [r3, #0x3a]
    ldrh r3, [r3, #0x3c]
    muls r0, r3, r0
    lsls r0, r0, #10          @ first sector past cylinder 1023
    cmp  r2, r0
    blo  2f
    movs r0, #0xfe
    strb r0, [r6, #5]
    movs r0, #0xff
    strb r0, [r6, #6]
    strb r0, [r6, #7]
2:  bx   lr

@ 0x5e9e (was: bl 0xa05c, which packs the boot sector in its buffer and returns it): add the 0x55AA signature.
    .global pack_boot
    .thumb_func
pack_boot:
    push {lr}
    bl   pack_boot_orig
    movs r1, #0xff
    adds r1, #0xff            @ 0x1fe
    adds r2, r0, r1
    movs r1, #0x55
    strb r1, [r2]
    movs r1, #0xaa
    strb r1, [r2, #1]
    pop  {r1}
    bx   r1

@ FAT32 FSInfo (2 sectors), backup boot sector, backup FSInfo (2 sectors): sector = partition start + 1, 6, 7.
@ 0x5f2e (was: adds r3,r6,#0 ; movs r2,#1)
    .global fsinfo_sector
    .thumb_func
fsinfo_sector:
    adds r3, r6, #0
    ldr  r2, [sp, #0x44]
    adds r2, #1
    bx   lr

@ 0x5fd6 (was: adds r3,r4,#0 ; movs r2,#6)
    .global backup_boot_sector
    .thumb_func
backup_boot_sector:
    adds r3, r4, #0
    ldr  r2, [sp, #0x44]
    adds r2, #6
    bx   lr

@ 0x6004 (was: ldr r3,[sp,#8] ; movs r2,#7)
    .global backup_fsinfo_sector
    .thumb_func
backup_fsinfo_sector:
    ldr  r3, [sp, #8]
    ldr  r2, [sp, #0x44]
    adds r2, #7
    bx   lr

    .ltorg
