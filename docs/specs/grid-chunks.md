# Grid drawing, chunk readers, random numbers and bundle lookup

This page covers one stretch of the original's code, made of several
small helper families that sit next to each other:

- the per-cell work of the **visibility grid** of
  [particles.md](particles.md): adding nodes and glows to cells, turning
  positions into cells, the update and draw passes, relocating a packed
  grid (`Grid_*`), and the **grid set** of a model or level section that
  holds several grids (`GridSet_*`);
- two small **chunk directory** helpers for files whose chunk table has
  the type in the third word (`ChunkFile_*`, `Chunk_Find`);
- the **save-time relocation table** (`Reloc_*`);
- the game's **random number generator** (the public MT19937 algorithm)
  and the shared 256-entry **random pool** (`Rng_*`);
- looking files up in the open `.stf` **bundle** and closing it
  (`Bundle_*`);
- the **packed file** object the model loader reads chunks through
  (`PackedFile_*`);
- the **chunk record reader** and its field accessors for material and
  node records, and three helpers that walk animation sources
  (`Reader_*`, `MatRec_*`, `NodeRec_*`, `AnimSource_*`).

One entry per original function. *When* the game calls these belongs to
the pages of their callers.

## Data

All integers are little-endian. "Vector" means four f32 (16 bytes);
"matrix" means 16 f32, row-major, acting on row vectors, as on
[math.md](math.md). All index and size arithmetic below is 32-bit with
wrap-around unless an entry says otherwise.

### Functions used from other pages

| Name | Meaning here |
|------|--------------|
| `Grid_Init`, `Grid_Clear`, `Grid_Cull`, `Cell_Reset`, `Cell_AddPoints` | visibility grid functions of [particles.md](particles.md) |
| `Frame_UpdateTree(node, 0)`, `Frame_DrawTree(node, 0)` | update / draw a scene node and its children ([models.md](models.md)) |
| `Mem_Alloc(size)` | `Heap_Alloc(4, size)` ([system.md](system.md)) |
| `Heap_Alloc`, `Heap_AllocFromEnd`, `Heap_Free(reference)` | the game's heap ([files.md](files.md)); `Heap_Free` takes the address of a pointer variable, frees the block and sets the variable to 0 |
| `Lib_StrCaseCmp(a, b)` | case-insensitive string compare, 0 when equal ([files.md](files.md)) |
| `File_ReadSectorsAsync(slot, firstSector, count, buffer)`, `File_WaitAll(0)`, `File_Close(slot)` | file layer ([files.md](files.md)) |
| `Rt_OperatorDelete(object)` | the C++ library's object delete (frees an object made with the library's `new`) |
| `GridRec_OriginX`, `GridRec_OriginZ`, `GridRec_Cols`, `GridRec_Rows`, `GridRec_CellSize` (all `(reader, i)`) | fields of grid record `i` of a grid chunk (layout below) |

### Visibility grid and cell

The grid (0x64 bytes) and cell (0x30 bytes) layouts are on
[particles.md](particles.md). This page also uses:

| Where | Offset | Type | Meaning |
|-------|--------|------|---------|
| cell | 0x20 | ptr | first **node link** of the cell, or none |
| cell | 0x2C | ptr | first **cell object** (a glow) of the cell, or none |
| grid | 0x24, 0x28, 0x2C | ptr, s32, s32 | node link pool: address, size, used |

