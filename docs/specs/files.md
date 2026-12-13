# File system, bundles and heap

How the game finds, opens and reads its files, loads `.stf` bundles
(gzip-compressed, see [../formats/stf.md](../formats/stf.md)) and files
out of `ALL.PAK` (see [../formats/archives.md](../formats/archives.md)),
and manages the memory they go into. It covers everything
`Game_Run` ([game-loop.md](game-loop.md)) reaches through
`Archive_GetMain`, `Bundle_Open` and `Heap_Free`: the file layer, the
game's own heap allocator, gzip/inflate, and the C library's formatted
output used for the debug messages. One entry per original function;
*when* the game calls them belongs to the pages of their callers.

## Data

All integers are little-endian. "Sector" always means a 2048-byte unit.

### Platform notes (what the PC engine replaces)

The original reads its files through the PSP's asynchronous file calls and
the UMD (disc) driver. The engine replaces these with ordinary synchronous
file access, but keeps every observable decision the original makes on top
of them:

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| asynchronous open / read / seek / close of a file handle | open a file read-only, seek to a byte offset, read N bytes into memory, close it |
| waiting for an asynchronous operation | collect the outcome (success, or a negative error code) of the last operation issued on a handle |
| "drive status ready" and "wait for drive ready" | nothing to do on PC: the medium is always ready |
| "UMD present and ready" flags, the "wait for re-insertion" event | on PC both flags are always set (see `Umd_IsReady`) |
| writing back the data cache | nothing to do on PC |
| sleeping 1000 microseconds | sleep about 1 ms (or nothing: only the retry loop's speed depends on it) |

Error codes are the PSP's negative 32-bit codes. The engine may use any
negative value for "failed", since no function on this page looks at the
value beyond its sign, except where an entry says otherwise.

### File slot (0x18 bytes, table of 16)

The file layer keeps 16 slots for open files, numbered 0 to 15. A slot is
free when its `id` is −1. `File_Init` (outside this page) marks every slot
free.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | id | −1: free; otherwise the slot's own number |
| 0x04 | u32 | sectorCount | file size in sectors, rounded up |
| 0x08 | u32 | size | file size in bytes (low 32 bits) |
| 0x0C | s32 | number | the slot's own number again |
| 0x10 | s32 | handle | the platform file handle |
| 0x14 | s32 | lastError | 0: the last operation succeeded; negative: its error code |

### Read request (0x14 bytes, table of 32)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | slot | −1: free; otherwise the slot number being read |
| 0x04 | s32 | — | set to −1 when the request is taken; never read on this page |
| 0x08 | 8 bytes | — | not used on this page |
| 0x10 | u32 | buffer | destination address of the read; never read on this page |

### File layer globals

| Name | Type | Meaning |
|------|------|---------|
| deviceMode | s32 | 0, 1 or 2; 2 means "reading from the disc". Initial value 0; `File_Init` sets it to 2 at startup (through a device-select function outside this page). |
| devicePrefixes | 4 string pointers | by `deviceMode`: 0 → empty string, 1 → empty string, 2 → `disc0:`, 3 → none (null) |
| discFolder | string | `/PSP_GAME/USRDIR/`, inserted after the prefix in mode 2 |
| baseFolder | char[260] | inserted after that; set at startup to the empty string |
| pathBuffer | char[260] | the single static buffer `File_BuildPath` writes into |
| errorCallback | function or none | called by `File_HandleError`; `File_Init` sets it to none, then startup installs `File_ErrorCallback`, which does nothing |
| umdPresent, umdReady | u8, u8 | maintained by the UMD event handler (outside this page); read by `Umd_IsReady` |
| umdEvent | event | the event `File_HandleError` waits on (bit 0x1) when the disc is out |

On PC the full path of a file is the folder holding the game's `USRDIR`
contents, followed by `baseFolder` (empty) and the name the game asks for,
with backslashes treated as separators. The names the game passes use
backslashes (`Data\StaticData.stf`).

### Heap

The game manages one big memory area itself. Every allocation on this page
goes through it. The area is described by a list of **blocks**, in address
order, each one either free or in use, and each described by a separate
**descriptor** taken from a fixed pool. `Heap_Init` ([system.md](system.md))
creates the pool and one free block covering the whole area; startup
calls it as `Heap_Init(21994 × 1024 − 0x2000, 0x400, 2)`.

#### Block descriptor (0x14 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | prev | the block just below (lower address), or none. For a spare descriptor: the previous spare. |
| 0x04 | ptr | next | the block just above, or none. For a spare: the next spare. |
| 0x08 | u32 | user | the address handed to the caller (start rounded up to the alignment for blocks from the start; see each allocator) |
| 0x0C | u32 | start | the block's first address |
| 0x10 | u32 | sizeFlags | bits 0–27: the block's size in bytes; bits 28–31: the state flags below |

| Flag bit | Meaning |
|----------|---------|
| 28 (0x10000000) | in use, allocated from the end (`Heap_AllocFromEnd`) |
| 29 (0x20000000) | in use, allocated from the start (`Heap_Alloc`, `Heap_AllocLargest`) |
| 30 (0x40000000) | free |
| 31 (0x80000000) | spare descriptor (not describing any block) |

Exactly one flag is set at a time. Every update of `sizeFlags` on this page
either keeps the top 4 bits and replaces the size, or keeps the size and
replaces the top 4 bits with one flag; the entries say which.

#### Heap globals

| Name | Type | Meaning |
|------|------|---------|
| spareList | ptr | first spare descriptor |
| firstBlock | ptr | the lowest block |
| lastBlock | ptr | the highest block |
| firstFree | ptr | a hint: normally the lowest free block, or none when no block is free (see Q-006) |
| heapFlags | u32 | bit 0: "guard" mode (see below); bit 1: fill memory with 0xBC when the heap is created and whenever a block is freed. The game creates its heap with flags = 2. |
| descriptorsInUse | u32 | descriptors taken from the spare list |
| peakDescriptorsInUse | u32 | highest value `descriptorsInUse` has had |
| bytesInUse | u32 | sum of the sizes of blocks in use |
| peakBytesInUse | u32 | highest value `bytesInUse` has had after an allocation |

**Guard mode** (heapFlags bit 0; off in the shipped game): every allocator
adds 4 to the requested size and, after allocating, writes the block's size
(u32) into the block's last 4 bytes; every heap function also calls
`Heap_DebugHook` first.

**Size rounding.** Allocators round the requested size `n` up to a multiple
of the alignment `a` as `(n + a − 1)` with the low bits cleared (`a` must be
a power of two; all arithmetic is u32 with wrap-around).

### Bundle globals

`Bundle_Open` keeps the bundle it opens (the `.stf` format is in
[../formats/stf.md](../formats/stf.md)) in these globals:

| Name | Type | Meaning |
|------|------|---------|
| bundleSize | u32 | size of the last file loaded by `Bundle_Open` (see the entry) |
| bundleData | ptr | the open bundle (decompressed), or none |
| bundleHeader | ptr | same address as `bundleData` |
| bundleDirectory | ptr | `bundleData` + the header's directory offset (header 0x04) |
| bundleLoaded | u8 | set to 1 once a bundle is open |

`Bundle_Open` sets the directory entry word at 0x10C (always 0 in the files)
to 0 for every entry; other code (outside this page) uses it.

### PAK archive object (0x3C bytes)

The game opens `ALL.PAK` (format in
[../formats/archives.md](../formats/archives.md)) at startup into one
archive object (the loader is outside this page). The fields this page uses:

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x08 | ptr | entries | the entry table, 16 bytes per entry, in the PAK's order |
| 0x0C | ptr | names | the name table |
| 0x10 | u32 | baseSector | added to every entry's start sector |
| 0x18 | s32 | slot | the file slot `ALL.PAK` is open in |
| 0x1C | ptr | buckets | hash table: one s32 per bucket, an entry index or −1 for empty |
| 0x20 | u32 | bucketCount | number of buckets |

Entry (16 bytes) as held in memory:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | s32 | start sector of the data. The loader converts the PAK's byte offset to sectors (signed division by 2048) when it builds the table. |
| 0x04 | s32 | size in bytes |
| 0x08 | u32 | not used on this page |
| 0x0C | u32 | name offset into the name table |

### Memory file table (never set up)

`MemFiles_Load` looks names up in a table of files already in memory. The
table's three globals start at 0 and nothing in the game writes them, so
the table is always absent. Layout, for completeness:

| Name | Type | Meaning |
|------|------|---------|
| memFilesData | ptr | base address the data offsets are relative to; 0 = no table |
| memFilesEntries | ptr | the entries, 0x108 bytes each |
| memFilesCount | s32 | number of entries |

| Offset | Type | Meaning |
|--------|------|---------|
| 0x000 | char[256] | the file's name, stored reversed (last character first), NUL-terminated |
| 0x100 | u32 | offset of the data from `memFilesData` |
| 0x104 | u32 | size in bytes |

### Character classes

`Lib_StrCaseCmp` uses the C library's character class table: a character
counts as upper case exactly when it is `A`–`Z`. See that entry for bytes
0x80–0xFF.

### Formatted text output (C library)

These routines are the original's C library: formatted printing, the
float-to-text conversion it uses, a software implementation of double
precision arithmetic, and a few string helpers. In the shipped game their
output only reaches the debug console (on PC: standard output or a log).
They are specified exactly anyway, because the same formatter may be
reached by other callers that build text (see the open questions).

#### Library state record

One global record. Only these fields are used here.

| Offset | Type | Meaning |
|--------|------|---------|
| 0x08 | pointer | the standard-output stream record |
| 0x34 | pointer | name of the multibyte character set (NUL-terminated). In the shipped executable it is `"C"`. |

#### Stream record

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | pointer | string streams only: where the next character goes |
| 0x08 | s32 | string streams only: room left in bytes |
| 0x0C | s16 | flags. Bit 0x200: string stream (output goes to memory, not to a file). |
| 0x0E | s16 | file number for file streams |
| 0x54 | pointer | the library state record this stream belongs to |

The standard-output stream starts all zero: flags 0, file number 0. The
formatters turn file number 0 with flags 0 into 1 the first time they write
(see `Lib_FormatInt`).

#### Output staging buffers

Each formatter has its own writer with its own static staging area, so
there are two independent sets:

| Item | Type | Initial value |
|------|------|---------------|
| staging buffer | 128 bytes | |
| staged count | s32 | 0 |
| write position | pointer | start of the staging buffer |

The staging buffer of the full formatter's writer lies directly after the
164-byte float text buffer in memory (see `Lib_FloatToText`).

#### Float text buffer

A static 164-byte buffer that `Lib_FloatToText` writes its result into and
returns. Each call overwrites the previous result.

#### Locale information record

A static record whose first field points to the decimal point string `"."`
and whose other text fields point to an empty string. Nothing on this page
reads it; the full formatter fetches it and ignores it.

#### Format flags (used by both formatters)

| Bit | Name | Set by |
|-----|------|--------|
| 0x001 | ALT | `#` |
| 0x002 | HEXPREFIX | `%p`, or `#` with `%x`/`%X` and a non-zero value |
| 0x004 | LEFT | `-`, or a negative `*` width |
| 0x008 | LONGDOUBLE | `L` (full formatter only; has no effect) |
| 0x010 | LONG | `l`, `D`, `O`, `U` |
| 0x020 | QUAD | `ll`, `q` |
| 0x040 | SHORT | `h` |
| 0x080 | ZEROPAD | `0` |
| 0x200 | GROUP | `'` (apostrophe): thousands separators |

#### Unpacked double (software floating point)

The software double routines work on this record (40 bytes reserved, 24
used):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | class: 0 signalling NaN, 1 quiet NaN, 2 zero, 3 finite non-zero number, 4 infinity |
| 0x04 | u32 | sign: 0 positive, 1 negative |
| 0x08 | s32 | unbiased binary exponent |
| 0x10 | u64 | significand, with the leading 1 at bit 60 (52 fraction bits, then 8 guard bits below) |

A double is passed and returned as two 32-bit words: low word first, then
the high word (sign, 11 exponent bits, top 20 fraction bits).

## Functions

### Archive_GetMain () -> archive

Original: func_08843C84

- **Description:** gives the game's `ALL.PAK` archive object, which
  `Game_Run` passes to `Bundle_Open`.
- **Inputs:** none.
- **Output:** the archive object, or none (0) if startup did not create one.
- **Reads / changes:** reads the global holding the archive object (set by
  startup code outside this page). Changes nothing.
- **Behaviour:**
  1. Return the archive object global.

### Bundle_Open (name, archive) -> bundle

Original: func_0899E314

- **Description:** loads a `.stf` bundle (for example `Data\StaticData.stf`)
  into memory, decompressing it if it is gzip-compressed, and makes it the
  current bundle.
- **Inputs:** `name`, a NUL-terminated file name (backslash separators);
  `archive`, a PAK archive object or none.
- **Output:** the address of the bundle in memory, or 0 on failure.
- **Reads / changes:** writes `bundleSize`, `bundleData`, `bundleHeader`,
  `bundleDirectory`, `bundleLoaded` and the word at 0x10C of every directory
  entry; allocates and frees heap memory.
- **Behaviour:**
  1. If `archive` is not none, load the file with
     `Archive_LoadFile(archive, name, address of bundleSize, flags 0)`.
     Otherwise load it with `File_Load(name, address of bundleSize, 0)`.
     Either way `bundleSize` receives the loaded size: the exact size from
     the archive, or the size rounded up to whole sectors from `File_Load`
     **[quirk Q-006]**.
  2. If the result is 0, return 0. Nothing else changes.
  3. If the first byte of the loaded data is 0x1F and the second is 0x8B
     (gzip), decompress:
     1. Let `result` be −1.
     2. Allocate a temporary buffer with `Heap_AllocFromEnd(16, bundleSize)`.
        If that gives 0, skip to step 3.7 (the loaded file is **not** freed;
        **[quirk Q-017]**).
     3. Copy `bundleSize` bytes from the loaded data into the temporary
        buffer (`Lib_MemCopy`), then free the loaded data with `Heap_Free`.
     4. Allocate the output with `Heap_AllocLargest(16, address of a local
        "capacity")`. If that gives 0, `result` stays −1.
     5. Otherwise set `result` to `Gzip_Decompress(output, capacity,
        temporary buffer, address of a local CRC)`.
     6. If `result` is 0 or more (signed), shrink the output to `result`
        bytes with `Heap_Shrink`; otherwise free the output with
        `Heap_Free` (which does nothing if the output is 0). Then free the
        temporary buffer with `Heap_Free`.
     7. If `result` is negative, return 0. `bundleSize` and the other
        bundle globals keep their values.
     8. Otherwise set `bundleSize` to `result`; the bundle is the output
        buffer from now on.
  4. The magic word (`FuTS`) is not checked. Set `bundleData` to the bundle
     (the loaded data, or the decompressed output). Set `bundleHeader` to
     `bundleData`, and `bundleDirectory` to `bundleData` plus the u32 at
     header offset 0x04.
  5. **[exact]** For each index from 0 upwards while it is below the u32 at
     header offset 0x0C (an unsigned comparison, the count read again
     before every pass): set the u32 at offset 0x10C of directory entry
     `index` (entries are 0x114 bytes apart) to 0.
  6. Set `bundleLoaded` to 1 and return `bundleData`.

The caller closes the bundle by freeing it with `Heap_Free` (`Game_Run`
keeps `Data\StaticData.stf` open for the whole run).

### Archive_LoadFile (archive, name, sizeOut, flags) -> buffer

Original: func_089980AC

- **Description:** reads one file out of a PAK archive into a new heap
  buffer.
- **Inputs:** `archive`, a PAK archive object; `name`, a NUL-terminated
  name; `sizeOut`, the address of a u32 or none; `flags`, a u32 (bit 2:
  allocate from the end of the heap).
- **Output:** the buffer, or 0 if the name is not in the archive.
- **Reads / changes:** reads the archive object and the memory file table;
  allocates heap memory; reads from the file; writes `*sizeOut`.
- **Behaviour:**
  1. If `memFilesData` is not 0, call `MemFiles_Load(name, sizeOut, 1 if
     flags bit 2 is set else 0)`. If it returns a non-zero buffer, return
     it. (The table is never set up in the game, so this step never
     returns.)
  2. Look the name up with `Archive_FindEntry`. If the index is negative,
     return 0.
  3. Read the entry's size (s32). **[exact]** The sector count is the size
     divided by 2048 with signed division truncated toward zero, plus 1 if
     the signed remainder is not 0.
  4. Allocate sectorCount × 2048 bytes (u32 arithmetic) with alignment
     0x40: with `Heap_AllocFromEnd` if flags bit 2 is set, else with
     `Heap_Alloc`. The result is not checked for 0.
  5. Read the data with `File_ReadSectors(archive.slot, entry start sector +
     archive.baseSector, sectorCount, buffer)`.
  6. If `sizeOut` is not none, store the entry's size (the exact byte
     size) in it.
  7. Return the buffer.

