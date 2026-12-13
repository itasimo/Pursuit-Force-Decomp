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
| Q-100 | [startup.md](startup.md#quirks) | A missing font is used anyway. | yes |
| Q-101 | [startup.md](startup.md#quirks) | The fade-hold frame counter. | yes |
| Q-102 | [startup.md](startup.md#quirks) | Arrow with a bad direction. | yes |
| Q-103 | [startup.md](startup.md#quirks) | Splash without its texture. | yes |
| Q-104 | [startup.md](startup.md#quirks) | Action index = action + player. | yes |
| Q-105 | [startup.md](startup.md#quirks) | The callout table fill spills over. | yes |
| Q-106 | [startup.md](startup.md#quirks) | Text tables are not checked. | yes |
| Q-107 | [startup.md](startup.md#quirks) | 8-byte prefix buffer. | yes |
| Q-108 | [startup.md](startup.md#quirks) | Adding an event fast-forwards queued messages. | yes |
| Q-109 | [startup.md](startup.md#quirks) | In-place relocation of bundle files. | yes |
| Q-110 | [startup.md](startup.md#quirks) | UI textures are forgotten, not freed. | yes |
| Q-111 | [startup.md](startup.md#quirks) | Attached effect with a bad index. | yes |
| Q-112 | [startup.md](startup.md#quirks) | Triangle also means "back". | yes |
| Q-200 | [game-data.md](game-data.md#quirks) | (`LightSets_Load`). | yes |
| Q-202 | [game-data.md](game-data.md#quirks) | (`TrafficLight_Advance`). | yes |
| Q-203 | [game-data.md](game-data.md#quirks) | (`GameData_Load`, `Missions_Load`, `Race_Load`,
  `Results_Load`). | yes |
| Q-204 | [game-data.md](game-data.md#quirks) | (`GameData_Load`). | yes |
| Q-205 | [game-data.md](game-data.md#quirks) | (`Mission_IndexOfAreaNumber`). | yes |
| Q-207 | [game-data.md](game-data.md#quirks) | (`Results_Load`, `Results_Grade`). | yes |
| Q-208 | [game-data.md](game-data.md#quirks) | (`MemoryCard_StartSave`). | yes |
| Q-209 | [game-data.md](game-data.md#quirks) | (`Text_ToUtf8`). | yes |
| Q-210 | [game-data.md](game-data.md#quirks) | (`Session_Init`). | yes |
| Q-212 | [game-data.md](game-data.md#quirks) | (`MemoryCard_Shutdown`). | yes |
| Q-300 | [system.md](system.md#quirks) | Read queue keeps stale copies. | yes |
| Q-301 | [system.md](system.md#quirks) | Callbacks read from the moving queue. | yes |
| Q-302 | [system.md](system.md#quirks) | A retried read reports "idle". | yes |
| Q-303 | [system.md](system.md#quirks) | Short names. | yes |
| Q-304 | [system.md](system.md#quirks) | Heap bookkeeping. | yes |
| Q-305 | [system.md](system.md#quirks) | Unknown input ids. | yes |
| Q-306 | [system.md](system.md#quirks) | No stick dead zone. | yes |
| Q-307 | [system.md](system.md#quirks) | Saved materials keep a raw pointer. | yes |
| Q-308 | [system.md](system.md#quirks) | Texture effect rate ignored. | yes |
| Q-309 | [system.md](system.md#quirks) | No camera. | yes |
| Q-310 | [system.md](system.md#quirks) | Tagged texture left in place. | yes |
| Q-311 | [system.md](system.md#quirks) | Fixed screen size. | yes |
| Q-312 | [system.md](system.md#quirks) | Device modes not checked. | yes |
| Q-400 | [states.md](states.md#quirks) | The `busy` byte decides the frame's begin and end. | yes |
| Q-401 | [states.md](states.md#quirks) | One surface copies another's friction. | yes |
| Q-402 | [states.md](states.md#quirks) | The surface tree is never freed. | yes |
| Q-403 | [states.md](states.md#quirks) | The rank unlock tree is never freed. | yes |
| Q-404 | [states.md](states.md#quirks) | Empty movie names match. | yes |
| Q-405 | [states.md](states.md#quirks) | Items past the gallery are dropped silently. | yes |
| Q-406 | [states.md](states.md#quirks) | The freed unlock list is still pointed to. | yes |
| Q-407 | [states.md](states.md#quirks) | Cases 5 and above show text string 0. | yes |
| Q-408 | [states.md](states.md#quirks) | Missing loading picture leaves texture coordinates unset. | yes |
| Q-409 | [states.md](states.md#quirks) | The result screen keeps the console awake. | no (PSP only) |
| Q-500 | [platform.md](platform.md#quirks) | Volatile allocation ignores the block's end. | yes |
| Q-501 | [platform.md](platform.md#quirks) | A full volatile table loses an entry. | yes |
| Q-502 | [platform.md](platform.md#quirks) | Swizzle limits. | yes |
| Q-503 | [platform.md](platform.md#quirks) | Non-power-of-two sizes. | yes |
| Q-504 | [platform.md](platform.md#quirks) | Colour-mapped TGA assumptions. | yes |
| Q-505 | [platform.md](platform.md#quirks) | TGA depth. | yes |
| Q-506 | [platform.md](platform.md#quirks) | VRAM pool sizes. | yes |
| Q-507 | [platform.md](platform.md#quirks) | Screen copies overwrite the texture pool. | yes |
| Q-508 | [platform.md](platform.md#quirks) | Timer precision. | yes |
| Q-509 | [platform.md](platform.md#quirks) | Vertex format edge cases. | yes |

New entries are added as the behaviour specs are written.