**Node link** (8 bytes, in the grid's node link pool):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | the scene node (or, packed, a marker, see `Grid_Relocate`) |
| 0x04 | ptr | next link of the same cell, or none |

**Cell object.** Anything put on a cell's object list with `Grid_AddGlow`
(in the game: glows, [ini-glow-font.md](ini-glow-font.md)). Its word at
0x00 is the link to the next object; its word at 0x04 is its method
table. A method table slot `k` is 8 bytes at table + 8·`k`: an s16
adjustment added to the object's address before the call, two unused
bytes, then the function. `Grid_Animate` calls slot 1 (byte offset 8),
`Grid_Draw` calls slot 2 (byte offset 0x10), each with the adjusted
address as the only argument. For a glow, slot 1 is `Glow_Draw` and
slot 2 is `Empty_291` ([trivial.md](trivial.md)).

**Packed node marker.** In a packed grid a node pointer whose top byte is
0xFF is not an address: its low 24 bits are an index into a node table
passed to `Grid_Relocate`.

| Name | Type | Meaning |
|------|------|---------|
| mainView | ptr | the main view ([states.md](states.md)); its word at 0xF0 is the camera passed to `Grid_Cull` |

### Grid set (8 bytes)

A model (its field 0x20, [models.md](models.md)) or a level section
(its glow grid set) holds several grids in a set:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | count |
| 0x04 | ptr | `count` pointers to grids, or none. Each grid is a separate `Mem_Alloc(0x68)` block (0x68 bytes for the 0x64-byte grid). When packed, the pointers are offsets. |

**Grid record** (0x14 bytes, record `i` at chunk + 0x10 + 0x14·`i`; the
chunk's first u32 is the record count):

| Offset | Type | Accessor | Meaning |
|--------|------|----------|---------|
| 0x00 | f32 | `GridRec_OriginX` | origin x |
| 0x04 | f32 | `GridRec_OriginZ` | origin z |
| 0x08 | s32 | `GridRec_Cols` | columns |
| 0x0C | s32 | `GridRec_Rows` | rows |
| 0x10 | f32 | `GridRec_CellSize` | cell size |

### Chunk file (4 bytes)

Used by `ChunkFile_Init`, `ChunkFile_Count` and `Chunk_Find` (in the game:
the level effect files of [particles.md](particles.md)).

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | the file's data in memory, or none |

File data: u32 chunk count at 0x08; from 0x10, one 16-byte chunk header
per chunk. In this layout the chunk **type** is the u32 at header + 0x08
(header + 0x00 is the data offset, + 0x0C the version, as particles.md
says).

### Relocation table

| Name | Type | Meaning |
|------|------|---------|
| relocTable | ptr | array of 8-byte entries: u32 address, u32 offset |
| relocCapacity | u32 | number of entries the table has room for |
| relocCount | u32 | entries in use |

All three start at 0 and **nothing in the game sets them**
**[quirk Q-2100]**.

### Random number generator

**Generator record** (8 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | index: the next state word to use (624 means "regenerate first") |
| 0x04 | ptr | state: 624 u32 words (0x9C0 bytes) |

The algorithm is the public Mersenne Twister MT19937 (Matsumoto and
Nishimura), with the seeding of its original 1998 version (each state
word is 69069 times the one before), as given in the entries below.

| Name | Type | Meaning |
|------|------|---------|
| mainRng | generator | created by `Sys_Startup` ([startup.md](startup.md)) with seed 0x02345456 |
| poolRng | generator | private to the random pool; seed 0x02345456 |
| randomPool | f32[256] | filled once by `Rng_InitPool` |
| poolCursorA | u32 | pool cursor used by the water code ([water.md](water.md), its `randomState`) |
| poolCursorB | u32 | pool cursor used by the particle code (`particleRng`) |

Both generators use the same seed, so `mainRng` and `poolRng` produce the
same sequence.

### Bundle globals

As on [files.md](files.md): `bundleHeader`, `bundleDirectory`,
`bundleData`, `bundleSize`, `bundleLoaded`. Directory entries are 0x114
bytes ([../formats/stf.md](../formats/stf.md)): name at 0x000, data
offset at 0x104, size at 0x108; the game sets the u32 at 0x10C to 1 when
it looks the entry up.

### Packed file (0x18 bytes)

The object the model loader reads a packed model's chunks through.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | data | the directory (mode 1) or the whole file (mode 2) |
| 0x08 | u32 | baseSector | mode 1: sector the file starts at |
| 0x0C | s32 | slot | mode 1: the file slot it is open in |
| 0x10 | s32 | mode | 0: closed; 1: read from the file on demand; 2: whole file in memory |
| 0x14 | u8 | notOwned | non-zero: closing does not free `data` |

`data` layout: u32 chunk count at 0x08; from 0x10, one 16-byte entry per
chunk: u32 type at 0x00, u32 offset at 0x08 (from the file start), u32
size in bytes at 0x0C. Only `PackedFile_Open` (mode 2) is on this page;
see the open questions for mode 1.

### Chunk record reader (12 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | the chunk. Its first u32 is usually the record count; record `i` starts at chunk + 0x10 + `i` × record size. |
| 0x04 | u32 | copy of the chunk's u32 at 0x04 |
| 0x08 | u8 | owns: non-zero means `Reader_Close` frees the chunk |

Record sizes: material records 0x64 bytes, node records 0x90 bytes,
`Reader_Record` records 0x48 bytes. The accessors do not check `i`.

**Material record** (0x64 bytes). `layer` is 0 or 1.

| Offset | Type | Accessor |
|--------|------|----------|
| 0x20 + 16·layer | f32 | `MatRec_Red` |
| 0x24 + 16·layer | f32 | `MatRec_Green` |
| 0x28 + 16·layer | f32 | `MatRec_Blue` |
| 0x2C + 16·layer | f32 | `MatRec_Alpha` |
| 0x40 | u8 | `MatRec_Specular` |
| 0x41 | u8 | `MatRec_Shininess` |
| 0x42 | u8 | `MatRec_Byte42` |
| 0x45 + layer | u8 | `MatRec_IsGlobalTexture` (0x69, `i`, marks a global texture) |
| 0x47 | u8 | `MatRec_Id` |
| 0x48 + 4·layer | s32 | `MatRec_TextureIndex` (−1 = none) |
| 0x5C | f32 | `MatRec_EffectRate` |
| 0x60 | f32 | `MatRec_EffectRate2` |

**Node record** (0x90 bytes): layout on [particles.md](particles.md).

## Functions

### Grid_Animate (grid)

Original: func_0899D214

- **Description:** the per-frame update pass of a grid: culls the cells
  against the main camera, then updates the nodes and objects of every
  visible cell and all nodes outside the cells.
- **Inputs:** `grid`, a visibility grid.
- **Output:** none.
- **Reads / changes:** `mainView`; the grid's visible list (through
  `Grid_Cull`); whatever the called functions change.
- **Behaviour:** **[exact]** in this order:
  1. If the grid's cell pool size (s32 at 0x1C) is 0 or less, return
     (nothing else is done, not even the outside nodes)
     **[quirk Q-2101]**.
  2. `Grid_Cull(grid, camera of mainView)` (the word at `mainView` + 0xF0).
  3. For each visible cell `i` from 0 while `i` < `visibleCount` (signed;
     read before the loop and again after each cell that is set): take
     the cell pointer `visible[i]`; if it is none, go to the next `i`.
     Otherwise:
     1. Walk the cell's node links from the first: for each link, if its
        node is set, `Frame_UpdateTree(node, 0)`.
     2. Walk the cell's object list from the first: for each object,
        call its method slot 1 (see "Cell object"). The next object is
        read from the object's link word after the call.
  4. For each `i` from 0 while `i` < the outside node count (s32 at 0x38,
     re-read): `Frame_UpdateTree(outsideNodes[i], 0)` (no check for none).

### Grid_Draw (grid)

Original: func_0899D34C

- **Description:** the draw pass of a grid: draws the nodes and objects of
  the cells found visible by the last `Grid_Animate`, then all nodes
  outside the cells.
- **Inputs:** `grid`.
- **Output:** none.
- **Reads / changes:** the grid's lists; whatever the called functions
  change.
- **Behaviour:** **[exact]** as `Grid_Animate` steps 3 and 4, with no
  pool-size test and no culling first: `Frame_DrawTree(node, 0)` in place
  of `Frame_UpdateTree`, and method slot 2 of each cell object in place of
  slot 1. The outside nodes are drawn even when the cell pool is empty
  **[quirk Q-2101]**.

### Grid_AddNode (grid, node, cell)

Original: func_0899D460

- **Description:** files a scene node in a grid cell (creating the cell on
  first use) and grows the cell's box to hold the node; cell −1 means
  "outside all cells".
- **Inputs:** `grid`; `node`, a scene node or none; `cell`, s32 cell
  index or −1.
- **Output:** none.
- **Reads / changes:** the grid's cell table, cell pool, node link pool
  and outside list; the cell's box.
- **Behaviour:** **[exact]**
  1. If `cell` is −1: if the outside list exists and its used count is
     below its size (signed), store `node` at `outsideNodes[used]` and add
     1 to used. Return either way.
  2. If `cell` is not below cols × rows (signed product and compare),
     return. Negative values other than −1 pass this test
     **[quirk Q-2102]**.
  3. `c` = `cells[cell]`. If `c` is none and the cell pool's used count is
     below its size (signed): `c` = cell pool + used × 0x30, add 1 to
     used, `Cell_Reset(c)`, and store `c` in `cells[cell]`.
  4. If `c` is still none, return.
  5. If the node link pool's used count is below its size (signed): take
     link `used` (address pool + used × 8), add 1 to used, set its node to
     `node` and its next to none, and append it to the end of the cell's
     link list (as the first link if the list is empty, otherwise after
     the last link found by walking from the first). If the pool is full
     the node is not linked, but step 6 still runs **[quirk Q-2103]**.
  6. If `node` is set and its bounds block (word at node + 0x98) is set:
     `Cell_AddPoints(c, bounds block, 8, node)` (the 8 corner vectors,
     transformed by the matrix at the start of the node).

### Grid_CellIndex (grid, cx, cz) -> index

Original: func_0899D5FC

- **Description:** turns column/row numbers into a cell index.
- **Inputs:** `cx`, `cz`, s32.
- **Output:** s32: `cz` × cols + `cx`, or −1 when outside the grid.
- **Reads / changes:** reads cols and rows.
- **Behaviour:**
  1. If 0 ≤ `cx` < cols and 0 ≤ `cz` < rows (all signed), return
     `cz` × cols + `cx` (32-bit). Otherwise return −1.

### Grid_CellAt (grid, x, z) -> index

Original: func_0899D648

- **Description:** finds the index of the cell under a world position.
- **Inputs:** `x`, `z`, f32.
- **Output:** s32 cell index, or −1.
- **Reads / changes:** reads originX, originZ, cellSize, cols, rows.
- **Behaviour:** **[exact]**
  1. If `x` < originX, return −1. If `z` < originZ, return −1. (A NaN
     passes these tests.)
  2. `cx` = (`x` − originX) / cellSize and `cz` = (`z` − originZ) /
     cellSize, each computed in f32 (subtract, then divide) and truncated
     toward zero to s32. A NaN or a quotient too large for s32 must give a
     value that fails step 3 (the PSP gives 0x7FFFFFFF).
  3. If 0 ≤ `cx` < cols and 0 ≤ `cz` < rows (signed), return
     `Grid_CellIndex(grid, cx, cz)`; otherwise return −1.

### Grid_CellOf (grid, x, z, cxOut, czOut)

Original: func_0899D6E4

- **Description:** gives the column and row a position falls in, without
  any range check.
- **Inputs:** `x`, `z`, f32; `cxOut`, `czOut`, addresses of s32.
- **Output:** none (writes the two s32).
- **Behaviour:** **[exact]**
  1. `*cxOut` = trunc((`x` − originX) / cellSize) and `*czOut` =
     trunc((`z` − originZ) / cellSize), in f32, truncated toward zero.
     Positions less than one cell before the origin therefore give 0, not
     −1 **[quirk Q-2104]**.

### Grid_CellPtr (grid, index) -> cell

Original: func_0899D71C

- **Description:** gives the cell for a cell index.
- **Inputs:** `index`, s32.
- **Output:** the cell, or none (0) if the index is out of range or the
  cell was never created.
- **Behaviour:**
  1. If 0 ≤ `index` < cols × rows (signed), return `cells[index]`;
     otherwise return 0.

### Grid_CellAtXZ (grid, cx, cz) -> cell

Original: func_0899D760

- **Description:** gives the cell at a column and row.
- **Output:** the cell, or 0.
- **Behaviour:**
  1. `i` = `Grid_CellIndex(grid, cx, cz)`. If `i` is −1, return 0;
     otherwise return `cells[i]`.

### Grid_AddGlow (grid, cell, object)

Original: func_0899D7A4

- **Description:** pushes a cell object (a glow) on the front of a cell's
  object list.
- **Inputs:** `cell`, s32 index (not checked); `object`.
- **Output:** none.
- **Behaviour:**
  1. `c` = `cells[cell]`. If `c` is none, return (the object is not
     added).
  2. Set the object's link word (offset 0) to the cell's first object and
     the cell's first object to `object`.

### GridSet_Build (set, chunk)

Original: func_0899D7D0

- **Description:** creates the grids of a grid set from a grid chunk.
- **Inputs:** `set`, a grid set; `chunk`, a grid chunk (record count
  first, records from 0x10).
- **Output:** none.
- **Reads / changes:** writes the set; allocates heap memory.
- **Behaviour:** **[exact]**
  1. `Reader_Open(local reader, chunk)`.
  2. `count` = the chunk's first u32. Set `set.count` to it and
     `set.grids` to `Mem_Alloc(count × 4)` (not checked).
  3. For `i` from 0 while `i` < `set.count` (unsigned, re-read):
     1. `grid` = `Mem_Alloc(0x68)`; store it in `set.grids[i]`.
     2. Read `GridRec_OriginX`, `GridRec_OriginZ`, `GridRec_Cols`,
        `GridRec_Rows`, `GridRec_CellSize` of record `i`, in that order.
     3. `Grid_Init(grid, originX, originZ, cols, rows, cellSize)`.
     (The original then reads the five fields once more and ignores
     them; this has no effect.)
  4. `Reader_Close(local reader, 0)`.

### GridSet_Free (set)

Original: func_0899D964

- **Description:** frees every grid of a set and the set's pointer array.
- **Behaviour:** **[exact]**
  1. If `set.grids` is set: for `i` from 0 while `i` < `set.count`
     (unsigned, re-read): `Grid_Clear(grid i)`, then `Heap_Free(address of
     set.grids[i])`. Then `Heap_Free(address of set.grids)`.
  2. Set `set.count` to 0 (also when `set.grids` was none).

### GridSet_Animate (set)

Original: func_0899D9EC

- **Behaviour:** for `i` from 0 while `i` < `set.count` (unsigned,
  re-read): `Grid_Animate(set.grids[i])`.

### GridSet_Draw (set)

Original: func_0899DA54

- **Behaviour:** for `i` from 0 while `i` < `set.count` (unsigned,
  re-read): `Grid_Draw(set.grids[i])`.

### GridSet_Relocate (set, base, nodeTable)

Original: func_0899DABC

- **Description:** turns a packed grid set's offsets into addresses.
- **Inputs:** `base`, u32 added to every offset; `nodeTable`, a table of
  node pointers or none (passed on).
- **Behaviour:** **[exact]**
  1. If `set.grids` is 0, return.
  2. Add `base` to `set.grids`.
  3. For `i` from 0 while `i` < `set.count` (unsigned, re-read): add
     `base` to `set.grids[i]`, then `Grid_Relocate(set.grids[i], base,
     nodeTable)`.

### Grid_Relocate (grid, base, nodeTable)

Original: func_0899DB68

- **Description:** turns a packed grid's offsets into addresses and
  resolves its node markers.
- **Inputs:** `base`, u32; `nodeTable`, the address of a table of node
  pointers (u32 each) or none.
- **Output:** none.
- **Reads / changes:** the grid's pointer fields, its links, cells and
  outside list.
- **Behaviour:** **[exact]** in this order. "Fix a node word `w`" means:
  if (`w` AND 0xFF000000) = 0xFF000000, then replace it with
  `nodeTable[w AND 0x00FFFFFF]` if `nodeTable` is set (leave it unchanged
  if not); otherwise, if `w` is not 0, add `base` to it.
  1. If the node link pool (0x24) is set: add `base` to it. For `i` from
     0 while `i` < the pool's **size** (s32 at 0x28, re-read; not its used
     count) **[quirk Q-2105]**: fix link `i`'s node word; then, if link
     `i`'s next is not 0, add `base` to it.
  2. If the cell pool (0x18) is set: add `base` to it. For `i` from 0
     while `i` < the pool size (s32 at 0x1C, re-read): if cell `i`'s first
     link (0x20) is not 0, add `base` to it; set cell `i`'s first object
     (0x2C) to 0.
  3. If the cell table (0x14) is set: add `base` to it. For `i` from 0
     while `i` < cols × rows (recomputed each pass): if `cells[i]` is not
     0, add `base` to it.
  4. If the outside list (0x30) is set: add `base` to it. For `i` from 0
     while `i` < its used count (s32 at 0x38, re-read): fix
     `outsideNodes[i]`.
  5. If the visible list (0x54) is set, add `base` to it (its entries are
     not touched).

### ChunkFile_Init (file, data)

Original: func_0899DDB4

- **Behaviour:** set the file's data pointer (offset 0) to `data`.

### ChunkFile_Count (file) -> count

Original: func_0899DDBC

- **Output:** u32 chunk count.
- **Behaviour:** if the data pointer is none return 0; otherwise return
  the u32 at data + 0x08.

### Chunk_Find (file, type) -> header

Original: func_0899DDDC

- **Description:** finds the first chunk of a type.
- **Inputs:** `type`, u32.
- **Output:** the address of the chunk's 16-byte header, or 0.
- **Behaviour:**
  1. `first` = data + 0x10 (data read once).
  2. For `i` from 0 while `i` < `ChunkFile_Count(file)` (unsigned, called
     again each pass): if the u32 at `first` + 16·`i` + 0x08 equals
     `type`, return `first` + 16·`i`.
  3. Return 0.

### Reloc_Register (address, offset)

Original: func_0899DE78

- **Description:** records that the object at `address` was stored at
  `offset`, if the relocation table has room.
- **Behaviour:**
  1. If `relocCount` < `relocCapacity` (unsigned): entry `relocCount` =
     (`address`, `offset`); add 1 to `relocCount`. Otherwise do nothing
     (always the case in the game, **[quirk Q-2100]**).

### Reloc_Lookup (address) -> offset

Original: func_0899DECC

- **Output:** u32: the offset of the first entry whose address equals
  `address`, or 0 if there is none (always 0 in the game,
  **[quirk Q-2100]**).
- **Behaviour:**
  1. For `i` from 0 while `i` < `relocCount` (read once, unsigned): if
     entry `i`'s address is `address`, return its offset.
  2. Return 0.

### Rng_Create (rng, seed)

Original: func_0899DF20

- **Description:** creates a generator's state and seeds it.
- **Inputs:** `rng`, a generator record; `seed`, u32.
- **Behaviour:**
  1. `rng.state` = `Mem_Alloc(0x9C0)` (not checked).
  2. `Rng_Seed(rng, seed)`.

### Rng_Destroy (rng)

Original: func_0899DF64

- **Behaviour:** `Heap_Free(address of rng.state)`. The index is left as
  it is.

### Rng_Seed (rng, seed)

Original: func_0899DF80

- **Description:** fills the 624 state words from a seed.
- **Behaviour:** **[exact]**
  1. `state[0]` = `seed`; `index` = 1.
  2. Repeat: `state[index]` = `state[index − 1]` × 69069 (low 32 bits);
     add 1 to `index`; while `index` < 624 (unsigned).
  3. `index` ends at 624, so the first `Rng_NextFloat` regenerates.

### Rng_NextFloat (rng) -> value

Original: func_0899DFE0

- **Description:** the next random number as a float from 0.0 to 1.0
  (1.0 included, see the quirk).
- **Output:** f32.
- **Behaviour:** **[exact]** with `UPPER` = 0x80000000, `LOWER` =
  0x7FFFFFFF, `MAG(y)` = 0 if bit 0 of `y` is 0, else 0x9908B0DF:
  1. If `index` ≥ 624 (unsigned), regenerate all words:
     1. For `k` from 0 to 226: `y` = (`state[k]` AND `UPPER`) OR
        (`state[k+1]` AND `LOWER`); `state[k]` = `state[k+397]` XOR
        (`y` >> 1) XOR `MAG(y)`.
     2. For `k` from 227 to 622: the same with `state[k−227]` in place of
        `state[k+397]`.
     3. `y` = (`state[623]` AND `UPPER`) OR (`state[0]` AND `LOWER`);
        `state[623]` = `state[396]` XOR (`y` >> 1) XOR `MAG(y)`.
     4. `index` = 0.
  2. `y` = `state[index]`; add 1 to `index`.
  3. Temper (all shifts logical, u32): `y` ^= `y` >> 11; `y` ^= (`y` << 7)
     AND 0x9D2C5680; `y` ^= (`y` << 15) AND 0xEFC60000; `y` ^= `y` >> 18.
  4. Convert: `v` = `y` read as a **signed** s32, converted to f32
     (round to nearest even). If that s32 is negative, `v` = `v` +
     4294967296.0 (an f32 addition, rounded). Return `v` × 2^−32
     (0x2F800000) **[quirk Q-2106]**.

### Rng_PoolFloat (cursor) -> value

Original: func_0899E17C

- **Description:** the next value of the shared random pool for one user.
- **Inputs:** `cursor`, the address of a u32 cursor.
- **Output:** f32 from `randomPool`.
- **Behaviour:** **[exact]**
  1. `c` = `*cursor`. If `c` + 1 (u32) ≥ 256: `c` = `c` AND 0xFF; store
     `c` in `*cursor`.
  2. Store `c` + 1 in `*cursor` and return `randomPool[c]`. (A cursor of
     0xFFFFFFFF wraps `c` + 1 to 0 and would read outside the pool; no
     caller sets one.)

### Rng_InitPool ()

Original: func_0899E1B8

- **Description:** fills the shared random pool, once at startup.
- **Reads / changes:** `poolRng`, `randomPool`, `poolCursorA`,
  `poolCursorB`.
- **Behaviour:** **[exact]**
  1. `Rng_Create(poolRng, 0x02345456)`.
  2. For `i` from 0 to 255: `randomPool[i]` = `Rng_NextFloat(poolRng)`.
  3. `poolCursorA` = 0, `poolCursorB` = 0.

### Rng_ShutdownPool ()

Original: func_0899E234

- **Behaviour:** `Rng_Destroy(poolRng)`.

### Rng_PoolFloat2 (cursor) -> value

Original: func_0899E254

- **Description:** a second, identical copy of `Rng_PoolFloat`, used by
  the water code.
- **Behaviour:** exactly as `Rng_PoolFloat`.

### Bundle_Reset ()

Original: func_0899E290

- **Behaviour:** set `bundleHeader`, `bundleDirectory`, `bundleData`,
  `bundleSize` to 0 and `bundleLoaded` to 0, in that order. Nothing is
  freed.

### Bundle_Shutdown ()

Original: func_0899E2BC

- **Description:** frees the current bundle, if any, at shutdown.
- **Behaviour:**
  1. If `bundleData` is 0, return (the other globals are not touched).
  2. `Heap_Free(address of bundleData)`; then set `bundleHeader`,
     `bundleDirectory`, `bundleData`, `bundleSize` and `bundleLoaded` to 0.

### Bundle_FindFile (name, sizeOut) -> data

Original: func_0899E4CC

- **Description:** looks a file up in the open bundle by name.
- **Inputs:** `name`, NUL-terminated; `sizeOut`, address of a u32 or
  none.
- **Output:** the address of the file's data inside the bundle, or 0.
- **Reads / changes:** the bundle globals; writes `*sizeOut` and the
  entry's word 0x10C.
- **Behaviour:** **[exact]**
  1. For `i` from 0 while `i` < the entry count (u32 at `bundleHeader` +
     0x0C, unsigned, re-read each pass): `entry` = `bundleDirectory` +
     0x114·`i`. If `Lib_StrCaseCmp(name, entry name)` is 0:
     1. If `sizeOut` is set, store the entry's size (0x108) in it.
     2. Set the entry's word 0x10C to 1.
     3. Return `bundleHeader` + the entry's data offset (0x104).
  2. Return 0. The caller must make sure a bundle is open
     (`bundleLoaded`); this function does not check.

### Bundle_Release (free)

Original: func_0899E5B4

- **Description:** stops using the current bundle, freeing it only if
  asked.
- **Inputs:** `free`, u8.
- **Behaviour:**
  1. If `bundleData` is 0, return.
  2. If `free` is not 0, `Heap_Free(address of bundleData)`.
  3. Set `bundleHeader`, `bundleDirectory`, `bundleData`, `bundleSize`
     and `bundleLoaded` to 0. With `free` = 0 the memory stays allocated;
     whoever holds the bundle's address frees it later.

### PackedFile_Open (file, data, notOwned) -> ok

Original: func_0899E614

- **Description:** makes a packed file object read from a file already in
  memory.
- **Inputs:** `data`, the file in memory or none; `notOwned`, u8.
- **Output:** 1 on success, 0 if `data` is none.
- **Behaviour:**
  1. Set `file.data` to `data` (also when it is none).
  2. If `data` is none, return 0 (mode and flag unchanged).
  3. `mode` = 2, `notOwned` = the flag. Return 1.

### PackedFile_Close (file)

Original: func_0899E644

- **Description:** ends use of a packed file, freeing what it owns.
- **Behaviour:**
  1. If `notOwned` is not 0: `mode` = 0; return (nothing is freed).
  2. If `mode` is 2: `Heap_Free(address of file.data)`; `mode` = 0.
  3. Else if `mode` is 1: `File_Close(slot)`, `Heap_Free(address of
     file.data)`, `mode` = 0.
  4. Any other mode: nothing.

### PackedFile_ChunkCount (file) -> count

Original: func_0899E6B4

- **Output:** u32: 0 if `mode` is 0, otherwise the u32 at `data` + 0x08.

### PackedFile_ChunkType (file, i) -> type

Original: func_0899E6D8

- **Output:** u32: if `mode` is not 0 and `i` < the count (unsigned), the
  type of entry `i` (u32 at `data` + 0x10 + 16·`i`); otherwise 0.

### PackedFile_FindChunk (file, type) -> chunk

Original: func_0899E718

- **Description:** finds a chunk of an in-memory packed file.
- **Output:** the chunk's address, or 0.
- **Behaviour:**
  1. If `mode` is not 2, return 0.
  2. For `i` from 0 while `i` < the count (read once, unsigned): if entry
     `i`'s type equals `type`, return `data` + entry `i`'s offset.
  3. Return 0.

### PackedFile_ReadChunk (file, type, fromEnd) -> chunk

Original: func_0899E774

- **Description:** reads one chunk of a file-backed packed file into a
  new heap block.
- **Inputs:** `type`, u32; `fromEnd`, u8.
- **Output:** the new block, or 0 if the mode is not 1 or no chunk has
  that type.
- **Behaviour:** **[exact]**
  1. If `mode` is not 1, return 0.
  2. For `i` from 0 while `i` < `PackedFile_ChunkCount(file)` (called each
     pass): if `PackedFile_ChunkType(file, i)` equals `type`:
     1. `size` = entry `i`'s size, `offset` = its offset.
        `sectors` = (`size` + 0x7FF) >> 11 (u32); `bytes` = `sectors` <<
        11; `first` = `offset` >> 11 (unsigned).
     2. `block` = `Heap_AllocFromEnd(0x40, bytes)` if `fromEnd` is not
        0, else `Heap_Alloc(0x40, bytes)` (not checked).
     3. `File_ReadSectorsAsync(slot, first + baseSector, sectors,
        block)`, then `File_WaitAll(0)` (its result is ignored).
     4. Return `block`.
  3. Return 0.

### AnimSource_Curve (source, track, k) -> point

Original: func_0899E898

- **Description:** finds point `k` of a track in an animation curve
  source (layout on [anim-audio.md](anim-audio.md): from 0x10, per track
  a u32 count then that many 8-byte points).
- **Output:** the address of the point.
- **Behaviour:**
  1. `p` = `source` + 0x10. For each of the first `track` tracks
     (unsigned count): `p` = `p` + 4 + 8 × (u32 at `p`).
  2. Return `p` + 4 + 8·`k`.

### AnimSource_KeyCount (source, track) -> count

Original: func_0899E8D4

- **Description:** the key count of a track in an animation key source
  (from 0x10, per track a u32 count then that many 0x44-byte keys).
- **Output:** u32.
- **Behaviour:**
  1. `p` = `source` + 0x10. For each of the first `track` tracks: `p` =
     `p` + 4 + 0x44 × (u32 at `p`).
  2. Return the u32 at `p`.

### AnimSource_Keys (source, track, k) -> key

Original: func_0899E914

- **Output:** the address of key `k` of the track.
- **Behaviour:** walk as in `AnimSource_KeyCount`, then return `p` + 4 +
  0x44·`k`.

### Reader_Open (reader, chunk) -> reader

Original: func_0899E960

- **Description:** sets up a chunk record reader over a chunk it does not
  own.
- **Behaviour:**
  1. `reader.chunk` = `chunk`; `reader.owns` = 0; reader word 0x04 = the
     chunk's u32 at 0x04. Return `reader`.

### Reader_Close (reader, flags)

Original: func_0899E978

- **Description:** the reader's destructor.
- **Inputs:** `reader` or none; `flags`, bit 0: also delete the reader
  object.
- **Behaviour:**
  1. If `reader` is none, return.
  2. If `owns` is not 0, `Heap_Free(address of reader.chunk)`.
  3. If bit 0 of `flags` is set, `Rt_OperatorDelete(reader)`.

### Reader_Record (reader, i) -> record

Original: func_0899E9D0

- **Output:** the address `chunk` + 0x10 + 0x48·`i`.

### MatRec_Red (reader, i, layer) -> value

Original: func_0899E9EC

- **Output:** f32 at material record `i` + 0x20 + 16·`layer`.

### MatRec_Green (reader, i, layer) -> value

Original: func_0899EA18

- **Output:** f32 at material record `i` + 0x24 + 16·`layer`.

### MatRec_Blue (reader, i, layer) -> value

Original: func_0899EA44

- **Output:** f32 at material record `i` + 0x28 + 16·`layer`.

### MatRec_Alpha (reader, i, layer) -> value

Original: func_0899EA70

- **Output:** f32 at material record `i` + 0x2C + 16·`layer`.

### MatRec_TextureIndex (reader, i, layer) -> index

Original: func_0899EA9C

- **Output:** s32 at material record `i` + 0x48 + 4·`layer`.

### MatRec_Id (reader, i) -> id

Original: func_0899EAC8

- **Output:** u8 at material record `i` + 0x47 (zero-extended).

### MatRec_EffectRate (reader, i) -> value

Original: func_0899EAEC

- **Output:** f32 at material record `i` + 0x5C.

### MatRec_EffectRate2 (reader, i) -> value

Original: func_0899EB10

- **Output:** f32 at material record `i` + 0x60.

### MatRec_Specular (reader, i) -> value

Original: func_0899EB34

- **Output:** u8 at material record `i` + 0x40.

### MatRec_Shininess (reader, i) -> value

Original: func_0899EB58

- **Output:** u8 at material record `i` + 0x41.

### MatRec_Byte42 (reader, i) -> value

Original: func_0899EB7C

- **Output:** u8 at material record `i` + 0x42.

### MatRec_IsGlobalTexture (reader, i, layer) -> flag

Original: func_0899EBA0

- **Output:** 1 if the u8 at material record `i` + 0x45 + `layer` is 0x69,
  else 0.

### NodeRec_Parent (reader, i) -> index

Original: func_0899EBD0

- **Output:** s32 at node record `i` + 0x40.

### NodeRec_Child (reader, i, k) -> index

Original: func_0899EBF0

- **Output:** s32 at node record `i` + 0x68 + 4·`k`.

### NodeRec_Id (reader, i) -> id

Original: func_0899EC18

- **Output:** s32 at node record `i` + 0x48.

### NodeRec_Type (reader, i) -> type

Original: func_0899EC38

- **Output:** s32 at node record `i` + 0x44.

### NodeRec_Matrix (reader, i) -> matrix

Original: func_0899EC58

- **Output:** the address of node record `i` (its matrix is at offset 0).

### NodeRec_ChildCount (reader, i) -> count

Original: func_0899EC74

- **Output:** s32 at node record `i` + 0x64.

### NodeRec_RangeX (reader, i, lowOut, highOut)

Original: func_0899EC94

- **Behaviour:** store the f32 at node record `i` + 0x4C in `*lowOut`,
  then the f32 at + 0x50 in `*highOut`.

### NodeRec_RangeY (reader, i, lowOut, highOut)

Original: func_0899ECCC

- **Behaviour:** as `NodeRec_RangeX` with offsets 0x54 and 0x58.

### NodeRec_RangeZ (reader, i, lowOut, highOut)

Original: func_0899ED04

- **Behaviour:** as `NodeRec_RangeX` with offsets 0x5C and 0x60.

## Quirks

- **Q-2100 (`Reloc_Register`, `Reloc_Lookup`), the relocation table is
  never set up.** Its address, capacity and count stay 0 for the whole
  game, so `Reloc_Register` never records anything and `Reloc_Lookup`
  always returns 0. Callers that pack objects (models, textures, node
  lists) therefore write 0 wherever they look a pointer up. The engine
  keeps the table and the functions, with the table empty.
- **Q-2101 (`Grid_Animate`, `Grid_Draw`), outside nodes depend on the
  cell pool.** `Grid_Animate` does nothing at all, not even the nodes
  outside the cells, when the grid's cell pool size is 0 or less.
  `Grid_Draw` has no such test and draws the outside nodes anyway, and it
  draws the cells found visible by the last `Grid_Animate`. A grid made
  with no cells but with outside nodes thus draws those nodes without
  ever updating them.
- **Q-2102 (`Grid_AddNode`), negative cells other than −1.** Only −1
  means "outside"; any other negative cell passes the upper-bound test
  and reads the cell table before its start (and may then write there).
  The game's data only uses −1 or valid cells; the engine must not crash
  on other values but need not reproduce the stray access.
- **Q-2103 (`Grid_AddNode`), node not linked but counted.** When the node
  link pool is full the node is not added to the cell (so it is never
  updated or drawn through the cell), but the cell's box still grows to
  hold it.
- **Q-2104 (`Grid_CellOf`), truncation toward zero.** There is no range
  check and the conversion truncates toward zero, so a position up to one
  cell before the origin gives column (or row) 0 instead of −1. `Grid_Cull`
  uses it for the camera's cell.
- **Q-2105 (`Grid_Relocate`), all links are relocated.** The node link
  loop runs over the pool's whole size, not its used count, so unused
  links (whatever bytes they hold) are fixed too: a non-zero word gets
  `base` added, and a word with top byte 0xFF is looked up in the node
  table. The outside list loop uses the used count.
- **Q-2106 (`Rng_NextFloat`), 1.0 can come out.** The u32 is converted
  through a signed conversion plus 2^32, both rounded to f32, so values
  of 0xFFFFFF80 and above round to 2^32 and the result is exactly 1.0
  (not below 1.0 as usual). The two roundings must be reproduced as
  described.

## Open questions

- Outside functions named here provisionally: `Rt_OperatorDelete` (the C++
  object delete) and the grid record accessors `GridRec_OriginX`,
  `GridRec_OriginZ`, `GridRec_Cols`, `GridRec_Rows`,
  `GridRec_CellSize` (on the page that covers the accessors after
  `NodeRec_RangeZ`).
- No function found sets a packed file to mode 1 (read on demand), so
  `PackedFile_ReadChunk` may always return 0 in the shipped game. Which
  code, if any, opens a packed file from disc?
- [startup.md](startup.md) `Model_Load` calls `Reader_Open(reader, data,
  0)` and `Reader_Close(reader)`: those are `PackedFile_Open` and
  `PackedFile_Close` of this page, not `Reader_Open` / `Reader_Close`.
- [game-loop.md](game-loop.md) `Game_Run`: right after the
  `Heap_DebugHook(0, 0)` of step 11 the original calls
  `Bundle_Release(0)` (forget the static data bundle without freeing it;
  `Game_Run` frees it itself at step 15). The page does not list that
  call.
- Two identical pool functions exist (`Rng_PoolFloat`, `Rng_PoolFloat2`);
  whether any caller uses one for a reason is unknown.
- What `poolCursorA` is called on [states.md](states.md)'s map
  (it is listed there as a shared record) needs checking against
  water.md, which uses it as its random cursor.

## Derived from

The functions named on each entry; their callers (startup and shutdown,
`Game_Run`, the model loader, `Anim_Build`, the level streamer, the glow
code, the particle loader) read only to name arguments;
[../formats/stf.md](../formats/stf.md) for the bundle directory; the
published description of the MT19937 generator for the algorithm's
standard form.
