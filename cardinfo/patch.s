| Card Info GB: additions to the iQue 3600 Card Info app (code 1), appended at its end (0x2978).
| Volume sizes are kept in KB instead of bytes, so cards over 4 GB show their real size.
| Assembled for a plain 68000; linked at the offset where it is appended.
    .text
| orig_units = 0x9aa, GetSizeUnitsStr(buf, bytes), given to the linker with --defsym

| Replaces "moveq #31,d2 ; trap #15 ; dc.w 0xa348" (VFSVolumeSize) at 0xe24.
| Stack as for VFSVolumeSize: volRefNum.w, usedP, totalP. Leaves both values in KB.
    .global new_volsize
new_volsize:
    link    %a6,#-10
    move.l  14(%a6),-(%sp)
    move.l  10(%a6),-(%sp)
    move.w  8(%a6),-(%sp)
    moveq   #31,%d2
    trap    #15
    .word   0xa348                  | VFSVolumeSize
    lea     10(%sp),%sp
    moveq   #10,%d1
    movea.l 10(%a6),%a0
    move.l  (%a0),%d0
    lsr.l   %d1,%d0
    move.l  %d0,(%a0)
    movea.l 14(%a6),%a0
    move.l  (%a0),%d0
    lsr.l   %d1,%d0
    move.l  %d0,(%a0)
    | ask the FAT32 zF32 driver for the real numbers: VFSCustomControl('zF32','zF32',1,&buf,&len)
    | buf in: volRefNum.w ; out: used KB.l, total KB.l
    clr.l   -4(%a6)
    move.w  8(%a6),-8(%a6)
    clr.w   -6(%a6)
    move.w  #8,-10(%a6)
    pea     -10(%a6)
    pea     -8(%a6)
    move.w  #1,-(%sp)
    move.l  #0x7a463332,-(%sp)
    move.l  #0x7a463332,-(%sp)
    moveq   #1,%d2
    trap    #15
    .word   0xa348                  | VFSCustomControl
    lea     18(%sp),%sp
    tst.w   %d0
    bne.s   1f
    movea.l 10(%a6),%a0
    move.l  -8(%a6),(%a0)
    movea.l 14(%a6),%a0
    move.l  -4(%a6),(%a0)
1:  unlk    %a6
    rts

| new_units(buf, kb): like GetSizeUnitsStr but the value is in KB; 1 GB and more prints as "n.n GB".
    .global new_units
new_units:
    link    %a6,#0
    move.l  12(%a6),%d0
    cmpi.l  #0x100000,%d0
    bcc.s   2f
    moveq   #10,%d1
    lsl.l   %d1,%d0
    move.l  %d0,-(%sp)
    move.l  8(%a6),-(%sp)
    jsr     orig_units(%pc)
    addq.l  #8,%sp
    bra.s   3f
2:  move.l  %d0,%d1
    andi.l  #0xfffff,%d1
    lsr.l   #4,%d1                  | 0..0xffff
    divu.w  #6554,%d1               | tenths of a GB, 0..9
    andi.l  #0xffff,%d1
    moveq   #20,%d2
    lsr.l   %d2,%d0
    pea     gb(%pc)
    move.l  %d1,-(%sp)
    move.l  %d0,-(%sp)
    pea     fmt(%pc)
    move.l  8(%a6),-(%sp)
    trap    #15
    .word   0xa2de                  | StrPrintF
    lea     20(%sp),%sp
3:  unlk    %a6
    rts
fmt: .asciz "%lu.%lu %s"
gb:  .asciz "GB"
    .even