### MemFiles_Load (name, sizeOut, fromEnd) -> buffer

Original: func_0899830C

- **Description:** copies a file out of a table of files already in memory.
  The table is never set up in the game, so this always returns 0 there;
  it is described for completeness.
- **Inputs:** `name`, a NUL-terminated name; `sizeOut`, the address of a
  u32 or none; `fromEnd`, a u8 (non-zero: allocate from the end of the
  heap).
- **Output:** a new buffer holding the file, or 0.
- **Reads / changes:** reads the memory file table; allocates heap memory;
  writes `*sizeOut`.
- **Behaviour:**
  1. If `memFilesData` is 0, return 0.
  2. Measure the name with `Lib_StrLength` once (call it `len`).
  3. Go through the entries from index 0 while the index is below
     `memFilesCount` (signed comparison). An entry matches when, for every
     `k` from 0 to `len − 1`, the entry's stored character `k` (read as an
     unsigned byte) is not 0 and equals the name's character `len − 1 − k`
     after upper-casing it (bytes `a`–`z` become `A`–`Z`; other bytes are
     unchanged). The stored name is not upper-cased. Because the stored
     name is reversed, this matches whenever the name asked for is a
     **suffix** of the stored name (case-insensitively only on the name
     asked for). **[quirk Q-010]** An empty name matches the first entry.
     The first matching entry is used; if none matches, return 0.
  4. Let `size` be the entry's size (u32). If `sizeOut` is not none, store
     `size` in it.
  5. Allocate `size` rounded up to a multiple of 2048 with alignment 0x40,
     with `Heap_AllocFromEnd` if `fromEnd` is non-zero, else `Heap_Alloc`.
  6. Copy `size` bytes from `memFilesData` + the entry's offset into the
     buffer (`Lib_MemCopy`; the buffer is not checked for 0). Return it.

### Archive_FindEntry (archive, name) -> index

Original: func_08997D9C

- **Description:** finds a file in a PAK archive by name through the
  archive's hash table.
- **Inputs:** `archive`, a PAK archive object; `name`, a NUL-terminated
  name.
- **Output:** the entry index (s32), or −1 if not found.
- **Reads / changes:** reads the archive's bucket table, entries and names.
- **Behaviour:**
  1. `h` = `Archive_HashName(name)` (u32).
  2. `bucket` = `h` modulo `bucketCount` (unsigned). `index` = the bucket's
     value. If `index` is negative, return −1. Let `probes` = 0.
  3. Compare `name` with the entry's name (`Archive_EntryName`) using
     `Lib_StrCaseCmp`. If they are equal (result 0), return `index`.
  4. **[exact]** Otherwise the next bucket is `(bucket × (h / bucketCount))
     modulo bucketCount`, where `h / bucketCount` is the unsigned quotient
     and the product is taken modulo 2^32 before the unsigned modulo.
     **[quirk Q-009]** `index` = that bucket's value; add 1 to `probes`.
  5. If `index` is negative, return −1. If `probes` is greater than
     `bucketCount` (unsigned), return −1. Otherwise go back to step 3.

### Archive_EntryName (archive, index) -> name

Original: func_08997EAC

- **Description:** gives the name of an archive entry.
- **Inputs:** `archive`; `index`, an entry index.
- **Output:** the address `archive.names` + the entry's name offset.
- **Reads / changes:** reads the entry. Changes nothing.
- **Behaviour:**
  1. Return `archive.names` plus the u32 at offset 0x0C of entry `index`.

### Archive_HashName (name) -> hash

Original: func_08997EC8

- **Description:** the hash used for archive names: the classic ELF symbol
  hash over the upper-cased name.
- **Inputs:** `name`, a NUL-terminated string.
- **Output:** a u32 hash below 2^28.
- **Reads / changes:** reads the string.
- **Behaviour:**
  1. `h` = 0. Go through the characters by index from 0 while the index is
     below `Lib_StrLength(name)` (the length is measured again before every
     pass; unsigned comparison).
  2. **[exact]** Take the character as a signed byte. If it is in 0x61–0x7A
     (`a`–`z`), subtract 0x20. Add it, sign-extended to 32 bits, to `h`
     shifted left by 4 (u32 wrap-around).
  3. Let `g` = `h` AND 0xF0000000. If `g` is not 0, XOR `h` with `g`
     shifted right by 24 (logical), then AND `h` with 0x0FFFFFFF.
  4. Return `h` after the last character.

Bytes 0x80–0xFF count as negative numbers in step 2.

### Lib_StrCaseCmp (a, b) -> difference

Original: func_089C4B00

- **Description:** the C library's case-insensitive string comparison
  (`stricmp`).
- **Inputs:** `a`, `b`: NUL-terminated strings.
- **Output:** s32: 0 if equal ignoring case; otherwise the difference of
  the first differing characters after lower-casing.
- **Reads / changes:** reads both strings and the character class table.
- **Behaviour:**
  1. Walk both strings together. At each position, if `a`'s character is
     0, stop. Otherwise lower-case both characters (an upper-case letter
     `A`–`Z` gets 0x20 added) and compare them; if they differ, stop;
     otherwise move to the next position.
  2. **[exact]** At the stop position, take both characters again as
     **unsigned** bytes, lower-case each (`A`–`Z` only), and return `a`'s
     minus `b`'s.

For bytes 0x80–0xFF the original's step 1 (but not step 2) looks the byte
up as a negative index, outside the class table (see Open questions). The
engine treats those bytes as not upper case in both steps.

### Lib_MemSet (dest, value, count) -> dest

Original: func_089C4ACC

- **Description:** the C library's `memset`.
- **Inputs:** `dest`; `value` (only its low 8 bits are used); `count`,
  u32.
- **Output:** `dest`.
- **Behaviour:**
  1. Write the low byte of `value` to `count` bytes from `dest` upwards.
     `count` 0 writes nothing.
  2. Return `dest`.

### Lib_StrCat (dest, source) -> dest

Original: func_089C4BB8

