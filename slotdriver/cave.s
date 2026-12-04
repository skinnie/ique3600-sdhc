@ SDHC support for the iQue 3600 "Mmcsd" slot driver (Palm OS 5.2.1r6). Version 12: two-pass card init.
@ Pass 1 is the ROM's conversation unchanged (no CMD8, ACMD41 without HCS), so every card the ROM driver accepts
@ gets exactly the commands it always got. Only if pass 1 fails, pass 2 runs init again with CMD8 and, if that is
@ answered, HCS (SDHC/SDXC; such a card stays busy in pass 1 because it never saw CMD8).
@ Reason: v9/v10 sent CMD8 to every card, and a 512 MB SD v1 card then failed whenever it was freshly powered
@ (hot insert, wake from sleep) though it worked when already in the slot at soft reset (device, 2026-11-28).
@ Appended after the original code; each hook site in the driver gets a BL to one of these.
@ State block S = [[sb+0xc]+0x48] + 0x24 (same base the driver uses).
@   S+0x0a  card kind (1 = MMC, 2 = SD)      S+0x22..  CSD as 8 halfwords (bits 127..0)
@   S+0x34  capacity                          S+0x40   shift (low byte): 9 = byte addressing, 0 = block (SDHC)
@   S+0x41  1 = card answered CMD8. Every user of S+0x40 shifts by register, which takes the low byte only.
@   S+0x4c  first response halfword; for ACMD41 its bit 7 = OCR31 (ready), bit 6 = OCR30 (CCS)
    .syntax unified
    .thumb
    .text

    .macro LOAD_S reg
    mov  \reg, sb
    ldr  \reg, [\reg, #0xc]
    ldr  \reg, [\reg, #0x48]
    adds \reg, #0x24
    .endm

@ After CMD0: finish the original wait, then send CMD8 (0x1AA = 2.7-3.6 V, check pattern 0xAA).
@ v1 cards don't answer; the timeout is ignored just like the driver's own CMD55 probe for MMC.
    .global cmd8_after_cmd0
    .thumb_func
cmd8_after_cmd0:
    push {r4, lr}
    bl   wait_status          @ r0 = 0x10 set by caller
    LOAD_S r4
    adds r4, #0x41
    ldrb r1, [r4]
    cmp  r1, #0               @ pass 1 (S+0x41 = 0): the ROM's own conversation, no CMD8 at all
    beq  1f
    movs r0, #5
    bl   clk_ctl
    movs r3, #1               @ R1-style 48-bit response (R7)
    ldr  r2, =0x1aa
    movs r1, #0
    movs r0, #8
    bl   send_cmd
    movs r0, #6
    bl   clk_ctl
    movs r0, #0x10
    bl   wait_status
    movs r1, #0               @ S+0x41: stays 1 only if CMD8 was answered (v2 card)
    strb r1, [r4]
    cmp  r0, #0
    bne  1f
    movs r1, #1
    strb r1, [r4]
    movs r0, #1
    bl   read_resp            @ drain the R7 response
1:  pop  {r4}
    pop  {r0}
    bx   r0

@ ACMD41 argument: was 0x0018_0000, now 0x4018_0000 (HCS) when CMD8 was answered. Replaces "movs r1,#0x18; movs r0,#0x29".
    .global acmd41_arg
    .thumb_func
acmd41_arg:                   @ r2, r3 hold arguments already: only r0, r1 are free
    LOAD_S r0
    adds r0, #0x41
    ldrb r0, [r0]
    movs r1, #0x18
    cmp  r0, #0
    beq  1f
    ldr  r1, =0x4018
1:  movs r0, #0x29
    bx   lr

@ Replaces "bl identify" (CMD2/CMD3/CMD9 + capacity). Sets the addressing shift from CCS
@ before the OCR halfword is overwritten, then fixes capacity for CSD v2 (SDHC/SDXC).
    .global identify_hook
    .thumb_func
identify_hook:
    push {r4, r5, lr}
    LOAD_S r4
    movs r5, #9
    ldrb r0, [r4, #0x0a]
    cmp  r0, #2
    bne  1f
    movs r0, #0x4c
    ldrh r0, [r4, r0]
    lsls r0, r0, #25          @ bit 6 -> sign
    bpl  1f
    movs r5, #0
1:  movs r0, #0x40
    strb r5, [r4, r0]
    bl   identify
    cmp  r0, #0
    bne  2f
    cmp  r5, #0
    bne  2f
    ldrh r1, [r4, #0x22]
    lsrs r1, r1, #14          @ CSD_STRUCTURE
    cmp  r1, #1
    bne  2f
    ldrh r1, [r4, #0x28]
    lsls r1, r1, #26
    lsrs r1, r1, #10          @ (CSD[79:64] & 0x3f) << 16
    ldrh r2, [r4, #0x2a]      @ CSD[63:48]
    orrs r1, r2               @ C_SIZE
    adds r1, #1
    lsls r1, r1, #10          @ sectors = (C_SIZE + 1) * 1024
    str  r1, [r4, #0x34]
    movs r0, #0
2:  pop  {r4, r5}
    pop  {r1}
    bx   r1

@ Write path: "lsls r7, r0, #9 ; movs r0, #0"  ->  r7 = sector << shift ; r0 = 0
    .global addr_w1
    .thumb_func
addr_w1:
    adds r7, r0, #0
    LOAD_S r0
    ldr  r0, [r0, #0x40]
    lsls r7, r0
    movs r0, #0
    bx   lr

@ Write cache: "lsls r0, r0, #9 ; mov r2, sb"  ->  r0 = sector << shift ; r2 = sb
    .global addr_w2
    .thumb_func
addr_w2:
    LOAD_S r2
    ldr  r2, [r2, #0x40]
    lsls r0, r2
    mov  r2, sb
    bx   lr

@ Read path: "lsls r0, r0, #9 ; str r0, [sp, #0x20]"  ->  r0 = sector << shift ; store (r1 is free here)
    .global addr_r1
    .thumb_func
addr_r1:
    LOAD_S r1
    ldr  r1, [r1, #0x40]
    lsls r0, r1
    str  r0, [sp, #0x20]
    bx   lr

@ Cache flush: "lsrs r2, r0, #9 ; ldrh r1, [r4, #4]"  ->  r2 = addr >> shift ; r1 = [r4+4]
    .global addr_f
    .thumb_func
addr_f:
    LOAD_S r1
    ldr  r1, [r1, #0x40]
    adds r2, r0, #0
    lsrs r2, r1
    ldrh r1, [r4, #4]
    bx   lr

@ Replaces both "bl init" (0x200c0054 re-init path, 0x200c035c SlotCardInfo). init saves r3-r7.
    .global init_two
    .thumb_func
init_two:
    push {r4, lr}
    LOAD_S r4
    adds r4, #0x41
    movs r0, #0
    strb r0, [r4]             @ pass 1: as the ROM
    bl   init
    cmp  r0, #0
    beq  1f
    movs r0, #1
    strb r0, [r4]             @ pass 2: CMD8 + HCS
    bl   init
1:  pop  {r4}
    pop  {r1}
    bx   r1

    .ltorg

