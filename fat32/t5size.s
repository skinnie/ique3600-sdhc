@ Volume size for cards over 4 GB, FAT32 T5 driver (amdc offsets). Linked at 0xe144 (end of the original code).
@
@ The original tail of VolumeSize (0xe32) computes clusters * sectors/cluster * bytes/sector in 32 bits and only
@ then clamps to 0xFFFFFFFF through doubles, so a 58 GB card wrapped to 2.27 GB. The VFS API is a 32-bit byte
@ count, so the true size cannot be returned. This tail computes in 64 bits and returns
@     total = min(total, 0xFFFFFFFF)
@     used  = total - min(free, total)       -> "free" as apps compute it (total - used) is right up to 4 GB
@ and result 0 (the original returned error 0x2a01 for a clamped volume; nothing on the iQue expects that).
@ 0xe32 becomes: bl size_tail ; movs r0,#0 ; b 0xc06 (the function's exit).
@ On entry r4 = volume record: +0x78 cluster count + 2, +0x70 free clusters, +0x30 sectors/cluster (byte),
@ +0x2c bytes/sector (halfword); [sp,#0x3c] = used pointer, [sp,#0x40] = total pointer.
    .syntax unified
    .thumb
    .text
    .global size_tail
    .thumb_func
size_tail:
    ldr  r5, [sp, #0x3c]
    ldr  r6, [sp, #0x40]
    bx   pc
    nop
    .arm
    ldr  r0, [r4, #0x78]
    sub  r0, r0, #2             @ data clusters
    ldr  r1, [r4, #0x70]        @ free clusters
    ldrb r2, [r4, #0x30]
    ldrh r3, [r4, #0x2c]
    mul  r7, r2, r3             @ bytes per cluster
    umull r2, r3, r0, r7        @ r3:r2 = total bytes
    umull r0, ip, r1, r7        @ ip:r0 = free bytes
    cmp  r3, #0
    mvnne r2, #0                @ total clamped
    cmp  ip, #0
    mvnne r0, #0                @ free clamped
    cmp  r0, r2
    movhi r0, r2
    sub  r0, r2, r0             @ used
    str  r0, [r5]
    str  r2, [r6]
    bx   lr

@ ---- real size for the "Card Info GB" app -------------------------------------------------------------
@ Library entry 5 (CustomControl) gets (apiCreator, apiSelector, valueP, valueLenP) from VFSCustomControl
@ (ROM 0x20068776). The dispatch stub's literal (amdc 0xd41c) points here; anything but 'zF32'/1 goes on
@ to the original (0x9e6, literal filled in by build_fat32_zf32.py).
@ 'zF32'/1: valueP in = volRefNum (2 bytes, big-endian); out = used KB, total KB (4 bytes each, big-endian).
@ Needs the free-cluster count that VolumeSize caches, so the caller asks VolumeSize first; otherwise error.
    .arm
    .global custom
custom:
    ldr  ip, =0x7a463332        @ 'zF32'
    cmp  r0, ip
    cmpeq r1, #1
    beq  1f
    ldr  ip, custom_lit
    .global custom_pc
custom_pc:
    add  ip, pc, ip
    bx   ip
    .global custom_lit
custom_lit:
    .word 0
1:  push {r4-r7, lr}
    ldrb r0, [r2]
    ldrb r1, [r2, #1]
    orr  r5, r1, r0, lsl #8     @ volRefNum
    ldr  r0, [sb]
    ldr  r0, [r0, #0x44]
    add  r0, r0, #0x118
    ldr  r1, [r0]
    cmp  r1, #0
    beq  8f
    add  r4, r0, #4
    mov  r6, #9
2:  ldrh r1, [r4, #0x1c]
    cmp  r1, r5
    beq  3f
    add  r4, r4, #0xb0
    subs r6, r6, #1
    bne  2b
    b    8f
3:  ldr  r1, [r4, #0x70]        @ free clusters, -1 = not counted yet
    cmn  r1, #1
    beq  8f
    ldr  r0, [r4, #0x78]
    sub  r0, r0, #2             @ data clusters
    cmp  r1, r0
    movhi r1, r0
    sub  r1, r0, r1             @ used clusters
    ldrb r3, [r4, #0x30]
    ldrh r7, [r4, #0x2c]
    mul  r7, r3, r7             @ bytes per cluster
    umull r3, ip, r1, r7        @ ip:r3 = used bytes
    mov  r3, r3, lsr #10
    orr  r1, r3, ip, lsl #22    @ used KB
    umull r3, ip, r0, r7
    mov  r3, r3, lsr #10
    orr  r0, r3, ip, lsl #22    @ total KB
    mov  r3, r1, lsr #24
    strb r3, [r2]
    mov  r3, r1, lsr #16
    strb r3, [r2, #1]
    mov  r3, r1, lsr #8
    strb r3, [r2, #2]
    strb r1, [r2, #3]
    mov  r3, r0, lsr #24
    strb r3, [r2, #4]
    mov  r3, r0, lsr #16
    strb r3, [r2, #5]
    mov  r3, r0, lsr #8
    strb r3, [r2, #6]
    strb r0, [r2, #7]
    mov  r0, #0
    pop  {r4-r7, lr}
    bx   lr
8:  ldr  r0, =0x2a04            @ no such volume here / size not known yet
    pop  {r4-r7, lr}
    bx   lr
    .ltorg
