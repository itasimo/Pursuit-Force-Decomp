# Config trees, glows and font faces

Three small subsystems that sit next to each other in the original:

- **Config trees** (`Ini_…`, `IniGroup_…`, `IniPair_…`, `IniText_…`): the
  tree of named groups holding `key = value` text pairs that
  `Table_Load` ([startup.md](startup.md)) returns. A compiled `.inp` file
  ([../formats/inp.md](../formats/inp.md)) is used in place after its
  offsets are turned into addresses; a text `.ini` file is parsed into a
  newly allocated tree. No `.ini` file ships with the game (all 15 tables
  are `.inp`), so the text parser only runs on loose files a developer
  adds.
- **Glows** (`Glow_…`, `GlowGroup_…`, `GlowSet_…`, `GlowBuckets_…`): light
  halos placed in the world, gathered in groups that fade in, stay on,
  fade out and stay off, optionally attached to nodes of a model, and
  sorted into "chunk" lists for drawing.
- **Font faces** (`FontFace_…`): accessors and set-up for one face of a
  bitmap font ([../formats/fonts.md](../formats/fonts.md)): glyph lookup,
  kerning, and the materials of the atlas pages.

One entry per original function; *when* the game calls them belongs to the
pages of their callers.

## Data

All integers little-endian; "none" is the pointer value 0.

### Config table (8 bytes)

The object `Table_Load` returns. For a compiled `.inp` file the table *is*
the loaded file (its 8-byte header).

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u8 | 1: compiled file used in place (the tree lives inside the file); 0: tree built by the text parser (each node is its own heap block) |
| 0x04 | ptr | the root group, or none |

### Group node (0x14 bytes) and pair node (0x0C bytes)

The layouts of [../formats/inp.md](../formats/inp.md), with addresses in
place of file offsets:

| Group offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | parent group, or none |
| 0x04 | ptr | next sibling group |
| 0x08 | ptr | name (NUL-terminated) |
| 0x0C | ptr | first child group |
| 0x10 | ptr | first pair |

| Pair offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | next pair in the same group |
| 0x04 | ptr | key text |
| 0x08 | ptr | value text |

### Text `.ini` syntax (as the parser reads it)

- A **separator** is one of six bytes: space (0x20), `,` (0x2C), tab
  (0x09), line feed (0x0A), carriage return (0x0D) and `=` (0x3D). The
  NUL byte is **not** a separator.
- `[Name]` opens a group; `[\…]` (a `[` directly followed by a backslash)
  closes the group most recently opened. The rest of a line after either
  is ignored.
- `#` starts a comment that runs to the end of the line, but only where
  the parser is skipping blank space between items (at the start of an
  item, after leading separators), and before the first `[`.
- Any other line is a pair: the key is the first run of non-separator
  bytes, then separators are skipped, and the value is everything up to
  the next line feed or carriage return (it may contain spaces, commas,
  `=` and `#`; trailing spaces are kept).
- The whole text must end with the `[\…]` that closes the outermost
  group: there are no end-of-text checks (**[quirk Q-1800]**).

The parser keeps a **cursor**: a variable holding the address of the next
byte to read. Functions that take "the cursor" read and advance it.

### Glow record (0x48 bytes, in the glow chunk)

The glow data handed to `GlowSet_Load` is a chunk read through the packed
reader of [meshes.md](meshes.md) (`Reader_Open?`). The chunk's first u32
is the record count; record `i` starts at chunk + 0x10 + `i` × 0x48
(`Reader_Record?(reader, i)`).

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32[3] | position (x, y, z) |
| 0x10 | f32[3] | direction (x, y, z) |
| 0x20 | u32 | colour (group records) |
| 0x24 | f32 | radius (size) |
| 0x28 | u32 | kind; the glow keeps the low 16 bits |
| 0x2C | u32 | id of the model node the glow follows |
| 0x30 | u32 | for a glow record (type 2): the index of the record of its group. For a group record: the group's id. |
| 0x34 | u32 | type: 2 = glow element; anything else = a group, whose low byte is the group's mode |
| 0x38 | f32 | group: fade-in time (phase 0) |
| 0x3C | f32 | group: fade-out time (phase 2) |
| 0x40 | f32 | group: on time (phase 1) |
| 0x44 | f32 | group: off time (phase 3) |

Other bytes are not read on this page.