- **Description:** the C library's `strcat`.
- **Output:** `dest`.
- **Behaviour:**
  1. Find the 0 byte ending `dest`; copy `source` there, byte by byte,
     including its 0 byte. No length check.
  2. Return `dest`.

### File_Load (name, sizeOut, fromEnd) -> buffer

Original: func_089A94A8

- **Description:** loads a whole loose file into a new heap buffer.
- **Inputs:** `name`, a NUL-terminated name; `sizeOut`, the address of a
  u32 or none; `fromEnd`, a u8 (non-zero: allocate from the end of the
  heap).
- **Output:** the buffer, or 0 if the file could not be opened.
- **Reads / changes:** prints to the debug console; opens, reads and closes
  a file; allocates heap memory; writes `*sizeOut`.
- **Behaviour:**
  1. Print `Loading "<name>"` and a newline (format `Loading "%s"\n`)
     with `Lib_Printf`.
  2. Open the file with `File_Open`. If the slot number is negative, print
     `[*** FAIL ***]` and a newline, and return 0.
  3. Copy the slot's record with `File_GetInfo`. `bytes` = its
     sectorCount × 2048 (u32).
  4. If `sizeOut` is not none, store `bytes` in it: the size **rounded up
     to whole sectors**, not the file's exact size. **[quirk Q-006]**
  5. Allocate `bytes` with alignment 0x40: `Heap_AllocFromEnd` if
     `fromEnd` is non-zero, else `Heap_Alloc`. The result is not checked.
  6. Read the whole file: `File_ReadSectors(slot, 0, sectorCount,
     buffer)`. The bytes after the end of the file, up to the sector
     boundary, are not written by the read and keep what the memory held
     before (normally 0xBC bytes, since the shipped heap fills memory with
     0xBC when it is created and when it is freed).
  7. Close the slot with `File_Close`, write back the data cache (nothing
     on PC) and return the buffer.

### File_Open (name) -> slot

Original: func_089A8D2C

- **Description:** opens a file for reading in a free file slot and records
  its size.
- **Inputs:** `name`, a NUL-terminated name (relative to the game folder).
- **Output:** the slot number (s32), or −1.
- **Reads / changes:** writes the slot's record; reads `deviceMode`.
- **Behaviour:**
  1. If `deviceMode` is 2, make sure the disc drive is ready (PSP only).
  2. `slot` = `File_FindFreeSlot()`. The result is not checked: if all 16
     slots were busy, the original would use the record before the table.
  3. Build the full path with `File_BuildPath(name)`.
  4. Open the path read-only. If that fails immediately: store the error in
     the slot's `lastError` and call `File_HandleError(slot)`; if it
     returns non-zero go back to the start of this step, else set the
     slot's `id` to −1 and `lastError` to 0 and return −1.
  5. Set the slot's `id` and `number` to `slot`, and `handle` to the new
     handle.
  6. Wait for the open to complete with `File_WaitAll(0)`. If the slot's
     `lastError` is then negative, call `File_HandleError(slot)`; if it
     returns non-zero go back to step 4 (the handle just opened is not
     closed), else set `id` to −1 and `lastError` to 0 and return −1.
     **[quirk Q-007]**: `File_HandleError` always returns 1, so a file that
     cannot be opened is retried for ever and −1 is never returned.
  7. Set `lastError` to 0.
  8. Find the file's size by seeking to offset 0 from the end (keep the
     low 32 bits of the new position), then seek back to offset 0 from the
     start.
  9. **[exact]** `sectorCount` = (size + padding) / 2048, where padding is
     2048 − (size modulo 2048), or 0 if size is a multiple of 2048 (u32
     arithmetic, unsigned shift). Store `size` and `sectorCount` in the
     slot.
  10. Return `slot`.

### File_Close (slot)

Original: func_089A8EF0

- **Description:** closes the file in a slot and frees the slot.
- **Inputs:** `slot`, a slot number.
- **Output:** none.
- **Reads / changes:** the slot's record.
- **Behaviour:**
  1. Close the slot's handle. If that fails: store the error in
     `lastError`, call `File_HandleError(slot)`, and if it returns non-zero
     try closing again (reading the handle again); otherwise go on. If it
     succeeds, set `lastError` to 0.
  2. Set the slot's `id` to −1 and `lastError` to 0.

### File_ReadSectors (slot, firstSector, sectorCount, buffer)

Original: func_089A9110

- **Description:** reads whole sectors of an open file into memory and
  waits until the data is there, retrying on errors.
- **Inputs:** `slot`; `firstSector`, `sectorCount` (u32); `buffer`, the
  destination.
- **Output:** none.
- **Reads / changes:** the slot's `lastError`; the buffer.
- **Behaviour:**
  1. If `deviceMode` is 2, make sure the disc drive is ready (PSP only).
  2. Start the read with `File_ReadSectorsAsync(slot, firstSector,
     sectorCount, buffer)`.
  3. If the slot's `lastError` is not 0, call `File_HandleError(slot)`; if
     it returns non-zero, go back to step 2.
  4. Wait with `File_WaitAll(0)`.
  5. If the slot's `lastError` is not 0, call `File_HandleError(slot)`; if
     it returns non-zero, go back to step 2.
  6. Return. (An error that `File_HandleError` declines is ignored; in the
     game it never declines.)

### File_ReadSectorsAsync (slot, firstSector, sectorCount, buffer)

Original: func_089A8F74

- **Description:** positions an open file and starts reading
  `sectorCount` sectors into `buffer`. On PC the read can simply complete
  here.
- **Inputs:** as `File_ReadSectors`.
- **Output:** none.
- **Reads / changes:** a read request record; the slot's `lastError`.
- **Behaviour:**
  1. If `deviceMode` is 2, make sure the disc drive is ready (PSP only).
  2. `bytes` = sectorCount × 2048 (u32).
  3. If `File_FindFreeRequest()` is not 0, call `File_WaitAll(0)`. (Every
     request is released at the end of this function, so request 0 is
     always free and this wait never happens in the game.)
  4. Take request `File_FindFreeRequest()`: set its second word to −1, its
     `slot` to `slot` and its `buffer` to `buffer`.
  5. **[exact]** `offset` = firstSector × 2048 as a 32-bit value, then
     sign-extended to 64 bits (sectors from 0x100000 up give a negative
     offset).
  6. Seek the slot's handle to `offset` from the start. If the result's low
     32 bits are negative: store them in `lastError`, call
     `File_HandleError(slot)`; if it returns non-zero, call
     `File_WaitAll(0)` and repeat this step; otherwise go on to step 7.
     If the seek succeeded, set `lastError` to 0.
  7. Start reading `bytes` bytes into `buffer`. If that fails immediately:
     store the error in `lastError`, call `File_HandleError(slot)`; if it
     returns non-zero, call `File_WaitAll(0)` and go back to step 6. If it
     started, set `lastError` to 0.
  8. Write back the data cache (nothing on PC). Set the request's `slot`
     to −1 (free).

### File_GetInfo (slot, out)

Original: func_089A9208

- **Description:** copies a slot's record.
- **Inputs:** `slot`; `out`, a 0x18-byte record.
- **Output:** none.
- **Reads / changes:** reads the slot; writes `out`.
- **Behaviour:**
  1. Copy the six words of the slot's record into `out`.
  2. Set `out.id` to 0.

### File_WaitAll (pollOnly) -> 1 or 0

Original: func_089A9258

- **Description:** collects the outcome of the last operation issued on
  every open slot, waiting for each (or, with `pollOnly`, only checking).
- **Inputs:** `pollOnly`, s32: 0 to wait, non-zero to poll.
- **Output:** 1 when every slot was handled; 0 if a poll found an operation
  still running.
- **Reads / changes:** every slot's `lastError`.
- **Behaviour:**
  1. If `deviceMode` is 2, make sure the disc drive is ready (PSP only).
  2. Go through slots 0 to 15 in order, skipping those whose `id` is −1.
     The slot whose record is updated is the one numbered by the slot's
     `id` field (always the same slot).
  3. Waiting (`pollOnly` = 0): wait for the handle's operation. If there
     was no operation pending, set `lastError` to 0. If the wait itself
     failed, set `lastError` to its error. Otherwise, if the operation's
     64-bit result is negative, set `lastError` to its low 32 bits, else to
     0. (The result of an open is the handle, of a read the byte count, of
     a seek the position.)
  4. Polling (`pollOnly` non-zero): check the handle. If the operation is
     still running, return 0 at once (later slots are not looked at). If
     the check failed with an error, set `lastError` to that error; in
     every other case set `lastError` to 0. Then in all three cases, if the
     64-bit result value is negative, set `lastError` to its low 32 bits,
     else set it to 0. **[quirk Q-008]**
  5. Return 1.

The game only calls this with `pollOnly` = 0 from the functions on this
page.

### File_BuildPath (name) -> path

Original: func_089A9D90

- **Description:** makes the full platform path of a game file.
- **Inputs:** `name`, a NUL-terminated name.
- **Output:** the address of `pathBuffer`.
- **Reads / changes:** writes `pathBuffer`.
- **Behaviour:**
  1. Copy `File_DevicePrefix(deviceMode)` into `pathBuffer`
     (`Lib_StrCopy`).
  2. If `deviceMode` is 2, append `/PSP_GAME/USRDIR/` (`Lib_StrCat`).
  3. Append `baseFolder`, then `name`.
  4. Return `pathBuffer`. There is no length check: a path of 260
     characters or more runs past the buffer.

On PC: the folder holding the game's `USRDIR` contents, then `baseFolder`
(empty), then `name`.

### File_DevicePrefix (mode) -> prefix

Original: func_089A89A8

- **Description:** the device prefix for a device mode.
- **Inputs:** `mode`, s32 (0–3).
- **Output:** `devicePrefixes[mode]` (no range check).
- **Behaviour:**
  1. Return entry `mode` of `devicePrefixes`.

### File_FindFreeSlot () -> slot

Original: func_089A9E20

- **Description:** finds the lowest free file slot.
- **Output:** the slot number 0–15, or −1 if all are in use.
- **Behaviour:**
  1. Return the first slot, from 0 upwards, whose `id` is −1; −1 if none.

### File_FindFreeRequest () -> request

Original: func_089A9E64

- **Description:** finds the lowest free read request.
- **Output:** the request number 0–31, or −1 if all are in use.
- **Behaviour:**
  1. Return the first request, from 0 upwards, whose `slot` is −1; −1 if
     none.

### File_HandleError (slot) -> retry

Original: func_089A9F9C

- **Description:** decides what to do after a file operation failed: wait a
  moment (or for the disc to come back) and ask the caller to retry.
- **Inputs:** `slot`, the slot whose operation failed (not used).
- **Output:** u32, always 1 ("retry"). **[quirk Q-007]**
- **Reads / changes:** reads `umdPresent`/`umdReady` and `errorCallback`;
  prints to the debug console; may block.
- **Behaviour:**
  1. If `Umd_IsReady()` is non-zero: sleep 1000 microseconds, then call
     `errorCallback` if it is set, and return 1.
  2. Otherwise: call `errorCallback` if it is set; print
     `\n******************\nWaiting for UMD re-insertion!\n******************\n`;
     wait until bit 0x1 of `umdEvent` is set; print
     `\n******************\nUMD back in and ready!\n******************\n`;
     return 1.

On PC `Umd_IsReady` is always 1, so this sleeps about 1 ms and returns 1.

### File_ErrorCallback ()

Original: func_08843594

- **Description:** the error callback startup installs for
  `File_HandleError`. It does nothing.
- **Behaviour:**
  1. Return.

### Umd_IsReady () -> 0 or 1

Original: func_089B4BE4

- **Description:** tells whether the disc is present and ready.
- **Output:** 1 if both `umdPresent` and `umdReady` are non-zero, else 0.
- **Behaviour:**
  1. Return 1 if both flags are non-zero, else 0. On PC: always 1.

### Heap_Alloc (align, size) -> address

Original: func_089AA2C4

- **Description:** allocates memory from the start of the heap: the lowest
  free block that fits.
- **Inputs:** `align`, u32, a power of two; `size`, u32 bytes.
- **Output:** the address of the memory (aligned to `align`), or 0.
- **Reads / changes:** the heap's blocks and globals; prints on failure.
- **Behaviour:**
  1. If `size` is 0, return 0.
  2. In guard mode, call `Heap_DebugHook(0, 1)` and add 4 to `size`.
  3. Round `size` up to a multiple of `align`.
  4. Walk the blocks upwards (through `next`) starting at `firstFree`. For
     each **free** block, with `blockSize` its size:
     1. `padding` = the block's start rounded up to `align`, minus the
        start.
     2. Count the block for the failure message: add 1 to the free block
        count, add `blockSize` to the free total, and keep the largest
        `blockSize` seen (unsigned).
     3. If `blockSize` is less than `padding + size` (unsigned), go on to
        the next block.
     4. Otherwise take this block (first fit) and stop walking.
  5. If no block was taken, print the failure message (below) with the
     rounded `size`, and return 0.
  6. `user` = start rounded up to `align`; `padding` = `user` − start;
     `rest` = `blockSize` − (`padding` + `size`).
  7. **[exact]** If `rest` is 0x41 or more: take a descriptor with
     `Heap_TakeDescriptor` and make it a new free block just above:
     prev = the taken block, next = the taken block's next, start = user =
     the taken block's start + `padding` + `size`, sizeFlags = `rest` with
     the free flag. If the new block has a next block, set that block's
     prev to the new block. Set the taken block's next to the new block. If
     `lastBlock` was the taken block, set it to the new block. Then set
     `rest` to 0. If `rest` is 0x40 or less, the block keeps those bytes.
  8. Set the taken block's size to `padding + size + rest` and its flag to
     "allocated from the start"; set its `user` to `user`.
  9. In guard mode, write the block's size (u32) into its last 4 bytes
     (the block's start + its size − 4).
  10. If the taken block was `firstFree`: walk upwards from it and set
      `firstFree` to the first free block found, or none.
  11. Add the block's size to `bytesInUse`; if that is above
      `peakBytesInUse` (unsigned), copy it there.
  12. Return `user`.

Failure message (each line printed with `Lib_Printf`), shared by the
allocators:

```
(newline)*******************************************************
Heap::AllocAlign()
------------------
Failed to alloc <size> bytes of memory
Largest free block: <largest> bytes
Total free: <total> bytes in <count> blocks
*******************************************************
(empty line)
```

The numbers are printed with `%d`. `Heap_AllocFromEnd` prints
`Heap::AllocAlignFromEnd()` with a 25-dash line instead;
`Heap_AllocLargest` prints `Heap::AllocLargestBlock()`, an 18-dash line,
and `Failed to allocate largest block` instead of the "Failed to alloc"
line.

### Heap_AllocFromEnd (align, size) -> address

Original: func_089AA698

- **Description:** allocates memory from the end of the heap: the highest
  free block that fits, using its top part.
- **Inputs / output:** as `Heap_Alloc`.
- **Reads / changes:** as `Heap_Alloc`.
- **Behaviour:**
  1. If `size` is 0, return 0. In guard mode, call `Heap_DebugHook(0, 1)`
     and add 4 to `size`. Round `size` up to a multiple of `align`.
  2. Walk the blocks downwards (through `prev`) starting at `lastBlock`.
     For each **free** block, with `blockSize` its size and `end` = start +
     `blockSize`:
     1. **[exact]** `user` = (`end` − `size` − `align` + 1) with the low
        bits cleared (AND NOT (`align` − 1)), u32 arithmetic. This is one
        whole `align` lower than the highest aligned address that would
        fit, unless (`end` − `size`) modulo `align` is `align` − 1.
        **[quirk Q-012]**
     2. Count the block for the failure message as in `Heap_Alloc`.
     3. `needed` = `end` − `user`. If `blockSize` is less than `needed`
        (unsigned), go on to the next lower block. Otherwise take this
        block and stop walking.
  3. If no block was taken, print the failure message with the rounded
     `size` and return 0.
  4. `rest` = `blockSize` − `needed`.
  5. **[exact]** If `rest` is 0x41 or more: take a descriptor and make it a
     new free block just below: next = the taken block, prev = the taken
     block's prev, start = the taken block's start, sizeFlags = `rest` with
     the free flag (its `user` is left as it was). If the taken block had a
     prev block, set that block's next to the new block. Set the taken
     block's prev to the new block. If `firstBlock` was the taken block,
     set it to the new block; if `firstFree` was the taken block, set it to
     the new block. Then set the taken block's `user` and `start` to
     `user` and its size to `needed`.
  6. If `rest` is 0x40 or less: the block keeps its start and its whole
     size; set its `user` to `user`. If the block is `firstFree`, walk
     upwards from it looking for a free block: the block itself still
     counts as free at this point, so `firstFree` stays on it.
     **[quirk Q-011]**
  7. Set the block's flag to "allocated from the end".
  8. In guard mode, write the block's size into its last 4 bytes.
  9. Add the block's size to `bytesInUse` and update `peakBytesInUse` as in
     `Heap_Alloc`. Return `user`.

### Heap_AllocLargest (align, sizeOut) -> address

Original: func_089AA9B4

- **Description:** takes the whole largest free block.
- **Inputs:** `align`, a power of two; `sizeOut`, the address of a u32 or
  none.
- **Output:** the aligned start of the block, or 0 if no block is free.
- **Reads / changes:** as `Heap_Alloc`; writes `*sizeOut`.
- **Behaviour:**
  1. In guard mode, call `Heap_DebugHook(0, 1)` (no 4 bytes are added
     here).
  2. Walk upwards from `firstFree` through every block. For each free
     block, count it (count, total) and if its size is greater than the
     largest so far (unsigned, starting from 0), remember it. Equal sizes
     keep the lower block.
  3. If none was found, print the failure message (largest, total and
     count all 0) and return 0.
  4. Set the block's `user` to its start rounded up to `align`, its flag to
     "allocated from the start". Its size is unchanged.
  5. In guard mode, write the size into the block's last 4 bytes.
  6. If the block was `firstFree`, walk upwards from it to the first free
     block (the block itself is already marked in use) and set `firstFree`
     to it, or none.
  7. Add the size to `bytesInUse` and update `peakBytesInUse`.
  8. If `sizeOut` is not none, store the block's **whole** size in it,
     including the alignment padding before `user` (and the guard word in
     guard mode). **[quirk Q-013]**
  9. Return `user`.

### Heap_Shrink (address, newSize) -> 0

Original: func_089AAC4C

- **Description:** gives back the end of a block that is bigger than
  needed.
- **Inputs:** `address`, an address returned by an allocator; `newSize`,
  u32 bytes still needed from `address` on.
- **Output:** always 0.
- **Reads / changes:** the block and its neighbours; `bytesInUse`.
- **Behaviour:**
  1. Find the block with `Heap_FindBlock(address)`. The result is not
     checked: `address` must belong to a block.
  2. In guard mode, call `Heap_DebugHook(0, 1)`.
  3. **[exact]** `newBlockSize` = (`newSize` + (`user` − start) + 15) with
     the low 4 bits cleared. If it is not less than the block's size
     (unsigned), return 0: blocks never grow.
  4. Set the block's size to `newBlockSize` (flags kept). `freed` = old
     size − `newBlockSize`.
  5. If the next block exists and is free: lower its `start` by `freed`,
     set its `user` to the new start, add `freed` to its size, subtract
     `freed` from `bytesInUse`, and return 0.
  6. If the next block exists and is neither free nor in use (only a
     spare descriptor would be; this does not happen), return 0 without
     doing anything else.
  7. Otherwise take a descriptor and make it a new free block above:
     prev = the block, next = the block's next, start = user = the block's
     start + `newBlockSize`, size `freed` with the free flag. If it has a
     next block, set that block's prev to it; set the block's next to it;
     if `lastBlock` was the block, set it to the new block. If `firstFree`
     is none, or the new block's start is lower than `firstFree`'s start
     (unsigned), set `firstFree` to the new block. Subtract `freed` from
     `bytesInUse`. Return 0.

The guard word is not rewritten, and no minimum size applies to the new
free block.

### Heap_Free (reference)

Original: func_089AAE20

- **Description:** frees a heap allocation and clears the caller's
  pointer. Freeing the bundle is how a bundle is closed.
- **Inputs:** `reference`, the address of a pointer variable holding an
  address returned by an allocator (or 0).
- **Output:** none.
- **Reads / changes:** the block, its neighbours, `firstFree`,
  `lastBlock`, `bytesInUse`, the spare list, `*reference`.
- **Behaviour:**
  1. Find the block with `Heap_FindBlock(*reference)`.
  2. In guard mode, call `Heap_DebugHook(0, 1)`.
  3. If no block was found, return; `*reference` is left unchanged.
  4. Note the block's prev and next blocks (as they are now). Subtract the
     block's size from `bytesInUse`.
  5. If heapFlags bit 1 is set, fill the whole block (from its start, its
     whole size) with the byte 0xBC (`Lib_MemSet`). The shipped game has
     this bit set.
  6. If the prev block exists and is free, merge into it: set prev's next
     to the noted next; if that exists, set its prev to prev; add the
     block's size to prev's size (keeping prev's flags); if `lastBlock`
     was the block, set it to prev; release the block's descriptor with
     `Heap_ReleaseDescriptor`; from now on "the block" is prev.
  7. If the noted next block exists and is free, merge it in: set the
     block's next to next's next; if that exists, set its prev to the
     block; add next's size to the block's size; if `lastBlock` was next,
     set it to the block; if `firstFree` was next, set it to the block;
     release next's descriptor.
  8. If the block's start is lower than `firstFree`'s start (unsigned),
     set `firstFree` to the block. (`firstFree` is not checked for none:
     see Open questions.)
  9. Set the block's flags to "free" (size kept). Set `*reference` to 0.

### Heap_DebugHook (a, b)

Original: func_089AB028

- **Description:** an empty hook every heap function calls in guard mode.
- **Behaviour:**
  1. Return.

### Heap_ReleaseDescriptor (descriptor)

Original: func_089AB030

- **Description:** puts a descriptor back on the spare list.
- **Behaviour:**
  1. Set its flags to "spare" (size kept), and its prev, next, start and
     user to 0.
  2. Set its next to `spareList`; if `spareList` is not none, set that
     descriptor's prev to it. Set `spareList` to it.
  3. Subtract 1 from `descriptorsInUse`.

### Heap_TakeDescriptor () -> descriptor

Original: func_089AB090

- **Description:** takes the first spare descriptor.
- **Output:** the descriptor. Its fields are left as they were.
- **Behaviour:**
  1. Take the descriptor at `spareList` (not checked for none: the pool
     must not run out). Set `spareList` to its next; if that is not none,
     set its prev to none.
  2. Add 1 to `descriptorsInUse`; if it is above `peakDescriptorsInUse`
     (unsigned), copy it there.
  3. Return the descriptor.

### Heap_FindBlock (address) -> descriptor

Original: func_089AB0DC

- **Description:** finds the block an address was handed out from.
- **Output:** the block whose `user` equals `address`, or none.
- **Behaviour:**
  1. Walk downwards from `lastBlock` through `prev`; return the first
     block whose `user` equals `address`; none if the walk ends. Free
     blocks are not skipped (a free block's `user` is its old value).

### Gzip_Decompress (output, capacity, input, crcOut) -> length

Original: func_089BCB60

- **Description:** decompresses a gzip file (RFC 1952) held in memory.
- **Inputs:** `output`, the destination; `capacity`, u32 bytes available
  there; `input`, the gzip data; `crcOut`, the address of a u32 or none.
- **Output:** s32: the decompressed length, or a negative error code:
  0x80000108 (bad data), 0x80000004 (compression method is not deflate),
  0x80000104 (output does not fit).
- **Reads / changes:** reads `input`; writes `output` and `*crcOut`.
- **Behaviour:**
  1. `data` = `Gzip_GetData(input)`. If it is 0, return 0x80000108.
  2. If the byte at `input` + 2 is not 8, return 0x80000004.
  3. `result` = `Inflate(output, capacity, data, address of a local "end")`.
     If it is negative, return it.
  4. Read two u32 at `end` (no alignment needed): the CRC-32 and the
     length. If the length is not equal to `result`, return 0x80000108.
  5. The CRC-32 is **not** checked. **[quirk Q-015]** If `crcOut` is not
     none, store the CRC-32 from the file in it. Return `result`.

### Gzip_GetInfo (input, extraOut, nameOut, commentOut, crc16Out, dataOut) -> status

Original: func_089BCC3C

- **Description:** parses a gzip header and reports where its optional
  parts and the compressed data are.
- **Inputs:** `input`; five output addresses, each may be none
  (`crc16Out` is the address of a u16, the others of pointers).
- **Output:** s32: 0, or 0x80000103 if `input` is none, or 0x80000108 if
  the first two bytes are not 0x1F 0x8B.
- **Behaviour:**
  1. Set every output that is not none to 0 (`crc16Out` as a u16).
  2. If `input` is none, return 0x80000103. If byte 0 is not 0x1F or
     byte 1 is not 0x8B, return 0x80000108. Bytes 2 and 4–9 are not
     looked at here.
  3. `p` = `input` + 10. `flags` = byte 3.
  4. If flags bit 2 (FEXTRA) is set: `xlen` = the u16 at `p`. Store `p`
     (the address of the length field itself) in `extraOut`. Advance `p`
     by `xlen` only, **not** by the 2 bytes of the length field.
     **[quirk Q-014]**
  5. If flags bit 3 (FNAME) is set: store `p` in `nameOut`; advance `p`
     past the next 0 byte.
  6. If flags bit 4 (FCOMMENT) is set: likewise with `commentOut`.
  7. If flags bit 1 (FHCRC) is set: store the u16 at `p` in `crc16Out`
     if it is not none; advance `p` by 2.
  8. Store `p` in `dataOut`. Return 0.

All 79 shipped bundles have flags = 0x08 (a file name only).

### Gzip_GetData (input) -> address

Original: func_089BCD90

- **Description:** the address of the compressed data in a gzip file.
- **Output:** the address `Gzip_GetInfo` reports, or 0 if it returned an
  error.
- **Behaviour:**
  1. Call `Gzip_GetInfo(input, none, none, none, none, address of a local)`.
  2. If the status is negative, return 0; otherwise the local.

### Inflate (output, capacity, input, endOut) -> length

Original: func_089BCDD0

- **Description:** decompresses a raw DEFLATE stream (RFC 1951) into a
  buffer. It is a hand-written routine; the original splits it into
  several pieces (the entries after this one), all sharing its state.
- **Inputs:** `output`; `capacity` (u32); `input`, the first byte of the
  stream; `endOut`, the address of a pointer or none.
- **Output:** s32: the number of bytes written, or 0x80000108 (invalid
  stream) or 0x80000104 (output full).
- **Reads / changes:** reads `input` (with no length limit); writes
  `output` and `*endOut`.
- **Behaviour:**
  1. Decode blocks one after another, exactly as RFC 1951 describes, until
     the end-of-block code of a block marked final.
  2. Block type 3 is an error (0x80000108).
  3. Stored block: skip to the next byte boundary, read LEN and NLEN. If
     LEN bytes do not fit in the space left, return 0x80000104; then, if
     NLEN is not the one's complement of LEN, return 0x80000108. Copy LEN
     bytes.
  4. Fixed-code blocks use the standard fixed codes.
  5. Dynamic blocks: read HLIT, HDIST, HCLEN and the code-length code
     lengths; then the literal/length code lengths (HLIT + 257 of them)
     and **separately** the distance code lengths (HDIST + 1). A repeat
     code (16, 17 or 18) that would run past the end of the literal/length
     lengths is an error (0x80000108), even though RFC 1951 allows it to
     continue into the distance lengths. **[quirk Q-016]** Code 16 with no
     earlier length is an error. A set of lengths that does not form a
     valid code is an error (the exact test is in Open questions).
  6. A literal byte when the output is already full: 0x80000104. A
     length/distance pair whose length would run past the end of the
     output: 0x80000104. A distance reaching before the start of the
     output: 0x80000108. A symbol with no code (including literal/length
     symbols 286–287 and distance symbols 30–31): 0x80000108. Copies may
     overlap (byte by byte, front to back).
  7. On success, if `endOut` is not none, store in it the address of the
     first byte after the last bit of the stream (the end rounded up to a
     whole byte). Return the number of bytes written.

There is no input length: a damaged or truncated stream makes the
original read on past the end of the input.

### Inflate_DistanceExtra (internal)

Original: func_089BD050

- **Description:** part of `Inflate` (it uses `Inflate`'s state, not a
  normal call): rejects an invalid distance symbol and reads the extra
  bits of a distance code, adding them to the distance. Behaviour is that
  of `Inflate`, step 6.

### Inflate_LengthOrEndOfBlock (internal)

Original: func_089BD06C

- **Description:** part of `Inflate`: for a literal/length symbol that is
  not a literal, either ends the block (symbol 256: go on with the next
  block, or finish and report the end of the input if the block was
  final; this is also where `Inflate` returns) or reads the extra bits of
  the length. Behaviour is that of `Inflate`, steps 1, 6 and 7.

### Inflate_DecodeWithWidth (internal)

Original: func_089BD0E8

- **Description:** part of `Inflate`: decodes one Huffman symbol, looking
  at a given number of bits first (used for distance codes).

### Inflate_DecodeSymbol (internal)

Original: func_089BD128

- **Description:** part of `Inflate`: decodes one Huffman symbol (a table
  lookup for short codes, then bit by bit for longer ones), refilling the
  bit buffer from the input as needed.

### Inflate_ReadDistanceLengths (internal)

Original: func_089BD184

- **Description:** part of `Inflate`: adds 1 to the count it is given
  (HDIST + 1) and goes on as `Inflate_ReadCodeLengths`.

### Inflate_ReadCodeLengths (internal)

Original: func_089BD188

- **Description:** part of `Inflate`: reads a given number of code lengths
  with the code-length code (symbols 0–15 are lengths; 16 repeats the
  previous length 3–6 times, 17 gives 3–10 zeros, 18 gives 11–138
  zeros), rejects an overrun (`Inflate`, step 5), then goes on as
  `Inflate_BuildTable`.

### Inflate_BuildTable (internal)

Original: func_089BD294

- **Description:** part of `Inflate`: sorts the non-zero code lengths and
  builds the decoding table of a canonical Huffman code, rejecting
  invalid sets. The same piece of code also holds the stored-block copy
  (`Inflate`, step 3) and the two error exits.

### Sys_WriteFd (fileNumber, bytes, count) -> result

Original: func_08969CE4

- **Description:** writes bytes to an open file by its C-library file
  number, mapping 0, 1 and 2 to the console handles.
- **Inputs:** fileNumber (s32); bytes (pointer); count (u32).
- **Output:** s32. The number of bytes written, a negative system error
  code from the write, or −9 (bad file number).
- **Reads / changes:** the console handles of the platform.
- **Behaviour:**
  1. Pick the handle: file number 1 gives the platform's standard output
     handle, 2 its standard error handle, 0 its standard input handle. Any
     other number, negative ones included, is used as the handle itself.
  2. If the handle is negative, return −9 without writing.
  3. Otherwise write `count` bytes from `bytes` to the handle and return
     what the write returns.
- **PC engine:** the PSP console handles (`sceKernelStdout`,
  `sceKernelStderr`, `sceKernelStdin`) and the write call (`sceIoWrite`) are
  replaced by the host's standard output / standard error (or a log).
  Writing to standard input does nothing.

### Lib_Printf (format, …) -> count

Original: func_089C3DE0

- **Description:** C `printf`: formats text to the standard-output stream
  (the debug console).
- **Inputs:** format (pointer to NUL-terminated text); the variable
  arguments, laid out as the PSP calling convention lays them out (32-bit
  words; doubles 8-byte aligned).
- **Output:** s32, what `Lib_VPrintfStream` returns.
- **Reads / changes:** the library state record; the standard-output
  stream's state link (offset 0x54).
- **Behaviour:**
  1. Take the standard-output stream from the library state record.
  2. Store the library state record in that stream's state link.
  3. Call `Lib_VPrintfStream` with the stream, the format and the variable
     arguments, and return its result.

### Lib_VPrintfStream (stream, format, arguments) -> count

Original: func_089C58F0

- **Description:** C `vfprintf`. Chooses the full formatter if the format
  seems to contain a floating-point conversion, otherwise the smaller
  integer-only formatter.
- **Inputs:** stream (stream record); format (text); arguments (argument
  list position).
- **Output:** s32, the chosen formatter's result.
- **Reads / changes:** the stream's state link.
- **Behaviour:**
  1. Scan the format from the start, character by character (characters
     are signed bytes):
     1. A character that is not `%` is skipped.
     2. A `%` followed by the terminating NUL is skipped (and the scan then
        ends).
     3. Otherwise move to the character after the `%`. While that character
        is below `A` (value under 0x41, so also every byte 0x80–0xFF) and
        the character after it is not NUL, move one character on.
     4. If the character reached is one of `E`, `G`, `L`, `e`, `f`, `g`, the
        format counts as a floating-point format: stop scanning. Otherwise
        continue the scan from the character after it.
  2. If the scan found a floating-point conversion, call `Lib_FormatFull`,
     else `Lib_FormatInt`, with the stream's state link, the stream, the
     format and the arguments. Return its result.
- **Quirks:** a length letter between `%` and the conversion (`%lf`, `%hf`,
  `%qe`) stops step 1.3 at that letter, so such a conversion is not
  recognised. If no other conversion in the format is recognised, the
  integer formatter runs and prints the conversion letter itself without
  consuming the double **[quirk Q-018]**. `%%f` and similar are recognised as
  floating point; this only changes which formatter runs (same output).

### Lib_FormatInt (state, stream, format, arguments) -> count

Original: func_089C70F8

- **Description:** the formatting engine without floating point (a BSD
  style `vfprintf`): `%c %d %i %D %n %o %O %p %s %u %U %x %X`, flags
  `space # ' * - + . 0`, width, precision and the length letters `h l ll q`.
- **Inputs:** state (library state record, unused here); stream (stream
  record); format (text); arguments (argument list position, read as
  consecutive 32-bit words).
- **Output:** s32, the number of characters produced (see step 9 for
  string streams).
- **Reads / changes:** the stream record; the global library state record
  and the global "maximum multibyte length" value (1); the integer
  formatter's staging buffer (through `Lib_PutIntBuffered`).
- **Behaviour:** "emit N bytes" means: for a string stream (flag 0x200),
  copy the smaller of N and the room left to the stream's position, then
  advance the position and reduce the room by that amount (no NUL is
  written). For a file stream, first, if both the stream's file number and
  its flags are 0, set the file number to 1; then pass the bytes to
  `Lib_PutIntBuffered` with the file number and mode 0. Padding is emitted
  in pieces of at most 16 bytes taken from a 16-space or a 16-zero string.
  1. Set the produced count to 0 and a multibyte shift state to 0.
  2. **Literal text.** Remember where the text segment starts. Repeatedly
     decode one character at the current position with
     `Lib_MultiByteToWide` (the global library state, a 16-bit output, the
     maximum length 1, the shift state). If the result is 0 or negative,
     stop without moving. Otherwise advance by the result; if the decoded
     character is `%`, step back onto the `%` and stop.
  3. If the segment (from its start to the current position) is not empty,
     emit it and add its length to the produced count.
  4. If the last decode result was 0 or negative, go to step 10.
  5. If the stream is a string stream whose room left is 0 or negative, go
     to step 10.
  6. **Conversion.** Skip the `%`. Reset: flags 0, width 0, precision −1,
     sign character none. Read characters one at a time and act:
     - space: sign character becomes a space, unless one is already set.
     - `#`: ALT. `'`: GROUP. `-`: LEFT. `+`: sign character `+`. `0`:
       ZEROPAD.
     - `*`: take the next argument as a signed width. If negative, the width
       is its negation and LEFT is set.
     - `1`–`9`: read this and all following decimal digits into the width
       (each step: width × 10 + digit, wrapping at 32 bits). The character
       after the digits is acted on next.
     - `.`: if the next character is `*`, take the next argument as the
       precision, using −1 if it is negative. Otherwise read the following
       decimal digits (there may be none, giving 0) the same way, use −1 if
       the result is negative, and act on the character after them.
     - `h`: SHORT. `l`: if the next character is also `l`, skip it and set
       QUAD, else set LONG. `q`: QUAD.
     - a conversion letter: go to step 7.
     - NUL: go to step 10.
     - any other character: it is output as a one-character text, with the
       sign character cleared (continue at step 8 with that text). No
       argument is consumed.
  7. **Taking the value.** Integer arguments are always one 32-bit word.
     QUAD and LONG change nothing; SHORT keeps only the low 16 bits
     (sign-extended for `d`/`i`, zero-extended for the unsigned
     conversions). The checks are made in the order QUAD, LONG, SHORT.
     - `c`: the low byte of the next argument is a one-character text; the
       sign character is cleared.
     - `D` (sets LONG), `d`, `i`: signed value. If negative, the sign
       character becomes `-` and the magnitude is 0 minus the value, taken
       as unsigned (so −2147483648 prints 2147483648). Decimal.
     - `O` (sets LONG), `o`: unsigned, octal. `U` (sets LONG), `u`:
       unsigned, decimal. `x`: unsigned, lower-case hexadecimal; `X`: upper
       case. For `x`/`X`, HEXPREFIX is set when ALT is set and the value is
       not 0. These clear the sign character.
     - `p`: the argument as unsigned, lower-case hexadecimal, HEXPREFIX
       always set, prefix letter `x`; sign character cleared.
     - `s`: the argument is a text pointer; none gives `(null)`. If the
       precision is 0 or more, the length is the position of the first NUL
       within the first `precision` bytes (`Lib_MemFindByte`), or the
       precision if there is none; otherwise the length is `Lib_StrLength`
       of the text. Sign character cleared; no precision zeros.
     - `n`: store the produced count into the location given by the next
       argument: 32 bits if QUAD or LONG, else 16 bits if SHORT, else 32
       bits. Nothing is output; continue at step 2.
     For numbers: the precision zeros (step 8) are precision minus the
     digit count. If the precision is 0 or more, clear ZEROPAD. If the value
     is not 0 or the precision is not 0, write the digits into a 40-byte
     conversion area from its end backwards: octal digits, then, if ALT and
     the first digit is not `0`, an extra leading `0`; decimal digits;
     hexadecimal digits from `0123456789abcdef` or `0123456789ABCDEF`. If
     the value is 0 and the precision is 0, there are no digits (also for
     `%#.0o`). For a decimal conversion with GROUP, pass the digits to
     `Lib_GroupThousands` (destination: the start of the conversion area,
     end: the end of the area) and use its result and length.
  8. **Output.** Let size be the text length, and the field size be the
     larger of size and the precision-zeros base (the precision for numbers,
     0 otherwise), plus 1 if there is a sign character, or else plus 2 if
     HEXPREFIX is set. Then:
     1. If neither LEFT nor ZEROPAD is set, emit (width − field size)
        spaces, if positive.
     2. Emit the sign character if there is one; otherwise, if HEXPREFIX is
        set, emit `0` and the prefix letter (the conversion letter: `x` or
        `X`; `x` for `%p`).
     3. If ZEROPAD is set and LEFT is not, emit (width − field size) zeros,
        if positive.
     4. Emit (precision − size) zeros, if positive (numbers only).
     5. Emit the text.
     6. If LEFT is set, emit (width − field size) spaces, if positive.
     7. Add the larger of the field size and the width to the produced
        count, and continue at step 2.
  9. (String streams) the produced count includes characters that did not
     fit; but once the room is used up, step 5 stops before the next
     conversion.
  10. **End.** For a file stream, call `Lib_PutIntBuffered` with the
      stream's file number as it is now, no bytes, and mode 1 (flush).
      Return the produced count.
- **Quirks:** `ll` and `q` read one 32-bit word, not 64 bits, so a 64-bit
  argument prints its low half and shifts every later argument
  **[quirk Q-021]**. A string stream stops formatting once it is full, so the
  returned count is not the full length **[quirk Q-024]**. `%#.0o` with 0
  prints nothing (C requires `0`). An unknown conversion letter is printed
  as itself, including `e`, `f`, `g`, `E`, `G`, `F` in this formatter.

### Lib_FormatFull (state, stream, format, arguments) -> count

Original: func_089C59E0

- **Description:** the same formatting engine as `Lib_FormatInt`, with
  floating-point conversions `%e %E %f %g %G` and the `L` letter.
- **Inputs, output:** as `Lib_FormatInt`.
- **Reads / changes:** as `Lib_FormatInt`, but output goes through
  `Lib_PutFullBuffered` (its own staging buffer); also the float text
  buffer.
- **Behaviour:** first call `Lib_LocaleInfo` and ignore the result. Then
  exactly the steps of `Lib_FormatInt` (with `Lib_PutFullBuffered` in place
  of `Lib_PutIntBuffered`, and a 348-byte conversion area), plus:
  1. `L` sets LONGDOUBLE, which nothing reads.
  2. `e`, `E`, `f`, `g`, `G`:
     1. If the precision is −1, use 6.
     2. Round the argument position up to a multiple of 8 and take the
        next 8 bytes as a double.
     3. For `g` and `G`, choose the style **[exact]**: if the value
        compares equal to 0.0 (`Soft_Compare`), let X be 1.0. Otherwise let
        Y be the value, negated with `Soft_Negate` if it compares below
        0.0, and X be `Lib_Log10` of Y. If X compares at least −4.0 and
        below the precision converted to double (`Soft_IntToDouble`), the
        style is `f`; otherwise `e` for `g` and `E` for `G`. Trailing zeros
        will be stripped.
        For `e`, `E`, `f` the style is the letter itself and nothing is
        stripped.
     4. If ALT is set: a precision of 0 becomes 1, and nothing is stripped.
     5. Call `Lib_FloatToText` with the value, the precision, the style, the
        strip choice, and the conversion's sign character as the place for
        a minus sign. The text is its result and size its
        `Lib_StrLength`.
     6. With GROUP, call `Lib_GroupThousands` (destination and start: the
        text; end: text + size) and use its result and length.
     7. Output as in step 8, with no precision zeros. ZEROPAD stays set
        whatever the precision.
- **Quirks:** `%g` is not C's `%g`: the precision counts decimal places,
  not significant digits, and the `f` style is chosen when the base-10
  logarithm (not its floor) is below the precision **[quirk Q-022]**. ALT turns
  precision 0 into 1 for every float conversion (`%#.0f` of 2 prints
  `2.0`) **[quirk Q-022]**. Infinity and NaN print as `Inf`, `-Inf`, `NaN`;
  with a `+` or space flag the sign character is added in front even of
  `-Inf`.

### Lib_PutIntBuffered (fileNumber, bytes, count, mode) -> result

Original: func_089C6F9C

- **Description:** staged writer used by `Lib_FormatInt`: collects output
  in 128-byte pieces.
- **Inputs:** fileNumber (s32); bytes (pointer); count (u32); mode (s32):
  1 flushes, anything else appends.
- **Output:** s32 (u32 count in append mode). Flush: what the write
  returned. Append: `count`, or 0 if a write returned 0.
- **Reads / changes:** this writer's staging buffer, staged count and
  write position.
- **Behaviour:**
  1. Mode 1: call `Sys_WriteFd` with the staging buffer and the staged
     count (even 0); set the staged count to 0 and the write position to
     the buffer start; return the write's result. `bytes` and `count` are
     ignored.
  2. Otherwise, for each of the `count` bytes in order: store it at the
     write position and advance; add 1 to the staged count. If the staged
     count is now 128 or more (signed comparison), call `Sys_WriteFd` with
     the staging buffer and the staged count, then set the write position
     to the buffer start and the count to 0; if the write returned 0,
     return 0 at once.
  3. Return `count`.
- **Note:** the staging buffer is not tied to a file number: whatever is
  staged goes to the file number of the call that flushes it.

### Lib_PutFullBuffered (fileNumber, bytes, count, mode) -> result

Original: func_089C5794

- **Description:** the same staged writer as `Lib_PutIntBuffered`, with its
  own staging buffer, count and position, used by `Lib_FormatFull`.
- **Inputs, output, behaviour:** exactly as `Lib_PutIntBuffered`.

### Lib_FloatToText (value, precision, style, strip, signOut) -> text

Original: func_089C5034

- **Description:** converts a double to decimal text in `f` or `e`/`E`
  style. It is not a correctly rounded conversion: digits are produced by
  double arithmetic and the result is rounded on the decimal digits, so the
  engine must follow these steps instead of using the host's `printf`.
- **Inputs:** value (double); precision (s32, digits after the point);
  style (signed byte: `f`, or the exponent letter `e`/`E`; anything other
  than `f` is the exponent style); strip (s32: non-zero removes trailing
  zeros); signOut (pointer to one byte, or none).
- **Output:** pointer to the float text buffer (always its start).
- **Reads / changes:** the float text buffer; the byte at `signOut`.
- **Behaviour:** all double operations below are `Soft_*` operations
  (IEEE double, round to nearest even); "compare" is `Soft_Compare`.
  Digits are stored as characters `0` + digit. The constant eps₀ is the
  double 2⁻⁵⁴ (5.551115123125783e-17).
  1. If the exponent bits are all ones: write `-Inf` (sign bit set) or
     `Inf` (fraction 0), else `NaN`, as text into the buffer and return it.
  2. The digit area starts at the buffer start. If the value compares below
     0.0: if `signOut` is given, store `-` there; otherwise store `-` at the
     buffer start and let the digit area start one byte later. Then negate
     the value. (−0.0 compares equal to 0.0: no sign.)
  3. n (digits produced) = 0. If the value compares at least 1.0: let I be
     `Lib_Floor` of the value, and the value becomes value − I. Then, while
     n is below 163: d = `Soft_DoubleToInt`(`Lib_FMod`(I, 10.0)); store
     digit d at position n; n = n + 1; I = (I − d as double) / 10.0; stop
     when I compares below 1.0. Reverse digits 0 to n − 1.
  4. E = n.
  5. If n is 0:
     - style `f`: store digit 0 at position 0; n = 1 (E stays 0).
     - other styles: if the value does not compare equal to 0.0: value =
       value × 10.0; k = 0; while the value compares below 1.0 and k ≥
       −1020: k = k − 1, value = value × 10.0. E = k − 1. Then, whether
       zero or not: if the value compares at least 1.0, add 1 to the
       precision and value = value / 10.0.
  6. Last = the precision (as now). If E ≥ 0: Last = precision + (E if E
     > 0, else 1) for style `f`, or precision + 1 for the other styles.
  7. eps = eps₀ × 10.0. t = value × 10.0.
  8. **[exact]** Repeat: d = `Soft_DoubleToInt`(t) (truncation);
     r = t − (d as double). If n < Last, and eps does not compare greater
     than r, and r does not compare greater than (1.0 − eps): store digit d
     at position n, n = n + 1, t = r × 10.0, eps = eps × 10.0, and repeat.
     Otherwise leave the loop.
  9. If r compares at least 0.5, d = d + 1 (it can become 10, stored as
     the character `:`). Store digit d at position n; n = n + 1. Then
     store `0` at positions n up to Last (while n ≤ Last).
  10. Call `Lib_RoundDigits` on the digit area with length Last + 1. If it
      returns 0: set position 0 to `1`, End = Last + 1, E = E + 1.
      Otherwise End = Last.
  11. If the precision argument as passed (before step 5) is 0: End =
      End − 1. Otherwise insert the point: its position is 1, except for
      style `f` when E > 0, where it is E. Move the characters from that
      position to End − 1 up by one, and store `.` at the position. (End
      is now the position of the last character kept.)
  12. If strip is non-zero: while End is not 0 and the character at End is
      `0`, decrease End. Then if the character at End is `.`, decrease End
      once more.
  13. Style `f`: store NUL at End + 1. Other styles: store the style letter
      at End + 1, then the exponent sign and digits: if E ≥ 0, store `+`,
      and if E is not 0 subtract 1 from it, then store `0` if E < 10. If
      E < 0, store `-`, store `0` if E ≥ −9, and negate E. Finally write E
      with `Lib_IntToString` (base 10), which ends the text with NUL.
  14. Return the buffer start.
- **Examples:** `%.0f` of 2.5 gives `3`; `%.1e` of 9.96 gives `1.00e+01`;
  `%e` of 0.0 gives `0.000000e+00`; `%.6f` of 0.009999999999999945 gives
  `0.00:000`.
- **Quirks:** step 9 can store `:` in the middle of the text when the loop
  of step 8 ended early with d = 9 **[quirk Q-019]**. When rounding carries
  into a new first digit in the exponent style, one extra mantissa digit is
  kept (`1.00e+01` instead of `1.0e+01`) **[quirk Q-023]**. Step 3 keeps only
  the lowest 163 integer digits of values ≥ 10¹⁶³, and long results
  (more than 163 characters, for example `%.200f`) run past the 164-byte
  buffer into the full formatter's staging buffer that follows it
  **[quirk Q-020]**.

### Lib_RoundDigits (digits, length) -> ok

Original: func_089C4EC8

- **Description:** rounds a digit string on its last digit: drops it, and
  carries 1 into the rest if it was 5 or more.
- **Inputs:** digits (text of digit characters); length (s32).
- **Output:** s32. 1 normally; 0 when the carry ran out of the first digit.
- **Reads / changes:** the digits.
- **Behaviour:**
  1. If length ≤ 0, or the last digit (position length − 1, signed byte)
     is below `5`, return 1.
  2. i = length − 1. Repeat: set position i to `0`; i = i − 1; c = the
     character at i; stop if i ≤ 0 or c is not `9`.
  3. If c is `9`, return 0 (position 0 is left as `9`; the caller replaces
     it). Otherwise store c + 1 at position i and return 1.
- **Note:** with length 1, step 2 reads and may write the byte before the
  digits. `Lib_FloatToText` always passes at least 2.

### Lib_IntToString (value, out, base) -> out

Original: func_089C4F98

- **Description:** writes a number as text in a base from 2 to 36 (digits
  `0`–`9`, `a`–`z`).
- **Inputs:** value (s32); out (destination); base (u32).
- **Output:** out.
- **Reads / changes:** the destination.
- **Behaviour:**
  1. Note whether the value is negative. If it is and the base is 10, use
     its negation; otherwise use its bit pattern as it is. Treat the result
     as unsigned 32 bits.
  2. Store digits least significant first: the remainder of an unsigned
     division by the base picks the digit, the quotient continues, until
     the quotient is 0 (at least one digit).
  3. If the value was negative (in any base), append `-`. Append NUL.
  4. Reverse the text with `Lib_StrReverse` and return `out`.
- **Quirks:** a negative value in a base other than 10 gives `-` followed
  by the digits of its unsigned bit pattern **[quirk Q-025]**.

### Lib_StrReverse (text) -> text

Original: func_089C4F2C

- **Description:** reverses a NUL-terminated text in place.
- **Inputs:** text. **Output:** the same pointer.
- **Behaviour:** count the characters before the NUL, then swap the first
  with the last, the second with the second last, and so on while the
  front index is below the back index.

### Lib_GroupThousands (dest, first, end, lengthOut) -> text

Original: func_089C6DCC

- **Description:** inserts `,` every three digits into the integer part of
  a number's text.
- **Inputs:** dest (destination); first (start of the text); end (the
  position just after the text; the byte there is read); lengthOut
  (pointer to s32).
- **Output:** dest; or `first` unchanged when the text has an exponent; or
  none when any pointer is none.
- **Reads / changes:** the destination; `lengthOut`.
- **Behaviour:**
  1. If dest, first or end is none, return none.
  2. Scan from `first` up to and including `end` with a state starting at
     "integer": stop before a position past `end` or once the state is
     "exponent". `e` or `E` sets "exponent". `.` while in "integer" records
     the point position and sets "fraction". If no point is found the
     point position is `end`.
  3. If the state is "exponent", return `first` (`lengthOut` untouched).
  4. Build the result from right to left in a scratch area of
     (end − first + 10) bytes, starting at its last byte, with a group
     counter at 0 and a comma count at 0. For each position q from `end`
     down to first + 1: place the character at q. If q is not beyond the
     point position: when the counter is a non-zero multiple of 3, place
     `,` to its left and add 1 to the comma count; add 1 to the counter.
     Then place the character at `first` (no test).
  5. Copy (end − first + comma count) bytes, starting at the leftmost
     placed character, to `dest` (so the byte from `end` is left out).
     Store that number in `lengthOut` and return `dest`.
- **Examples:** `1234` gives `1,234`; `1234567.25` gives `1,234,567.25`.
- **Note:** with more than 9 commas (over 30 integer digits) the placing
  runs below the scratch area **[quirk Q-020]**. If `first` is not before
  `end`, nothing is copied and the length is end − first.

### Lib_LocaleInfoOf (state) -> record

Original: func_089C9240

- **Description:** C `_localeconv_r`: returns the locale information record.
- **Inputs:** state (ignored). **Output:** pointer to the static locale
  information record.

### Lib_LocaleInfo () -> record

Original: func_089C924C

- **Description:** C `localeconv`: calls `Lib_LocaleInfoOf` with the global
  library state record and returns its result.

### Lib_MultiByteToWide (state, wideOut, bytes, maxLength, shiftState) -> length

Original: func_089CA4AC

- **Description:** C `_mbtowc_r`: decodes one character according to the
  library state's character set name. With the shipped name `"C"` it
  decodes one byte.
- **Inputs:** state (library state record); wideOut (pointer to u16, or
  none); bytes (text, or none); maxLength (u32); shiftState (pointer to
  s32, used by the JIS set).
- **Output:** s32. Bytes used (1 or 2); 0 for the NUL character or for no
  text; −1 for an invalid or incomplete sequence. With no text and the JIS
  set: 1.
- **Reads / changes:** the character set name; `*wideOut`; `*shiftState`.
- **Behaviour:**
  1. If wideOut is none, use a private scratch value instead.
  2. If bytes is given and maxLength is 0, return −1.
  3. If the character set name is none, or shorter than 2 characters, or
     not one of the three below, decode as "C": with no text return 0;
     otherwise store the first byte (zero-extended) in `*wideOut` and
     return 1 if it is not 0, else 0.
  4. `"C-SJIS"`: with no text return 0. A first byte 0x81–0x9F or
     0xE0–0xEF starts a pair: if maxLength < 2 return −1; a second byte
     0x40–0x7E or 0x80–0xFC gives first × 256 + second and 2, any other
     second byte −1. Any other first byte: as "C".
  5. `"C-EUCJP"`: with no text return 0. A first byte 0xA1–0xFE starts a
     pair: if maxLength < 2 return −1; a second byte 0xA1–0xFE gives
     first × 256 + second and 2, otherwise −1. Other first bytes: as "C".
  6. `"C-JIS"`: with no text set `*shiftState` to 0 and return 1.
     Otherwise run the ISO-2022-JP escape-sequence state machine of the
     newlib C library (character classes: ESC, `$`, `(`, `@`, `B`, `J`,
     NUL, printable 0x21–0x7E, others; two static tables of states and
     actions), at most maxLength bytes.
- **Note:** only step 3 runs in the shipped game, as long as nothing
  changes the character set name (open question). The engine may implement
  only the "C" behaviour if that is confirmed.

### Lib_MemFindByte (memory, value, count) -> position

Original: func_089CAAC0

- **Description:** C `memchr`.
- **Inputs:** memory; value (s32, only its low 8 bits are used); count
  (u32).
- **Output:** pointer to the first byte equal to the low 8 bits of
  `value` within the first `count` bytes, or none (also when count is 0).

### Lib_MemCopy (dest, source, count) -> dest

Original: func_089C4A8C

- **Description:** C `memcpy`: copies `count` (u32) bytes one at a time
  from the first byte upwards, and returns `dest`. Count 0 copies nothing.
  Overlapping areas behave as a forward byte copy.

### Lib_StrCompare (a, b) -> difference

Original: func_089C4C14

- **Description:** C `strcmp`.
- **Output:** s32: 0 if equal; otherwise the first differing bytes of `a`
  and `b`, both taken as unsigned (0–255), subtracted (a − b). When `a`
  ends first the result is 0 − (b's byte).

### Lib_StrCopy (dest, source) -> dest

Original: func_089C4C48

- **Description:** C `strcpy`: copies bytes up to and including the NUL,
  returns `dest`.

### Lib_StrLength (text) -> length

Original: func_089C4C8C

- **Description:** C `strlen`: the number of bytes before the first NUL
  (u32).

### Lib_Floor (x) -> double

Original: func_089C926C

- **Description:** C `floor` for doubles, the fdlibm 5.3 `s_floor`
  algorithm using the soft-float add and compare. The result is the exact
  largest integer not above x; −0.0, infinities and NaN come back
  unchanged (NaN and infinity as x + x). Any exact `floor` is equivalent.

### Lib_FMod (x, y) -> double

Original: func_089C94C4

- **Description:** C `fmod`, the fdlibm 5.3 `e_fmod` algorithm (integer
  bit manipulation). The result is exact: x − n·y with n = trunc(x / y),
  sign of x. y = 0, x infinite or either NaN give NaN (as (x·y)/(x·y)).
  Any exact `fmod` is equivalent.

### Lib_Log (x) -> double

Original: func_089C9930

- **Description:** C `log` (natural logarithm), the fdlibm 5.3 `e_log`
  algorithm with its constants (ln2 split into 6.93147180369123816490e-01
  and 1.90821492927058770002e-10, the polynomial Lg1–Lg7, 2⁵⁴ scaling of
  subnormals), every double operation done by the `Soft_*` routines in the
  fdlibm order. Results must match fdlibm bit for bit (not a host `log`,
  whose last bit can differ). log(±0) = −∞, log(x < 0) = NaN,
  log(+∞) = +∞, NaN stays NaN.

### Lib_Log10 (x) -> double

Original: func_089CA1F4

- **Description:** C `log10`, the fdlibm 5.3 `e_log10` algorithm: for
  x = 2ⁿ · m, the result is (n · log10_2lo + ivln10 · `Lib_Log`(m')) +
  n · log10_2hi, with fdlibm's constants and rounding of n toward zero for
  negative exponents exactly as fdlibm does. log10(±0) = −∞ (−2⁵⁴ / 0),
  log10(x < 0) = NaN, infinities and NaN give x + x. Must match fdlibm bit
  for bit.

### Soft_Unpack (double, record) -> nothing

Original: func_089CBBB8

- **Description:** splits a double into the unpacked record. Exponent 0
  with fraction 0: class zero. Exponent 0 otherwise (subnormal): class
  number, the fraction shifted left 8 and then normalised until bit 60 is
  set, the exponent starting at −1022 and decreasing by 1 per shift.
  Exponent 0x7FF: fraction 0 gives infinity; otherwise quiet NaN when the
  top fraction bit is set, else signalling NaN (fraction shifted left 8).
  Otherwise class number, exponent − 1023, fraction shifted left 8 with bit
  60 set. The sign is always copied.

### Soft_Pack (record) -> double

Original: func_089CB918

- **Description:** builds a double from the unpacked record, rounding the
  8 guard bits to nearest, ties to even, and producing subnormals,
  infinities (exponent overflow), zeros and NaNs (NaN keeps a fraction with
  the quiet bit set) as the GCC "fp-bit" software floating-point library
  does.

### Soft_AddParts (a, b, scratch) -> record

Original: func_089CAB60

- **Description:** the addition core of the software double library: adds
  two unpacked numbers (aligning exponents with a sticky low bit) and
  returns the unpacked sum (one of the inputs, or the scratch record).
  Infinity plus infinity of opposite sign gives a NaN; zero plus zero is
  −0 only when both are −0.

### Soft_Add (a, b) -> double

Original: func_089CAEA8

- **Description:** a + b in IEEE double, round to nearest even: unpack
  both, `Soft_AddParts`, `Soft_Pack`.

### Soft_Sub (a, b) -> double

Original: func_089CAF10

- **Description:** a − b: as `Soft_Add` after flipping b's sign.

### Soft_Mul (a, b) -> double

Original: func_089CAF84

- **Description:** a × b in IEEE double, round to nearest even (NaN
  operands give NaN; zero times infinity gives NaN).

### Soft_Div (a, b) -> double

Original: func_089CB2FC

- **Description:** a ÷ b in IEEE double, round to nearest even (x / 0 gives
  a signed infinity, 0 / 0 and ∞ / ∞ a NaN).

### Soft_Compare (a, b) -> order

Original: func_089CB520

- **Description:** compares two doubles. Returns s32 −1 if a < b, 0 if
  equal (+0 equals −0), 1 if a > b, and 1 if either is a NaN.
  Implemented as unpack both and `Soft_CompareParts`.

### Soft_CompareParts (a, b) -> order

Original: func_089CBCD4

- **Description:** the comparison core on unpacked records: either NaN
  gives 1; both infinite gives b.sign − a.sign; otherwise the IEEE order as
  −1/0/1 (infinity and zero handled by sign, then sign, exponent and
  significand).

### Soft_IntToDouble (value) -> double

Original: func_089CB57C

- **Description:** converts an s32 exactly to a double (−2147483648
  returns the stored constant −2147483648.0).

### Soft_DoubleToInt (x) -> s32

Original: func_089CB658

- **Description:** converts a double to s32, truncating toward zero. Zero,
  NaN and |x| < 1 give 0. Infinity, and any value whose exponent is 31 or
  more, saturate: 2147483647 when positive, −2147483648 when negative.

### Soft_Negate (x) -> double

Original: func_089CB72C

- **Description:** −x: unpack, flip the sign, pack.

**Software doubles in the PC engine.**

The `Soft_*` routines are the GCC "fp-bit" library; for finite normal
results they give exactly the IEEE-754 double result with round to nearest
even. The engine uses native `double` arithmetic under the fidelity rules
(no fused multiply-add, no extended precision). Subnormal results and NaN
bit patterns are to verify.

## Quirks

- **Q-006, loose-file sizes are rounded up.** `File_Load` reports the
  size of the buffer (the file size rounded up to a multiple of 2048), not
  the file's size. So `Bundle_Open` without an archive sets `bundleSize`
  to the rounded size, while through the archive it gets the exact size.
- **Q-007, failed file operations are retried for ever.**
  `File_HandleError` always returns 1, so a file that cannot be opened (for
  example a missing one), read, positioned or closed is retried every
  millisecond without end: the game hangs instead of reporting the error.
  `File_Open` never returns −1. With the disc out, the retry instead waits
  for it to come back.
- **Q-008, polling forgets errors.** `File_WaitAll` in poll mode overwrites
  an error returned by the poll with 0 unless the operation's result value
  is negative, and when no operation was pending it tests a result value
  left over from an earlier slot (or never set). The game does not poll
  from the functions on this page.
- **Q-009, archive hash probing.** After a collision `Archive_FindEntry`
  moves to bucket `(bucket × (hash / bucketCount)) mod bucketCount`. This
  sequence can repeat a bucket (it stays on bucket 0 for ever once there)
  and gives up after `bucketCount` + 1 probes, so a name placed in the
  table by a different probing rule could be missed. The archive loader
  (outside this page) must place names with the same rule.
- **Q-010, memory-file names match by suffix.** `MemFiles_Load` matches
  any stored name that ends with the name asked for (only the name asked
  for is upper-cased). The table is never set up in the game, so this has
  no effect there.
- **Q-011, stale "first free" hint.** When `Heap_AllocFromEnd` takes the
  whole of the lowest free block (remainder 0x40 bytes or less),
  `firstFree` keeps pointing at that block although it is now in use. Later
  searches from the start begin there and step over it; no allocation
  result changes. The hint is right again once that block or a lower one
  is freed.
- **Q-012, allocations from the end waste one alignment unit.**
  `Heap_AllocFromEnd` places the memory one alignment unit lower than it
  could, except when (end of block − size) modulo the alignment is
  alignment − 1. The gap stays inside the block, so the block is bigger
  than asked and less memory remains free.
- **Q-013, the largest block's size includes its padding.**
  `Heap_AllocLargest` reports the whole block size although the returned
  address can be up to alignment − 1 bytes past the block's start. A
  caller filling the reported size (as `Bundle_Open` lets
  `Gzip_Decompress` do) can write that many bytes past the block, into the
  next block's memory.
- **Q-014, gzip extra field misparsed.** `Gzip_GetInfo` skips the FEXTRA
  data but not its 2-byte length field, so a gzip file with FEXTRA is read
  from the wrong place. None of the shipped bundles has FEXTRA.
- **Q-015, gzip CRC not checked.** `Gzip_Decompress` checks only the
  stored length; data with a wrong CRC-32 is accepted.
- **Q-016, inflate rejects runs that cross into the distance lengths.** A
  code-length repeat that runs from the literal/length lengths into the
  distance lengths is valid DEFLATE but is an error here. zlib never
  writes such runs, so the shipped bundles are not affected.
- **Q-017, a failed decompression can leak the compressed file.** If
  `Bundle_Open` cannot allocate the temporary copy, it returns 0 without
  freeing the loaded compressed data.
- **Q-018 (`Lib_VPrintfStream`).** `%lf`, `%hf`, `%qe`… are not recognised as
  floating point. Unless another conversion in the same format is, the
  integer formatter prints the letter (`f`) and does not consume the double,
  shifting later arguments.
- **Q-019 (`Lib_FloatToText`).** A `:` character can appear in float output,
  e.g. `%.6f` of 0.009999999999999945 prints `0.00:000`.
- **Q-020 (`Lib_FloatToText`, `Lib_GroupThousands`).** Values ≥ 10¹⁶³ lose
  their leading integer digits; results longer than 163 characters overrun
  the 164-byte buffer into the staging buffer that follows; grouping more
  than 30 integer digits writes below its scratch area. (Debug output only;
  the engine should cap instead of corrupting memory.)
- **Q-021 (both formatters).** `ll`/`q` read a single 32-bit word.
- **Q-022 (`Lib_FormatFull`).** Non-standard `%g` (precision = decimal places,
  style chosen from the unfloored log10) and `#` forcing precision 0 to 1.
- **Q-023 (`Lib_FloatToText`).** A rounding carry in the exponent style keeps
  one extra mantissa digit (`%.1e` of 9.96 gives `1.00e+01`). Float
  rounding is half-up on the decimal digits (`%.0f` of 2.5 gives `3`).
- **Q-024 (both formatters).** String streams stop formatting once full; the
  count returned is not the would-be length.
- **Q-025 (`Lib_IntToString`).** Negative values in non-decimal bases print
  `-` plus the unsigned digits (not reachable from the formatters).

## Open questions

- `Lib_StrCaseCmp`: for bytes 0x80–0xFF the original's first pass looks
  up a byte before the character class table (other library data that
  changes at run time). Paths are ASCII, so this was never seen to
  matter; the engine treats those bytes as not upper case.
- `Heap_Free` reads `firstFree`'s start without checking for none. With
  no free block anywhere (heap completely full) the original would read
  near address 0. Not seen to happen; to verify what the PSP does.
- `Inflate`: the exact test for invalid code-length sets (whether
  incomplete sets are accepted, as for a single distance code) was not
  worked out; all shipped bundles decompress, so only modified data could
  tell the difference.
- `File_Init`, `Heap_Init` and the device-select function are on
  [system.md](system.md), the UMD event handler on [platform.md](platform.md).
  The archive loader is not specified yet.
- Which slot the archive's `ALL.PAK` uses and whether `Data\StaticData.stf`
  is read from `ALL.PAK` or loose: depends on the archive loader (to check
  on the running game).
- Which other callers use `Lib_VPrintfStream`, the formatters or the string
  stream mode (an `sprintf`)? If any builds text the player sees, quirks
  Q-018–Q-024 apply to the game itself, not only to debug output.
- Does anything change the library state's character set name from `"C"`?
  If not, `Lib_MultiByteToWide` only needs its "C" branch (the JIS state
  tables were not transcribed).
- `Soft_Pack` subnormal rounding and NaN bit patterns: assumed IEEE, to
  verify on the original.

## Derived from

The functions named on each entry, plus: the gzip header bytes of all 79
`.stf` files (all `1F 8B 08 08`, so no FEXTRA); the strings and constant
tables in the executable (messages, device prefixes, the character class
table, the fdlibm constants); and a Python model of `Lib_FloatToText`
checked against its steps. The archive loader and heap set-up were read
only to name the fields this page uses.
