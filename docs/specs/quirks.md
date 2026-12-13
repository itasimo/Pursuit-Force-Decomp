# Original quirks

Every known bug or oddity of the original game that the engine must
reproduce ([../clean-room.md](../clean-room.md#fidelity-the-originals-bugs-carry-over)).
Each entry links to the spec section that defines it in full.

Entry format:

- **ID**: Q-NNN.
- **Where**: the spec page and section.
- **What happens**: what the player or the data sees, and the exact
  conditions that trigger it.
- **Exact behaviour**: values, timing, the order of events. Enough to
  reproduce it.
- **Applies to the PC engine**: yes, or no for things tied to PSP hardware or
  firmware.
- **Evidence**: how the research side established it (a test on the
  original, or the analysis it came from, described in words).

| ID | Where | What happens | Applies |
|----|-------|--------------|---------|
| Q-001 | boot | When the game loads one of its PSP modules (`sceKernelLoadModule`), one field of the loading options is never set, so the firmware receives whatever was on the stack. The firmware ignores it. | no (PSP firmware only) |
| Q-002 | [zones.md](zones.md#quirks) | Loading a level without a valid zone chunk keeps the previous level's zone table. | yes |
| Q-003 | [zones.md](zones.md#quirks) | A zone that follows an entity measures from the entity's position to its stored centre and ignores the position asked about. | yes |
| Q-004 | [zones.md](zones.md#quirks) | Deactivating a zone switches off every object, even ones already off. | yes |
| Q-005 | [game-loop.md](game-loop.md#quirks) | Each state's "extra ticks" loop exists but the counter is never changed from 0 (to verify). | yes |
| Q-006 | [files.md](files.md#quirks) | `File_Load` reports the file size rounded up to 2048 bytes, so a bundle loaded loose gets a rounded `bundleSize` (exact when loaded from `ALL.PAK`). | yes |
| Q-007 | [files.md](files.md#quirks) | A failed file open/read/seek/close is retried every ~1 ms for ever (the error handler always says retry): a missing file hangs the game. | yes |
| Q-008 | [files.md](files.md#quirks) | `File_WaitAll` in poll mode clears errors unless the result value is negative, and may test a stale result. Not used by the loading path. | yes |
| Q-009 | [files.md](files.md#quirks) | Archive hash lookup probes bucket `(bucket × (hash / count)) mod count` and gives up after count + 1 probes. | yes |
| Q-010 | [files.md](files.md#quirks) | Memory-file lookup matches any stored name ending with the requested name. The table is never set up, so no effect. | yes (no effect) |
| Q-011 | [files.md](files.md#quirks) | After `Heap_AllocFromEnd` takes the whole lowest free block, the "first free" hint still points at it. No allocation result changes. | yes |
| Q-012 | [files.md](files.md#quirks) | `Heap_AllocFromEnd` places memory one alignment unit lower than it could (unless (end − size) mod align = align − 1). | yes |
| Q-013 | [files.md](files.md#quirks) | `Heap_AllocLargest` reports the whole block size, including the alignment padding before the returned address. | yes |
| Q-014 | [files.md](files.md#quirks) | Gzip FEXTRA: the 2-byte length field is not skipped. No shipped bundle has FEXTRA. | yes |
| Q-015 | [files.md](files.md#quirks) | Gzip CRC-32 is not checked; only the stored length is. | yes |
| Q-016 | [files.md](files.md#quirks) | Inflate rejects a code-length repeat that runs from the literal/length lengths into the distance lengths (valid DEFLATE; zlib never writes it). | yes |
| Q-017 | [files.md](files.md#quirks) | `Bundle_Open` leaks the loaded compressed file if the temporary copy cannot be allocated. | yes |
| Q-018 | [files.md](files.md#quirks) | printf: `%lf`, `%hf`, `%qe` are not seen as float conversions; unless another float conversion is present the letter is printed and the double is not consumed. | yes |
| Q-019 | [files.md](files.md#quirks) | printf float output can contain `:` (e.g. `%.6f` of 0.009999999999999945 gives `0.00:000`). | yes |
| Q-020 | [files.md](files.md#quirks) | printf: values ≥ 1e163 lose leading digits; very long float results and digit grouping overrun internal buffers. | yes (engine caps) |
| Q-021 | [files.md](files.md#quirks) | printf: `ll`/`q` read only one 32-bit word. | yes |
| Q-022 | [files.md](files.md#quirks) | printf `%g`: precision counts decimal places, style chosen from unfloored log10; `#` turns precision 0 into 1. | yes |
| Q-023 | [files.md](files.md#quirks) | printf: e-style rounding carry keeps an extra digit (`%.1e` of 9.96 → `1.00e+01`); rounding is half-up (`%.0f` of 2.5 → `3`). | yes |
| Q-024 | [files.md](files.md#quirks) | printf to a string stream stops when full; the returned count is not the full length. | yes |
| Q-025 | [files.md](files.md#quirks) | Integer-to-text in a non-decimal base prints `-` plus the unsigned digits for negatives (not reachable from printf). | yes |

New entries are added as the behaviour specs are written.