### Glow (0x30 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | link to the next glow in a draw-grid cell (written by `Grid_AddGlow?`) |
| 0x04 | ptr | method table (the glow class, below) |
| 0x08 | ptr | the glow's group |
| 0x0C | ptr | the model node the glow follows, or none. The node's 4×4 matrix (row-major, row vectors) is at node + 0x40; its id is the u32 at node + 0x8C, low 10 bits. |
| 0x10 | f32[3] | position (in the node's space when there is a node) |
| 0x1C | f32 | radius |
| 0x20 | f32[3] | direction |
| 0x2C | u16 | kind |
| 0x2E | u8 | visible: drawn only when non-zero |
| 0x2F | s8 | chunk list the glow is in, −1 = none |

**Glow class method table.** Each slot is 8 bytes: an s16 adjustment
added to the glow's address before the call, two unused bytes, then the
function. The callers on this page use slot 1 (`Glow_Draw`, byte offset 8)
and slot 3 (`Glow_AddToGrid`, byte offset 0x18). Slot 0 is empty and slot
2 holds `Empty_291` ([trivial.md](trivial.md)); all adjustments are 0. A
glow's method table is set when the glow array is created
(`Glow_Construct?`) and again by `GlowGroup_Relocate`.

### Glow group (0x30 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | id (the group record's u32 at 0x30) |
| 0x04 | f32 | level: the fade timer of the current phase, counts down from 1.0 |
| 0x08 | ptr | the glow array (`count` glows of 0x30 bytes, consecutive) |
| 0x0C | u32 | count of glows |
| 0x10 | — | not used on this page |
| 0x14 | u8 | mode: 1 = cycle through the four phases for as long as the group is switched on; other values = fade in, stay on until switched off, fade out, stay off |
| 0x15 | u8 | phase: 0 fade in, 1 on, 2 fade out, 3 off |
| 0x16 | u8 | switched on |
| 0x17 | u8 | animating (`GlowGroup_Update` does nothing while 0) |
| 0x18 | u32 | colour |
| 0x1C | u32 | intensity, 0–255 |
| 0x20 | f32[4] | rate of each phase (1 ÷ its time), indexed by phase |

### Glow set (0x10 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | count of groups |
| 0x04 | ptr | array of `count` group pointers |
| 0x08 | u8 | loaded (1 after `GlowSet_Load`) |
| 0x09 | u8 | sorted into chunk lists (`GlowBuckets_Build`) |
| 0x0C | ptr | the model whose nodes the glows follow, or none. Its u32 at 0x0C is its node table: a u32 count followed by a pointer to an array of node pointers (searched by `FrameList_FindById`). |

### Chunk lists (globals)

One shared set of lists, used for one glow set at a time:

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| chunkEntries | ptr | 0 | array of `totalGlows` entries of 8 bytes: u32 next entry, u32 glow |
| chunkHeads | ptr | 0 | array of `chunkCount` u32: the first entry of each chunk's list, or none |
| chunkEntriesUsed | u32 | 0 | entries handed out so far |
| totalGlows | u32 | 0 | glows in the set when the lists were built |
| chunkCount | u32 | 0 | number of chunk lists |
| chunksReady | u8 | 0 | lists exist |

Read from other pages: `frameTime` (f32, [states.md](states.md)) and
`ambientAlpha` (u8, [meshes.md](meshes.md)).

### Font face (0x54 bytes)

One face of a loaded font file; see [../formats/fonts.md](../formats/fonts.md)
(the face starts 0x34 bytes before the "font info block"; its first bytes
hold the face name).

| Offset | Type | Meaning |
|--------|------|---------|
| 0x20 | u32 | cleared by `FontFace_Release`; not otherwise used here |
| 0x34 | u32 | number of character codes (0x100 or 0x10000) |
| 0x38 | ptr | glyph records (0x18 bytes each) |
| 0x3C | ptr | kerning table (4-byte entries), or none |
| 0x40 | ptr[4] | material of each atlas page, or none (0 in the file) |
| 0x50 | ptr | character map: one s16 glyph index per code, negative = no glyph |

Glyph record fields used here: u16 at 0x10, the number of kerning entries
of this glyph, and u16 at 0x12, the index of its first kerning entry (the
format page calls them `a` and `b`). A kerning entry is: u8 the following
character code, s8 the adjustment, 2 bytes not read here.

## Functions

### IniPair_Destroy (pair, flags)

Original: func_08990B94

- **Description:** frees a pair, its texts and every pair after it in its
  list (text-parsed trees only).
- **Inputs:** `pair`, pair node or none; `flags`, u32 (bit 0: also free
  the node itself).
- **Output:** none.
- **Reads / changes:** the pair's key and value fields (cleared by
  `Heap_Free` when they are heap blocks), the heap.
- **Behaviour:**
  1. If `pair` is none, return.
  2. `Heap_Free(address of the pair's key field)`, then the same for the
     value field.
  3. If the pair's next is not none, `IniPair_Destroy(next, 3)`.
  4. If `flags` bit 0 is set, free the pair node with `Heap_Free` through
     a local copy of its address (so no field is cleared).

### IniPair_GetVec3 (pair, out)

Original: func_08990C00

- **Description:** reads three numbers from a pair's value text, for
  example `1.0, 2.5, 0`.
- **Inputs:** `pair`; `out`, address of three f32.
- **Output:** none (writes `out`).
- **Reads / changes:** reads the value text; writes `out[0..2]`.
- **Behaviour:** keep a position `p` = 0 in the value text for the whole
  call, and a 256-byte local buffer. For `k` = 0, 1, 2:
  1. Copy bytes from position `p` into the buffer, advancing `p`, while
     the byte is not NUL and not a separator (`IniText_IsSeparator`).
     There is no length limit (**[quirk Q-1801]**).
  2. Then advance `p` while the byte is not NUL and is a separator.
  3. Terminate the buffer with NUL after the copied bytes and set
     `out[k]` = `Lib_StrToFloat(buffer)`. If the text ran out, the buffer
     is empty and `Lib_StrToFloat` decides the value.

### IniPair_GetVec4 (pair, out)

Original: func_08990CFC

- **Description:** as `IniPair_GetVec3`, but reads four numbers into
  `out[0..3]`.
- **Behaviour:** exactly the steps of `IniPair_GetVec3` with `k` = 0 to 3.

### IniPair_Relocate (pair, delta)

Original: func_08990DF8

- **Description:** turns the offsets of a pair list into addresses by
  adding `delta` (u32, wrap-around) to its pointers.
- **Inputs:** `pair`, pair node; `delta`, u32.
- **Output:** none.
- **Behaviour:**
  1. If the pair's next is not 0: add `delta` to it and call
     `IniPair_Relocate(new next, delta)`.
  2. Add `delta` to the key field and to the value field, **even when
     they are 0** (**[quirk Q-1804]**).

### IniGroup_AddChild (group, child)

Original: func_08990E54

- **Description:** appends a group at the end of another group's child
  list.
- **Inputs:** `group`; `child`, a group node or none.
- **Behaviour:**
  1. If the group has no first child, set its first child to `child`.
  2. Otherwise follow the next-sibling links from the first child to the
     last group in the list and set that group's next sibling to `child`.
     (Appending none changes nothing.)

### IniGroup_AddPair (group, pair)

Original: func_08990E9C

- **Description:** appends a pair at the end of a group's pair list.
- **Behaviour:** as `IniGroup_AddChild`, using the group's first pair
  (0x10) and the pairs' next links (0x00).

### IniGroup_Parse (group, parent, cursor) -> group

Original: func_08990EE4

- **Description:** parses one group of `.ini` text, with all its pairs
  and nested groups, into `group`.
