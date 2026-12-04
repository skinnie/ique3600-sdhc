/* SlotPeek: show the iQue SD slot driver's state on screen, read-only. For finding out why a card is rejected
 * ("cannot recognize this card") without putting any diagnostics into the driver itself.
 *
 * The Mmcsd driver (ROM v8 and our RAM copies) keeps its state at S = [[r9+0x0c]+0x48] + 0x24:
 *   S+6..9 flags (card present / initialised ...)   S+0x0a kind (1 MMC, 2 SD)   S+0x0b command that failed
 *   S+0x0c OCR    S+0x34 capacity    S+0x40 address shift, S+0x41 "CMD8 answered" (v12: 1 during the second pass)
 *   S+0x4c.. last response words
 * A 68k launcher PceNativeCalls this ARM function; OS calls go through call68KFunc.
 * Use: insert the card, dismiss the alert, leave the card in, run SlotPeek and photograph the screen. The rows stay
 * 60 s and the app ignores taps meanwhile. Version 0.2 was only run in the emulator, never on a device.
 */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef u32 (*Call68K)(const void *emul, u32 trap, const void *args, u32 sizeAndFlags);
#define WANT_A0 0x10000000u
#define T(x) ((x) & 0x0fffu)

static void be32(u8 *p, u32 v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static void be16(u8 *p, u32 v) { p[0] = v >> 8; p[1] = v; }
static void say(const void *emul, Call68K c68k, int line, const char *msg, u32 val)
{
    char t[40]; int n = 0, i; const char *hx = "0123456789abcdef"; u8 a[12];
    while (msg[n] && n < 28) { t[n] = msg[n]; n++; }
    t[n++] = ' ';
    for (i = 7; i >= 0; i--) t[n++] = hx[(val >> (4 * i)) & 15];
    be32(a, (u32)t); be16(a + 4, n); be16(a + 6, 4); be16(a + 8, 20 + 12 * line);
    c68k(emul, 0x220, a, 10);                     /* WinDrawChars */
    be32(a, 50); c68k(emul, 0x0A0, a, 4);         /* SysTaskDelay 0.5 s */
}
static void pause(const void *emul, Call68K c68k, u32 ticks) { u8 a[4]; be32(a, ticks); c68k(emul, 0x0A0, a, 4); }  /* SysTaskDelay */

/* r9 came back as 0x1ff00028, so system memory sits just below the ROM (0x1fff6f5c). Accept low RAM and that
 * window; each pointer is shown on screen before it is followed, so a bad guess shows up as the last line. */
static int ram_(u32 p, u32 r9) { return p && !(p & 3) && (p < 0x02000000u || (p >= (r9 & 0xfff00000u) && p < 0x1fff0000u)); }
#define ram(p) ram_((p), r9)


u32 entry(const void *emul, void *user, Call68K c68k) __attribute__((section(".text.entry")));
u32 entry(const void *emul, void *user, Call68K c68k)
{
    u32 r9, tbl, g, s;
    volatile u8 *b;
    (void)user;

    __asm__ volatile("mov %0, r9" : "=r"(r9));
    tbl = ram(r9) ? *(volatile u32 *)(r9 + 0x0c) : 0;
    
    g = ram(tbl) ? *(volatile u32 *)(tbl + 0x48) : 0;
    say(emul, c68k, 0, "SlotPeek 0.2 mem", g);
    if (!ram(g)) { say(emul, c68k, 1, "NOT READABLE", tbl); pause(emul, c68k, 1000); return 1; }
    s = g + 0x24; b = (volatile u8 *)s;
    /* v0.2: raw bytes S-0x0c .. S+0x5f, 12 per row, memory order; first column = offset of the row (two's
     * complement byte for the first, negative, row). The sector-read wrapper (0x200c00b0) clears S+0x0b after
     * every read, so the summary lines of v0.1 could not show a failed read; S+0x0d (command that failed inside
     * a read: 0x11 or 0x0c) and the rest are only visible raw. */
    {
        int row, i, k, n; char t[40]; u8 a[12]; const char *hx = "0123456789abcdef";
        for (row = 0; row < 9; row++) {
            int off = -0x0c + 12 * row;
            n = 0; t[n++] = hx[(off >> 4) & 15]; t[n++] = hx[off & 15];
            for (i = 0; i < 12; i++) {
                if (!(i & 3)) t[n++] = ' ';
                k = b[off + i]; t[n++] = hx[k >> 4]; t[n++] = hx[k & 15];
            }
            be32(a, (u32)t); be16(a + 4, n); be16(a + 6, 2); be16(a + 8, 32 + 12 * row);
            c68k(emul, 0x220, a, 10);
        }
    }
    pause(emul, c68k, 6000);
    return 0;
}

/* in case the compiler turns a loop into a call */
void *memset(void *d, int c, unsigned n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
void *memcpy(void *d, const void *s, unsigned n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }
