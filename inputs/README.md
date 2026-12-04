Put the two input files here (they are not in the repository; see the main README.md):

- `UpdaterData.PDB` from Garmin's iQue 3600 software update "iQue3600English-only_Release6"
- `FAT32-loader-final.prc` from PowerSDHC (Dmitry Grinberg), as listed on PalmDB

The build checks both by SHA-256 and stops if they are not the expected files.