- **Inputs:** `group`, an uninitialised 0x14-byte node; `parent`, its
  parent group or none; `cursor`, address of the cursor (see "Text
  `.ini` syntax").
- **Output:** `group`.
- **Reads / changes:** the text; the cursor; allocates nodes and texts
  with `Mem_AllocFromEnd` ([system.md](system.md)).
- **Behaviour:**
  1. Set the group's parent to `parent` and its next sibling, first child
     and first pair to none.
  2. `IniText_SkipToSection(cursor)`, then read the group's name into a
     256-byte local buffer with `IniText_ReadSectionName(cursor, buffer)`
     (which gives its length `n`).
  3. Set the group's name to `Mem_AllocFromEnd(n + 1)` and copy the
     buffer into it with `Lib_StrCopy` (neither checked).
  4. Repeat until finished:
     1. `IniText_SkipToLineEnd(cursor)`, then `IniText_SkipBlank(cursor)`.
     2. If `IniText_IsSectionStart(current byte)` is non-zero: `child` =
        `Mem_AllocFromEnd(0x14)`; if it is not 0,
        `IniGroup_Parse(child, group, cursor)`; then
        `IniGroup_AddChild(group, child)` (with 0 if the allocation
        failed: **[quirk Q-1803]**).
     3. Otherwise, if `IniText_IsSectionEnd(current byte)` is non-zero,
        finish. The cursor stays on the `[`.
     4. Otherwise read a pair: `IniText_ReadKey(cursor, key buffer)` then
        `IniText_ReadValue(cursor, value buffer)` (two more 256-byte local
        buffers); `pair` = `Mem_AllocFromEnd(0x0C)`; if it is not 0,
        `IniPair_Init(pair, key buffer, value buffer)` (outside this
        page: sets next to none and copies both texts into new blocks);
        then `IniGroup_AddPair(group, pair)` (0 if the allocation failed).
  5. Return `group`.

### IniGroup_Destroy (group, flags)

Original: func_08991058

- **Description:** frees a text-parsed group, its siblings after it, all
  its descendants and pairs.
- **Inputs:** `group` or none; `flags` (bit 0: free the node itself).
- **Behaviour:** **[exact]** order:
  1. If `group` is none, return.
  2. `Heap_Free(address of the group's name field)`.
  3. If the next sibling is not none, `IniGroup_Destroy(next, 3)`.
  4. If the first child is not none, `IniGroup_Destroy(child, 3)`.
  5. If the first pair is not none, `IniPair_Destroy(pair, 3)`.
  6. If `flags` bit 0 is set, free the node through a local copy of its
     address.

### IniGroup_FindChild (group, name) -> child

Original: func_089910E4

- **Description:** finds a direct child group by name, ignoring case.
- **Output:** the first child (in list order) whose name gives 0 in
  `Lib_StrCaseCmp(child name, name)`, or 0.
- **Behaviour:**
  1. Walk the child list from the first child through next-sibling links;
     return the first match; return 0 at the end of the list.

### IniGroup_CountKey (group, key) -> count

Original: func_08991140

- **Description:** counts the pairs of a group with a given key (keys may
  repeat, such as `Route` in `Race.inp`).
- **Output:** s32, the number of pairs for which `Lib_StrCompare(key,
  pair key)` is 0. The comparison is case-sensitive, unlike the group
  searches (**[quirk Q-1805]**).
- **Behaviour:**
  1. Walk the pair list from the first pair; count the matches; return
     the count.

### IniGroup_Relocate (group, delta)

Original: func_089911A4

- **Description:** turns the offsets of a compiled tree into addresses by
  adding `delta`, for a group, its later siblings, its descendants and
  their pairs.
- **Inputs:** `group`; `delta`, u32 (wrap-around addition).
- **Behaviour:** in this order:
  1. If the parent field is not 0, add `delta` to it (the parent is not
     visited).
  2. If the next-sibling field is not 0, add `delta` to it and call
     `IniGroup_Relocate(new next, delta)`.
  3. Add `delta` to the name field, **even when it is 0**
     (**[quirk Q-1804]**).
  4. If the first-child field is not 0, add `delta` and call
     `IniGroup_Relocate(new child, delta)`.
  5. If the first-pair field is not 0, add `delta` and call
     `IniPair_Relocate(new pair, delta)`.

### IniText_SkipToSection (cursor)

Original: func_0899123C

- **Description:** moves the cursor to the first `[` outside a comment.
- **Behaviour:**
  1. While the current byte is not `[`: if it is `#`,
     `IniText_SkipToLineEnd(cursor)` (the cursor is now on the line
     feed); then advance the cursor by one byte.
  2. There is no NUL check: without a `[` the cursor runs past the text
     (**[quirk Q-1800]**).

### IniText_SkipToLineEnd (cursor)

Original: func_089912A8

- **Behaviour:**
  1. Advance the cursor while the current byte is not a line feed (0x0A).
     The cursor stops **on** the line feed. No NUL check
     (**[quirk Q-1800]**).

### IniText_SkipBlank (cursor)

Original: func_089912D8

- **Description:** skips separators and `#` comment lines.
- **Behaviour:**
  1. Repeat: if the current byte is `#`, `IniText_SkipToLineEnd(cursor)`
     and repeat; otherwise, if `IniText_IsSeparator(cursor position)` is
     non-zero, advance one byte and repeat; otherwise stop.
  2. The cursor ends on a byte that is neither a separator nor `#` (a NUL
     stops it). (The original does this by recursion, one call per
     skipped byte; the engine may loop.)

### IniText_IsSectionStart (text) -> flag

Original: func_0899133C

- **Output:** u8: 1 if `text[0]` is `[` and `text[1]` is not `\`; else 0.
  `text[1]` is read only when `text[0]` is `[`.

### IniText_IsSectionEnd (text) -> flag

Original: func_08991368

- **Output:** u8: 1 if `text[0]` is `[` and `text[1]` is `\`; else 0.

### IniText_ReadSectionName (cursor, out) -> length

Original: func_08991394

- **Description:** reads the name between `[` and `]`.
- **Inputs:** the cursor (on the `[`); `out`, a buffer.
- **Output:** s32, the number of bytes copied.
- **Behaviour:**
  1. Advance the cursor by one byte (past the `[`, which is not
     checked).
  2. Copy bytes into `out` and advance while the current byte is not `]`.
     No NUL check and no length limit (**[quirks Q-1800, Q-1801]**).
  3. Write NUL after the copied bytes, advance the cursor past the `]`
     and return the count.

### IniText_ReadKey (cursor, out) -> length

Original: func_089913E8

- **Output:** s32, the number of bytes copied.
- **Behaviour:**
  1. Advance the cursor while `IniText_IsSeparator(cursor position)` is
     non-zero.
  2. Copy bytes into `out` and advance while the current byte is not a
     separator (a NUL is copied like any byte: **[quirk Q-1800]**; no
     length limit: **[quirk Q-1801]**).
  3. Write NUL after the copied bytes; return the count. The cursor is on
     the separator that ended the key.

### IniText_ReadValue (cursor, out) -> length

Original: func_08991488

- **Output:** s32, the number of bytes copied.
- **Behaviour:**
  1. Advance the cursor while the current byte is a separator. Line
     feeds are separators, so a key with nothing after it on its line
     takes the next non-blank line as its value (**[quirk Q-1802]**).
  2. Copy bytes into `out` and advance while the current byte is neither
     0x0A nor 0x0D (no NUL check, no length limit: **[quirks Q-1800,
     Q-1801]**).
  3. Write NUL after the copied bytes; return the count. The cursor is on
     the line end.

### IniText_IsSeparator (text) -> flag

Original: func_08991534

- **Output:** s32: 1 if the byte at `text` is one of the six separators
  (space, `,`, tab, line feed, carriage return, `=`), else 0.

### Ini_Self (table) -> table

Original: func_08991580

- **Behaviour:** returns its argument unchanged.

### Ini_Parse (table, text, size) -> table

Original: func_08991588

- **Description:** builds a config table from `.ini` text.
- **Inputs:** `table`, an 8-byte object; `text`, the loaded file; `size`,
  its size in bytes (**not used**: nothing stops the parser at the end of
  the text, **[quirk Q-1800]**).
- **Output:** `table`.
- **Behaviour:**
  1. Set the table's byte 0x00 to 0 (text-parsed).
  2. `root` = `Mem_AllocFromEnd(0x14)`. If it is not 0, set a local
     cursor to `text` and call `IniGroup_Parse(root, none, address of the
     cursor)`.
  3. Set the table's root to `root` (0 if the allocation failed) and
     return `table`.

### Ini_Free (table, flags)

Original: func_089915F0

- **Description:** frees a config table.
- **Inputs:** `table` or none; `flags` (bit 0: free the table object).
- **Behaviour:**
  1. If `table` is none, return.
  2. If the table's byte 0x00 is 0 and its root is not none,
     `IniGroup_Destroy(root, 3)`. (For a compiled table the tree is part
     of the file and is not walked.)
  3. If `flags` bit 0 is set, free the table through a local copy of its
     address. For a compiled table this frees the whole loaded file.

### Ini_FindGroup (table, name) -> group

Original: func_08991658

- **Description:** searches the whole tree, depth first, for a group with
  the given name, ignoring case.
- **Output:** the group, or 0.
- **Behaviour:**
  1. Start with `g` = the table's root.
  2. While `g` is not none: if `Lib_StrCaseCmp(g's name, name)` is 0,
     return `g`. Otherwise, if `g` has a first child, `r` =
     `Ini_FindGroupFrom(table, first child, name)`; if `r` is not 0,
     return it. Then `g` = `g`'s next sibling.
  3. Return 0.

### Ini_FindGroupFrom (table, start, name) -> group

Original: func_08991708

- **Description:** the recursive part of `Ini_FindGroup`: the same search
  starting at `start` and its later siblings.
- **Behaviour:** as `Ini_FindGroup` steps 2–3 with `g` starting at
  `start` (if `start` is none, return 0). `table` is only passed on.

### Ini_Prepare (file)

Original: func_089917B8

- **Description:** prepares a compiled `.inp` file loaded into memory for
  use in place.
- **Inputs:** `file`, the loaded file (also the table).
- **Output:** none.
- **Behaviour:**
  1. Set byte 0x00 to 1.
  2. Add the file's address to the u32 at 0x04 (the root offset).
  3. `IniGroup_Relocate(root, file's address)`.

### GlowGroup_Init (group, recordIndex, reader, recordCount, model)

Original: func_089917E8

- **Description:** sets up a glow group from its record and creates its
  glows.
- **Inputs:** `group`, an uninitialised 0x30-byte block; `recordIndex`,
  u32, the group's record; `reader`, the glow chunk reader; `recordCount`,
  u32, records in the chunk; `model`, or none.
- **Reads / changes:** the group; allocates the glow array.
- **Behaviour:**
  1. `rec` = `Reader_Record?(reader, recordIndex)`.
  2. Set: id = `rec` u32 0x30; mode = `rec` u32 0x34 (low byte).
  3. **[exact]** Rates, in this order, each a single-precision division:
     rate[0] = 1.0 ÷ `rec` 0x38; rate[2] = 1.0 ÷ `rec` 0x3C; rate[1] =
     1.0 ÷ `rec` 0x40; rate[3] = 1.0 ÷ `rec` 0x44. (A time of 0 gives an
     infinite rate.)
  4. Set colour = `rec` u32 0x20; switched on = 0; animating = 0; level =
     0.0; phase = 3; count = 0. Intensity is **not** set
     (**[quirk Q-1806]**).
  5. For each `i` from 0 while `i` < `recordCount` (unsigned): with `r` =
     `Reader_Record?(reader, i)`, count it (count + 1) if `i` equals
     `recordIndex`, or if `r` type (0x34) is 2 and `r` u32 0x30 equals
     `recordIndex`. The group's own record counts, so every group has
     one more glow than it has glow records (**[quirk Q-1807]**).
  6. Create the glow array: `Rt_ArrayNew?(count, 0x30, Glow_Construct?,
     none, Rt_Alloc16?, none, none)`, the C++ runtime's array creation:
     it allocates count × 0x30 bytes plus a 16-byte runtime header with
     `Heap_Alloc(16, …)`, sets each glow's method table to the glow class,
     and returns the address of the first glow (0 if the allocation
     failed). Store it as the group's glow array.
  7. Again for each `i` < `recordCount`, with the same test as step 5, in
     record order: `Glow_Init(glow k, r, group, model)`, `k` counting the
     glows from 0.

### GlowGroup_Free (group)

Original: func_089919B8

- **Behaviour:**
  1. `Rt_ArrayDelete?(group's glow array, −1, 0x30, none, Rt_FreeBlock?,
     none)`: the runtime's array deletion, which uses the element count
     stored in the array header, calls no destructor, and frees the block
     with `Heap_Free`. The group's field is not cleared.

### GlowGroup_Relocate (group, delta)

Original: func_089919EC

- **Description:** fixes a group copied out of a save image.
- **Behaviour:**
  1. Add `delta` to the glow array field (unconditionally).
  2. For each glow `i` < count (re-read each pass): if the glow's address
     (array + `i` × 0x30) is not 0, set its method table to the glow
     class; then `Glow_Relocate(glow, delta)`.

### GlowGroup_Update (group, model)

Original: func_08991A8C

- **Description:** advances a group's fade by one frame and computes its
  intensity.
- **Inputs:** `group`; `model` (not used).
- **Reads / changes:** `frameTime`; the group's level, phase, switched
  on, animating and intensity.
- **Behaviour:** **[exact]**
  1. If animating is 0, return.
  2. If mode is 1 (cycling):
     1. level = level − rate[phase] × `frameTime` (f32, product first);
        store it.
     2. If level ≤ 0.0: phase = phase + 1; if phase ≥ 4, then (if
        switched on is 0, animating = 0) and phase = 0; finally level =
        1.0. Use the new phase below.
  3. Otherwise, by phase:
     - phase 2: level = level − rate[2] × `frameTime`; store; if level ≤
       0.0: phase = 3, animating = 0, switched on = 0.
     - phase 0: level = level − rate[0] × `frameTime`; store; if level ≤
       0.0: phase = 1.
     - phase 1 or 3: level = 1.0.
  4. Intensity from the (possibly new) phase:
     - phase 3: return; intensity keeps its old value (**[quirk
       Q-1806]**: after a fade-out it stays at the last value computed
       while level was still above 0, usually a small number, not 0).
     - phase 1: `v` = 1.0 × 255.0.
     - phase 0: `v` = (1.0 − level) × 255.0.
     - phase 2: `v` = level × 255.0.
     Intensity = `v` converted to u32 by truncation toward zero (values are
     0–255; the original's conversion handles values ≥ 2³¹ by subtracting
     2³¹ before truncating and adding 0x80000000 back).

### GlowGroup_DrawAll (group)

Original: func_08991C4C

- **Behaviour:**
  1. If phase is 3, return.
  2. For each glow `i` < count (re-read each pass): call the glow's
     method slot 1 (`Glow_Draw`) on the glow (address plus the slot's
     adjustment).

### GlowGroup_SwitchOn (group)

Original: func_08991CD4

- **Behaviour:**
  1. If switched on is 0: switched on = 1, animating = 1, phase = 0,
     level = 1.0. Otherwise nothing.

### GlowGroup_SwitchOff (group)

Original: func_08991D04

- **Description:** starts the fade out from the current brightness.
- **Behaviour:**
  1. If switched on is 0, return.
  2. If phase is 0, level = 1.0 − level (f32); if phase is 1, level =
     1.0; phases 2 and 3 keep the level.
  3. Phase = 2; switched on = 0. Animating is not changed.

### GlowGroup_Reset (group)

Original: func_08991D60

- **Behaviour:**
  1. Switched on = 0; animating = 0; level = 0.0; phase = 3.
  2. For each glow `i` < count: set its visible byte (0x2E) to 1.

### GlowGroup_Size (group) -> bytes

Original: func_08991DB8

- **Output:** u32: count × 0x30 + 0x30 (wrap-around).

### GlowGroup_SavedSize (group) -> bytes

Original: func_08991DD0

- **Behaviour:** returns `GlowGroup_Size(group)`.

### GlowGroup_Save (group, dest, base) -> end

Original: func_08991DEC

- **Description:** writes a group and its glows into a save image.
- **Inputs:** `group`; `dest`, where to write; `base`, the image start.
- **Output:** the address just after what was written.
- **Behaviour:**
  1. Copy the 0x30-byte group to `dest` (`Lib_MemCopy`).
  2. `Reloc_Register?(group, dest − base)` ([meshes.md](meshes.md)).
  3. `p` = `dest` + 0x30. Set the copy's glow array field to `p` −
     `base`.
  4. If the group's glow array is not none: for each glow `i` < count
     (re-read), `p` = `Glow_Save(glow i, p, base)`.
  5. Return `p`.

### GlowSet_Init (set)

Original: func_08991E9C

- **Behaviour:** set count, groups and model to 0, and the two flag
  bytes (0x08, 0x09) to 0.

### GlowSet_Free (set)

Original: func_08991EB4

- **Behaviour:**
  1. For each group `i` < count (re-read each pass): `GlowGroup_Free(
     groups[i])`, then `Heap_Free(address of groups[i])`.
  2. `Heap_Free(address of the set's groups field)`. Count, flags and
     model are not changed.

### GlowSet_ResetAll (set)

Original: func_08991F30

- **Behaviour:** `GlowGroup_Reset(groups[i])` for each `i` < count.

### GlowSet_Load (set, source, model)

Original: func_08991F98

- **Description:** creates the groups and glows of a glow chunk.
- **Inputs:** `set`; `source`, the chunk handed to the packed reader;
  `model`, or none.
- **Behaviour:**
  1. `Reader_Open?(local reader, source)`. `total` = the chunk's first
     u32 (read once). Set the set's count to 0.
  2. For each `i` < `total`: if record `i`'s type is not 2, count + 1.
  3. Groups = `Mem_Alloc(count × 4)` (not checked).
  4. For each `i` < `total` whose record type is not 2, in order (`k`
     counting from 0): `groups[k]` = `Mem_Alloc(0x30)`;
     `GlowGroup_Init(groups[k], i, reader, total, model)`.
  5. Loaded = 1; sorted = 0; model field = `model`.
  6. `Reader_Close?(reader, 0)`.

### GlowSet_Relocate (set, delta, model)

Original: func_089920F0

- **Behaviour:**
  1. Add `delta` to the groups field.
  2. For each `i` < count: add `delta` to `groups[i]`, then
     `GlowGroup_Relocate(groups[i], delta)`.
  3. Sorted = 0; model field = `model`.

### GlowSet_GetGroup (set, index) -> group

Original: func_0899219C

- **Behaviour:** return `groups[index]` (no range check).

### GlowSet_Update (set)

Original: func_089921B0

- **Behaviour:**
  1. If sorted is non-zero: for each group `i` < count,
     `GlowGroup_Update(groups[i], set's model)` only (the glows are drawn
     through the chunk lists instead).
  2. Otherwise for each group: `GlowGroup_Update(groups[i], model)`, then
     `GlowGroup_DrawAll(groups[i])`.

### GlowSet_FindGroup (set, id) -> index

Original: func_08992274

- **Output:** s32: the first `i` whose group id equals `id`, or −1.

### GlowSet_Size (set) -> bytes

Original: func_089922C8

- **Output:** u32: 0x10 + count × 4 + the sum of `GlowGroup_Size` of all
  groups.

### GlowSet_Copy (source, dest, model) -> end

Original: func_08992348

- **Description:** copies a whole set into one contiguous buffer (of
  `GlowSet_Size` bytes), rebinding the glows to `model`.
- **Output:** the address after the copy.
- **Behaviour:**
  1. In `dest`: groups = `dest` + 0x10; count = the source's count;
     loaded = 0; sorted = 0; model = `model`.
  2. `p` = `dest` + 0x10 + count × 4.
  3. For each group `i` < source count (the source's group pointer is
     read again at each use):
     1. `dest.groups[i]` = `p`; copy the 0x30-byte group to `p`.
     2. `q` = `p` + 0x30; copy the source group's glows (count × 0x30
        bytes) to `q`; set the copy's glow array to `q`.
     3. For each glow `j` < count: set the glow's group to `p`, then
        `Glow_Rebind(glow, model)`; `q` += 0x30.
     4. `p` = `q`.
  4. Return `p`.

### GlowSet_SavedSize (set) -> bytes

Original: func_08992498

- **Output:** u32: 0x10 + count × 4, plus (4 − count mod 4) × 4 when
  count is not a multiple of 4, plus the sum of `GlowGroup_SavedSize` of
  all groups.

### GlowSet_Save (set, dest, base) -> end

Original: func_08992530

- **Description:** writes a set into a save image (pointers as offsets
  from `base`).
- **Behaviour:**
  1. Copy the 16-byte set to `dest`; set the copy's loaded byte to 0
     (sorted and model are copied as they are).
  2. `t` = `dest` + 0x10; the copy's groups field = `t` − `base`.
  3. `p` = `t` + count × 4, rounded up to a multiple of 16 (if its low 4
     bits are not 0: clear them and add 16).
  4. For each group `i` < count (re-read): `t[i]` = `p` − `base`; `p` =
     `GlowGroup_Save(groups[i], p, base)`.
  5. Return `p` (with no groups, the rounded address of step 3).

### GlowBuckets_Build (set, chunkCount)

Original: func_08992600

- **Description:** creates the chunk lists for a set.
- **Behaviour:**
  1. Set `totalGlows`, `chunkCount`, `chunkEntriesUsed`, `chunkEntries`
     and `chunkHeads` to 0.
  2. For each group `i` < count: if `groups[i]` is not none,
     `totalGlows` += its count, and set the chunk byte of each of its
     glows to −1.
  3. If `totalGlows` is not 0: `chunkCount` = the argument;
     `chunkEntries` = `Mem_Alloc(totalGlows × 8)`; `chunkHeads` =
     `Mem_Alloc(chunkCount × 4)`; set each of the `chunkCount` heads to
     none. (When `totalGlows` is 0, `chunkCount` stays 0.)
  4. Debug output: `Lib_Printf("*** Allocated %d chunk entity lists for
     %d total glows\n", totalGlows, chunkCount)`; the two numbers are in
     the wrong order (**[quirk Q-1808]**).
  5. `chunksReady` = 1 and the set's sorted byte = 1 (also when there were
     no glows).

### GlowBuckets_Free (set)

Original: func_08992770

- **Behaviour:**
  1. If `chunkEntries` is not none, `Heap_Free(address of chunkEntries)`;
     the same for `chunkHeads`.
  2. `chunkEntriesUsed`, `totalGlows`, `chunkCount` = 0; `chunksReady` =
     0; the set's sorted byte = 0.

### GlowBuckets_Fill (set, chunk, minX, minZ, maxX, maxZ)

Original: func_089927E8

- **Description:** puts every glow not yet in a list whose position lies
  in a rectangle of the ground plane into chunk list `chunk`.
- **Inputs:** `set`; `chunk`, u32; four f32 bounds.
- **Behaviour:**
  1. If `chunksReady` is 0 or `chunk` ≥ `chunkCount` (unsigned), return.
  2. For each group `i` < count that is not none, for each glow `j` <
     its count (re-read), if the glow's chunk byte is −1:
     1. Position: if the glow has a node, `v` = (x, y, z, 1.0) of the
        glow's position transformed with `Mat_TransformVec4(v, node
        matrix, v)`, and `x`, `z` = `v.x`, `v.z`; otherwise `x`, `z` are
        the glow's own x and z.
     2. **[exact]** Skip the glow if `x` < `minX`, or `z` < `minZ`, or not
        (`x` < `maxX`), or not (`z` < `maxZ`).
     3. Otherwise take entry number `chunkEntriesUsed` and add 1 to the
        counter; the entry's next = `chunkHeads[chunk]`, its glow = the
        glow; `chunkHeads[chunk]` = the entry (so lists are in reverse
        order of insertion); the glow's chunk byte = the low byte of
        `chunk`, as s8 (**[quirk Q-1809]**).

### GlowBuckets_DrawChunk (grid, chunk)

Original: func_08992A24

- **Description:** hands the glows of one chunk list to a draw grid.
- **Behaviour:**
  1. If `chunksReady` is 0 or `chunk` ≥ `chunkCount` (unsigned), return.
  2. Walk the list from `chunkHeads[chunk]`; for each entry whose glow is
     not none, call the glow's method slot 3 (`Glow_AddToGrid`) with
     (glow plus the slot's adjustment, `grid`).

### Glow_Init (glow, record, group, model)

Original: func_08992ABC

- **Behaviour:**
  1. Copy the record's position (0x00–0x08) to the glow's position and
     the record's direction (0x10–0x18) to the glow's direction; kind =
     the low 16 bits of record 0x28; group = `group`; radius = record
     0x24.
  2. If `model` is not none, node = `FrameList_FindById(model's node table,
     record u32 0x2C)` (first node whose id AND 0x3FF equals the value,
     or 0); otherwise node = none.
  3. Visible, chunk and the link are not set here.

### Glow_Relocate (glow, delta)

Original: func_08992B40

- **Behaviour:** add `delta` to the node field if it is not 0, then to
  the group field if it is not 0.

### Glow_Draw (glow)

Original: func_08992B6C

- **Description:** method slot 1: draws one glow.
- **Reads / changes:** `ambientAlpha`; the glow's group.
- **Behaviour:**
  1. If visible is 0, return.
  2. `pos` = (position, 1.0); `dir` = (direction, w not set).
  3. `colour` = the group's colour; `alpha` = (the group's intensity ×
     `ambientAlpha`) with the low 32 bits of the product shifted right
     by 8 (logical).
  4. If the glow has a node: `Mat_TransformVec4(pos, node matrix, pos)`
     and `Mat_RotateVec(dir, node matrix, dir)`.
  5. `Glow_Render(kind, pos, dir, colour, alpha, radius, 0.0)`
     (outside this page).

### Glow_AddToGrid (glow, grid)

Original: func_08992C6C

- **Description:** method slot 3: puts the glow in the draw-grid cell
  under it.
- **Behaviour:**
  1. Work out `x`, `z` as in `GlowBuckets_Fill` step 2.1.
  2. `cell` = `Grid_CellAt?(grid, x, z)` (s32, negative when outside).
  3. If `cell` ≥ 0, `Grid_AddGlow?(grid, cell, glow)` (pushes the glow on
     the cell's list through the glow's link field).

### Glow_Rebind (glow, model)

Original: func_08992D1C

- **Behaviour:**
  1. If `model` is not none: node = `FrameList_FindById(model's node table,
     (u32 at old node + 0x8C) AND 0x3FF)`, reading the id through the
     node pointer the glow had (from the source model). With no node,
     this reads near address 0 (**[quirk Q-1810]**).
  2. Otherwise node = none.

### Glow_Save (glow, dest, base) -> end

Original: func_08992D64

- **Behaviour:**
  1. Copy the 0x30 bytes to `dest`.
  2. If the glow's group is not none, the copy's group =
     `Reloc_Lookup?(group)`. If its node is not none, the copy's node =
     `Reloc_Lookup?(node)` (0 if not registered).
  3. Return `dest` + 0x30. (`base` is not used.)

### FontFace_Release (face)

Original: func_08992DE0

- **Behaviour:** **[quirk Q-1811]**
  1. If the glyph pointer is not 0, `Heap_Free(address of it)`; the same
     for the kerning pointer, then the character-map pointer. (These point
     into the loaded file, so `Heap_Free` finds no block and leaves them
     unchanged.)
  2. Glyph pointer = 0; the u32 at 0x20 = 0.
  3. For each page `k` = 0–3: if material[k] is not none, free it with
     `Heap_Free` through a local copy, then set material[k] to 0.
     (`Material_Release` is not called.)

### FontFace_Relocate (face, delta, page0, page1, page2, page3)

Original: func_08992E84

- **Description:** turns the face's offsets into addresses and creates one
  material per atlas page texture.
- **Behaviour:**
  1. Add `delta` to the glyph, kerning and character-map pointers, each
     only if it is not 0.
  2. For each page `k` = 0–3 in order: if the texture `pagek` is not
     none: `m` = `Heap_Alloc(16, 0x3C)` (not checked); material[k] = `m`;
     `Material_Init(m)`; set `m`'s byte 0x11 to 1;
     `Material_SetBlendFunc(m, 0, 2, 10, 0, 0xFFFFFF)`;
     `Material_SetTexture(m, pagek)`. Otherwise material[k] = 0.

### FontFace_GetMaterial (face, page) -> material

Original: func_089930E0

- **Behaviour:** return material[page] (no range check).

### FontFace_GetGlyph (face, code) -> glyph

Original: func_089930F0

- **Output:** the glyph record for `code`, or 0.
- **Behaviour:**
  1. If `code` ≥ the number of codes (unsigned), return 0.
  2. `g` = character map[code] as s16. If `g` < 0, return 0.
  3. Return glyphs + `g` × 0x18.

### FontFace_Kerning (face, code, next) -> adjustment

Original: func_0899313C

- **Output:** s32: the kerning adjustment between `code` and the
  following character `next`, or 0.
- **Behaviour:**
  1. `glyph` = `FontFace_GetGlyph(face, code)`; if 0, return 0.
  2. For `i` from 0 while `i` < the glyph's kerning count (u16 0x10):
     entry = kerning table + (glyph's first index (u16 0x12) + `i`) × 4;
     if its first byte (u8) equals `next` (full 32-bit comparison, so
     `next` > 255 never matches), return its second byte as s8.
  3. Return 0.

### FontFace_CodeForGlyph (face, glyph) -> code

Original: func_089931C8

- **Inputs:** `glyph`, taken as s16 (low 16 bits of the argument).
- **Output:** u32: the lowest code whose character-map entry (s16) equals
  `glyph`, or 0 if none (**[quirk Q-1812]**).

## Quirks

- **Q-1800, the `.ini` parser has no end-of-text checks.** The size passed
  to `Ini_Parse` is ignored and none of the text readers stops at NUL
  (`IniText_IsSeparator` does not count NUL): `IniText_SkipToSection`
  without a `[`, `IniText_SkipToLineEnd` without a final line feed,
  `IniText_ReadSectionName` without `]`, `IniText_ReadKey` and
  `IniText_ReadValue` at the end of the text all run on into whatever
  memory follows, and a text without the closing `[\…]` of its outermost
  group never ends. The engine reproduces this for well-formed text;
  behaviour past the end of the data is undefined in the original (the
  engine may stop at the end of the buffer, see the open questions).
- **Q-1801, fixed 256-byte buffers.** Group names, keys, values
  (`IniGroup_Parse`) and number tokens (`IniPair_GetVec3/4`) are copied
  into 256-byte local buffers without a length check; longer items
  overwrite the original's stack.
- **Q-1802, a key without a value takes the next line.** Line feeds are
  separators, so for a line holding only a key, `IniText_ReadValue` skips
  to the next non-blank line and takes it (up to its end) as the value;
  that line is then not read as a pair itself.
- **Q-1803, failed allocation of a nested group.** If `Mem_AllocFromEnd`
  fails for a child group, the child is not parsed: its `[Name]` line is
  skipped, its pairs are read as pairs of the parent, its grandchildren as
  children of the parent, and its closing `[\…]` ends the parent early.
- **Q-1804, zero string offsets are relocated.** `Ini_Prepare` adds the
  file address to every name, key and value pointer, also when it is 0,
  so an absent string would become the file header (bytes `01 23 23 23
  08`). No shipped `.inp` file has a zero string pointer (checked on all
  15).
- **Q-1805, `IniGroup_CountKey` is case-sensitive** while the group
  searches ignore case.
- **Q-1806, glow intensity is never reset.** `GlowGroup_Init` leaves the
  intensity as whatever the allocation held, and in phase 3 (off)
  `GlowGroup_Update` keeps the last value, which after a fade-out is the
  last value computed while the level was still positive (a small number,
  not 0). Glows are drawn with it by `GlowGroup_DrawAll` only when the
  phase is not 3, but through the chunk lists (`Glow_Draw` via other
  callers) they may be drawn with it.
- **Q-1807, a group is its own glow.** The group's own record is counted
  and initialised as one of its glows (`GlowGroup_Init` steps 5 and 7), in
  record order among the group's glow records.
- **Q-1808, swapped debug numbers.** `GlowBuckets_Build` prints the glow
  total where the message says "chunk entity lists" and the chunk count
  where it says "total glows".
- **Q-1809, chunk numbers are stored in a signed byte.** Chunk 255 is
  stored as −1 ("in no list"), so such a glow can be added again by later
  calls, each time using another entry; enough repeats write past the end
  of `chunkEntries` (sized for one entry per glow). Chunks 128–254 are
  stored as negative numbers (harmless here).
- **Q-1810, `Glow_Rebind` reads the old node.** The node id is read
  through the glow's previous node pointer, without checking it; a glow
  with no node rebound to a model reads the u32 at address 0x8C.
- **Q-1811, `FontFace_Release` frees pointers into the file.** The glyph,
  kerning and character-map pointers are passed to `Heap_Free`, which
  finds no block for them and does nothing; only the glyph pointer is then
  cleared, the other two keep their values.
- **Q-1812, `FontFace_CodeForGlyph` returns 0 both for "not found" and
  for code 0.**

## Open questions

- Outside this page, provisional names: `IniPair_Init` (creates a pair:
  next none, key and value copied into new `Mem_AllocFromEnd` blocks),
  `Reader_Record?` (record `i` of the packed reader's chunk),
  `Rt_ArrayNew?`, `Rt_ArrayDelete?`, `Rt_Alloc16?`, `Rt_FreeBlock?` (C++
  runtime array helpers and their allocation callbacks), `Glow_Construct?`
  (sets a glow's method table), `FrameList_FindById`, `Glow_Render`,
  `Grid_CellAt?`, `Grid_AddGlow?`. `Reader_Open?`, `Reader_Close?`,
  `Reloc_Register?`, `Reloc_Lookup?` are those of [meshes.md](meshes.md).
- The provisional names that [startup.md](startup.md),
  [states.md](states.md) and [game-data.md](game-data.md) use for the
  config-table functions are mapped to the entries of this page in the
  private file (`tools/spec_names.py` resolves them); the game-data
  page's provisional loader name is `Table_Load`.
- Is the text given to `Ini_Parse` NUL-terminated by `Res_LoadFile`? Only
  matters for malformed or developer `.ini` files (none ship).
- `IniText_SkipBlank` recurses once per skipped byte (32 bytes of stack
  each); a very long blank run could overflow the original's stack. Not
  relevant for shipped data.
- A glow group time of 0 gives an infinite rate; with a `frameTime` of 0
  the level becomes NaN and the group stays in its phase with an
  intensity of 0xFFFFFFFF (by the PSP's float-to-integer rules). To verify
  whether any glow record has a zero time.
- Who sets the glows' visible byte apart from `GlowGroup_Reset`, and which
  callers draw through the chunk lists (`GlowBuckets_DrawChunk` is called
  from one place outside this page)?
- The glyph fields called `a` and `b` in [../formats/fonts.md](../formats/fonts.md)
  are the kerning count and first kerning index (see `FontFace_Kerning`);
  the "extra" table is the kerning table.
- The method-table words after slot 3 (one of them points to
  `Light_Apply`) probably belong to the next class's table.

## Derived from

The functions named on each entry; the separator byte table and the debug
message string in the executable; the 15 shipped `.inp` files (checked for
zero string pointers); the C++ runtime array helpers were read only far
enough to state their effect (16-byte header, element constructor, no
destructor).
