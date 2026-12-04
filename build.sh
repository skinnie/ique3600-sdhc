#!/bin/sh
# Build everything into build/ and run the emulator tests. Stops at the first failure.
#   LLVM_BIN  directory with clang, ld.lld, llvm-objcopy, llvm-nm, llvm-objdump (default: PATH)
#   M68K_BIN  directory with m68k-linux-gnu-as/ld/objcopy/nm, for Card Info GB (default: PATH)
set -e
cd "$(dirname "$0")"
python3 slotdriver/build.py
python3 slotdriver/test.py
python3 fat32/build.py
python3 fat32/test.py
python3 cardinfo/build.py
python3 cardinfo/test.py
python3 slotpeek/build.py
python3 slotpeek/test.py
echo
echo "Done. Install from build/: MmcsdSDHC12.prc, FAT32zF32.prc, CardInfoGB.prc (see README.md)."
