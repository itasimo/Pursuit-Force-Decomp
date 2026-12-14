# Models, frames and the frame draw queue

This page covers the **model object** (the 0x3C-byte object a model file
becomes, see `Model_Load` on [startup.md](startup.md)), the **frame
hierarchy** inside it (0xA0-byte scene-graph frames with a local and a world
matrix, parent / sibling / child links, an optional box, an optional
animation player and a list of drawable slots), the **frame draw queue**
used to sort and replay frame draws, the **material set** and **frame
list** containers, a small **model pack** container, and three helpers of
a 0x54-byte font face set ([ini-glow-font.md](ini-glow-font.md)) that sit next to them in the original.

The on-disc layout of models is in [../formats/models.md](../formats/models.md):
the saved model image starts with the model object itself (its first
0x3C bytes), and the scene-graph "nodes" of that page are the frames
described here. One entry per original function; *when* the game calls
them belongs to the pages of their callers.

## Data

All integers are little-endian. `Mem_Alloc(n)` is `Heap_Alloc(4, n)`
([system.md](system.md)); no allocation on this page is checked for
failure. `Heap_Free(reference)` ([files.md](files.md)) takes the
*address* of the pointer it frees.

"align16(x)" means: if `x` AND 0xF is not 0, `x` − (`x` AND 0xF) + 0x10,
otherwise `x`. "align4(x)" means: if `x` AND 3 is not 0, `x` + (4 − (`x`
AND 3)), otherwise `x`. Both are 32-bit integer arithmetic.

### Model object (0x3C bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | root | root frame (0xA0 bytes, made by the loaders when asked), or 0 |
| 0x04 | ptr | textures | texture set (outside this page: `TextureSet_*?`), or 0 |
| 0x08 | ptr | materials | material set (below), or 0 |
| 0x0C | ptr | frames | frame list (below), or 0 |
| 0x10 | ptr | meshes | mesh set ([meshes.md](meshes.md)), or 0 |
| 0x14 | ptr | patches | patch set ([meshes.md](meshes.md), [math.md](math.md)), or 0 |
| 0x18 | ptr | nodes | node set (skeleton, [audio-draw.md](audio-draw.md)), or 0 |
| 0x1C | ptr | skinMeshes | skin-mesh set ([meshes.md](meshes.md)), or 0 |
| 0x20 | ptr | records68 | a set of 0x68-byte records built from chunk 0x50 (purpose not worked out; `Records68_*?`), or 0 |
| 0x24 | ptr | lightRig | a 0x84-byte lighting set-up built from chunk 0x51 (`LightRig_*?`), or 0 |
| 0x28 | ptr | anim | animation (0x20 bytes, [anim-audio.md](anim-audio.md)), or 0 |
| 0x2C | ptr | skins | skin set ([meshes.md](meshes.md)), or 0 |
| 0x30, 0x34 | — | — | not written or read on this page (copied as they are by the save functions) |
| 0x38 | u32 | flags | bit 2 (0x4): this object is a saved copy made by `Model_Save`; `Model_Free` then does nothing |

In a model stored by `Model_Store` (and in model files used in place) the
pointer fields hold offsets from a base address, which `Model_Fixup`
turns back into addresses.

### Model pack

A container of several stored models, fixed up by `ModelPack_Fixup`.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x04 | u32 | count | number of models |
| 0x08 | ptr | entries | array of `count` model addresses (offsets from the pack's start before fix-up) |
| 0x0C | u8 | — | set to 0 by `ModelPack_Fixup` |
| 0x0D | u8 | hasRoots | 1 if `ModelPack_Fixup` made root frames |

### Frame (0xA0 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | f32[16] | local | local matrix (row-major, row vectors, see [math.md](math.md)) |
| 0x40 | f32[16] | world | world matrix, computed by `Frame_Update` |
| 0x80 | ptr | parent | parent frame or 0 |
| 0x84 | ptr | next | next sibling or 0 |
| 0x88 | ptr | child | first child or 0 |
| 0x8C | u32 | flags | see below |
| 0x90 | u8 | glowLevel | passed to `Mesh_DrawGlow` |
| 0x91 | u8 | state | bit 0: the world matrix has been computed at least once |
| 0x92 | u8 | slotCount | number of drawable slots |
| 0x93 | u8 | slot | the slot drawn (0 after `Frame_Init`) |
| 0x94 | ptr | player | animation player (0x20 bytes, below) or 0 |
| 0x98 | ptr | box | box record (0x90 bytes, below) or 0 |
| 0x9C | ptr | slots | array of `slotCount` drawable addresses (mesh or patch mesh; 0 allowed) or 0. In stored data an entry is 0xFF000000 + index into a table, or an offset |

Frame flags (`flags`, 0x8C):

| Bits | Meaning |
|------|---------|
| 0–9 (0x3FF) | frame id (looked up by `FrameList_FindById`, compared with `hiddenFrameId`) |
| 0x400 | queued draws of this frame go in pass 4 |
| 0x8000 | draw with `Mesh_DrawGlow` (cleared by `Frame_Init` and `Frame_Load`) |
| 0x10000 | visible |
| 0x20000 | when drawn faded, use `Lights_WriteAllOff` instead of `Lights_WriteAmbientAlpha`, and drop this bit from the flags handed to the draw |
| 0x100000, 0x08000000 | either bit: the world matrix is a plain copy of the parent's world matrix |
| 0x800000 | the box's far distance is handed to the view test (set by `Frame_SetFadeFar`) |
| 0x01000000 | the frame has a box |
| 0x02000000 | when the frame's draw result lacks bit 3 (not visible), its children are not drawn |
| 28–30 (0x70000000) | kind: 1 or 4 mesh, 2 patch mesh, 3 shadow-volume mesh; other values draw nothing |
| 31 | kept as given |

### Box record (0x90 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | 8 × f32[4] | the 8 corner points (x, y, z, w) |
| 0x80 | f32 | far distance: fully faded beyond it; values below 1.0 mean 500.0 for the fade |
| 0x84 | f32 | fade start distance: fully opaque up to it; ≤ 0 disables fading |

### Animation player (0x20 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | anim | animation, or 0 (no playback) |
| 0x04 | u16 | track | track index |
| 0x06 | u16 | end | end frame |
| 0x08 | u16 | — | set to 0 by `Frame_Init` |
| 0x0A | u16 | mode | bit 1 (0x2) playing; bit 2 (0x4) loop; bit 3 (0x8) ping-pong; bit 12 (0x1000) ping-pong going forward; bit 13 (0x2000) playing backwards |
| 0x0C | u16 | start | start frame |
| 0x0E | u16 | end2 | second end frame (playback stops at the lower of `end` and `end2`; `Frame_Init` sets it to `end`) |
| 0x10 | f32 | time | current time in frames |
| 0x14 | f32 | value | a scalar (opacity, 0..1) set from the track's curve; 1.0 after `Frame_Init` |
| 0x18 | u16 | loopStart | time a looping player jumps back to |

### Containers

| Name | Layout |
|------|--------|
| material set (0x10 bytes allocated) | u32 `count`, ptr `items` (array of `count` material addresses), 8 bytes not used |
| frame list (0x10 bytes allocated) | u32 `count`, ptr `items` (array of `count` frame addresses), 8 bytes not used |
| font set | u32 `count`, ptr `items` (array of `count` font faces of 0x54 bytes, not pointers) |

Font face fields used here (see [ini-glow-font.md](ini-glow-font.md)): 0x34 u32 `codeCount`, 0x50 ptr to the
character map (one s16 glyph index per code). The rest belongs to `FontFace_Release` and
`FontFace_Relocate` (outside this page); the face owns four
materials at 0x40–0x4C.

### Draw queue

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| queueBuffer | ptr | 0 | array of `queueCapacity` queue records |
| queueCapacity | s32 | 0 | |
| queueCount | s32 | 0 | records in use |
| queueing | u8 | 0 | 1: `Frame_Draw` adds to the queue instead of drawing |

Queue record (0x18 bytes):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | frame |
| 0x04 | u16 | pass bits: 1 opaque, 2 translucent, 4 frame flag 0x400 |
| 0x06 | u16 | tag (the `tag` given to `Frame_Draw`) |
| 0x08 | u32 | the frame's flags AND 0x8FFFFFFF, plus 0x80000 when `alpha` < 255 |
| 0x0C | u32 | sort key: the frame's slot 0 (address), or 0 when it has no slots |
| 0x10 | u32 | view test result |
| 0x14 | u32 | alpha |

### Other globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| singleLayerMaterials | u8 | 0 | 1: `MaterialSet_Unpack` turns a second texture layer into the specular flag instead of a second material |
| compileMaterials | u8 | 1 | `Model_Unpack` compiles the materials when set. This is the global called `modelOptionC?` on [startup.md](startup.md) |
| frameDrawMask | u32 | 0xFFFFFFFF | a frame is drawn only if its flags AND this are not 0 |
| patchDetail | s32 | 1 | selects the patch subdivision (see `Frame_Draw`) |
| hiddenFrameId | s32 | 0 | when not 0, frames with this id are not drawn |
| animFrameStep | f32 | | animation frames to advance per game frame (written by the frame-rate code, outside this page) |
| mainView | ptr | | the main view ([states.md](states.md)) |

### Material record of chunk 3 (read through accessors)

`MaterialSet_Unpack` reads its chunk through accessors outside this page.
Record `i` starts at chunk + 0x10 + `i` × 100; `layer` is 0 or 1.

| Accessor | Field |
|----------|-------|
| `MatRec_Red?(r, i, layer)`, `MatRec_Green?`, `MatRec_Blue?`, `MatRec_Alpha?` | f32 at 0x20, 0x24, 0x28, 0x2C + 16 × `layer` |
| `MatRec_Specular?(r, i)`, `MatRec_Shininess?`, `MatRec_Byte42?` | u8 at 0x40, 0x41, 0x42 |
| `MatRec_IsGlobalTexture?(r, i, layer)` | 1 if the byte at 0x45 + `layer` is `i` (0x69), else 0 |
| `MatRec_Id?(r, i)` | u8 at 0x47 |
| `MatRec_TextureIndex?(r, i, layer)` | s32 at 0x48 + 4 × `layer`; −1 = no texture |
| `MatRec_EffectRate?(r, i)`, `MatRec_EffectRate2?(r, i)` | f32 at 0x5C, 0x60 |

The chunk's first u32 is the record count.

### Functions outside this page (provisional names)

| Name | What it does (as far as used here) |
|------|-----------------------------------|
| `Reader_FindChunk?(reader, type)` | in-memory reader (mode 2): address of the chunk of that type, or 0 |
| `Reader_ReadChunk?(reader, type, fromEnd)` | file reader (mode 1): reads the chunk into a new heap block (from the end of the heap when `fromEnd`), or 0 |
| `Reader_Finish?(reader)` | ends the reader's chunk reading |
| `Reader_Open?`, `Reader_Close?` | the chunk-record reader of [meshes.md](meshes.md) |
| `TextureSet_Unpack?`, `TextureSet_Load?(set, base)`, `TextureSet_Free?`, `TextureSet_StoredSize?`, `TextureSet_Store?(set, out, base)` | texture set functions |
| `TextureSet_GetGlobal?()` | the global texture set, or 0 |
| `TextureSet_GetGlobalItem?(index)` | item `index` of the global texture set; 0 if there is none or the index (unsigned) is not below its count |
| `NodeList_Build(list, chunk, meshes, patches, records68, anim)`, `NodeList_Relocate(list, base, 0, 0, 0)`, `NodeList_Pack(list, out, base)` | frame list builders |
| `Records68_Build?`, `Records68_Load?(set, base, 0)`, `Records68_Free?` | the model's 0x20 set |
| `Lighting_Load`, `Lighting_Apply(rig, textures)`, `Lighting_Forget` | the model's 0x24 set-up |
| `FontFace_Release(record)`, `FontFace_Relocate(record, base, t0, t1, t2, t3)` | font face helpers |
| `View_TestBox?(view, points, count, matrix, distanceOut, far)` | tests transformed points against the view; writes a distance; returns flag bits: 0x8 visible, 0x10 near, 0x20 and 0x40 detail hints, 0x100 shadow allowed |
| `Lib_QSort?(base, count, size, compare)` | the C library sort |
| `Reloc_Register?(address, offset)`, `Reloc_Lookup?(address)` | the save-time pointer table ([platform.md](platform.md)) |

## Functions

### FontFace_GlyphIndex (record, index) -> value

Original: func_08993210

- **Description:** looks up the glyph index of a character code.
- **Inputs:** `record`, a font face; `index`, u32 character code.
- **Output:** s32: the entry sign-extended, or −1.
- **Behaviour:**
  1. If `index` < `codeCount` (unsigned), return the s16 at
     the character map + 2 × `index`; otherwise return −1.

### FontSet_Free (set)

Original: func_08993240

- **Description:** frees a font set's records and array.
- **Reads / changes:** `set`; heap.
- **Behaviour:**
  1. If `items` is not 0: for `i` from 0 while `i` < `count` (u32,
     re-read each pass), `FontFace_Release(items + i × 0x54)`; then
     `Heap_Free(address of items)`.
  2. Set `count` to 0 and `items` to 0.

### FontSet_Relocate (set, base, textures)

Original: func_089932BC

- **Description:** turns a font set's offsets into addresses and gives
  each record the first four textures of a texture set.
- **Inputs:** `set`; `base`, u32; `textures`, a texture set (`count`,
  `items`).
- **Behaviour:**
  1. Read `set.count` once (`n`).
  2. If `items` is not 0, add `base` to it.
  3. For `k` from 0 to 3: `t[k]` = `textures.items[k]` if `k` <
     `textures.count` (unsigned), else 0.
  4. If `n` > 0: for `i` from 0, `FontFace_Relocate(items + i ×
     0x54, base, t[0], t[1], t[2], t[3])`, continuing while `i` + 1 <
     `count` (re-read after each call, unsigned).

### FontSet_Get (set, index) -> record

Original: func_089933A8

- **Output:** `items` + `index` × 0x54 (no range check).

### MaterialSet_Free (set)

Original: func_089933C4

- **Behaviour:**
  1. If `items` is not 0: for each `i` while `i` < `count` (re-read):
     `Material_Release(items[i])`, then `Heap_Free(address of items[i])`.
     Then `Heap_Free(address of items)`.
  2. Set `count` to 0 (always).

### MaterialSet_FindById (set, id) -> material

Original: func_0899344C

- **Output:** the first material (in array order) whose u8 at 0x33 equals
  `id` (compared as 32-bit values), or 0. `count` is read once.

### MaterialSet_StoredSize (set) -> bytes

Original: func_08993494

- **Output:** u32: align16(`count` × 4 + 0x10 + the sum of
  `Material_SavedSize(items[i])` over all materials in order).

### MaterialSet_Store (set, out, base) -> end

Original: func_08993528

- **Description:** writes a material set into a save image.
- **Behaviour:**
  1. `Lib_MemCopy(out, set, 0x10)`. Set `out.items` to (`out` + 0x10) −
     `base`.
  2. `p` = `out` + 0x10 + `count` × 4.
  3. For each `i` (count re-read): `p` = `Material_Save(items[i], p,
     base)`; then the u32 at `out` + 0x10 + 4 × `i` =
     `Reloc_Lookup?(items[i])`.
  4. Return align16(`p`).

### MaterialSet_Load (set, base, textureTable)

Original: func_08993610

- **Description:** fixes up a stored material set.
- **Behaviour:** if `items` is 0, do nothing. Otherwise add `base` to
  `items`; for each `i` (count re-read): add `base` to `items[i]`, then
  `Material_Load(items[i], base, textureTable)`.

### MaterialSet_CompileAll (set)

Original: func_089936BC

- **Behaviour:** `Material_Compile(items[i])` for each `i` while `i` <
  `count` (re-read).

### MaterialSet_Unpack (set, chunk, textures)

Original: func_08993724

- **Description:** builds a material set from a model file's material
  chunk (type 3). A record with a second texture layer gives a second,
  additive material stored after all first-layer materials.
- **Inputs:** `set`, a 0x10-byte set; `chunk`; `textures`, the model's
  texture set or 0.
- **Reads / changes:** `singleLayerMaterials`; writes `set`, new
  materials; may write bytes 0x14 and 0x18 of textures.
- **Behaviour:**
  1. `Reader_Open?(reader, chunk)`. `n` = the chunk's first u32.
  2. If `n` is 0: `set.count` = 0, `Reader_Close?(reader, 0)`, return
     (`items` is left as it was).
  3. `extra` = 0. If `singleLayerMaterials` is 0 and `textures` is not 0,
     `extra` = the number of records `i` < `n` with
     `MatRec_TextureIndex?(reader, i, 1)` ≠ −1.
  4. `set.count` = `n` + `extra`; `set.items` = `Mem_Alloc((n + extra) ×
     4)`. `k` = `n` (next slot for a second-layer material).
  5. For `i` from 0 while `i` < `n`, **[exact]** in this order:
     1. `tex0` = `MatRec_TextureIndex?(reader, i, 0)`; `tex1` = the same
        for layer 1.
     2. `m` = `Mem_Alloc(0x3C)`; `items[i]` = `m`; `Material_Init(m)`.
     3. Colour: for layer 0 read red, green, blue, alpha (that order);
        each byte is the f32 × 255.0 truncated toward zero to s32, low 8
        bits kept. Then `MatRec_Id?` is read. Store the id in byte 0x33
        and the colour `alpha` << 24 | `blue` << 16 | `green` << 8 |
        `red` at 0x04.
     4. Byte 0x24 = `MatRec_Specular?`, 0x25 = `MatRec_Shininess?`, 0x26 =
        `MatRec_Byte42?`.
     5. If `tex0` ≠ −1:
        1. If `MatRec_IsGlobalTexture?(reader, i, 0)`:
           `Material_SetTexture(m, TextureSet_GetGlobalItem?(tex0))`.
           Otherwise, if `textures` is not 0:
           `Material_SetTexture(m, textures.items[tex0])` when `tex0` <
           `textures.count` (unsigned), else with 0. (No call when
           `textures` is 0.)
        2. `a` = `MatRec_EffectRate?`, `b` = `MatRec_EffectRate2?`. If `a`
           < 1.0 or `b` < 1.0: `Material_SetupTexEffect(m, a)` (the
           original also hands over `b`, which that entry ignores).
     6. If `tex1` ≠ −1:
        - If `singleLayerMaterials` is set: set bit 1 of `m`'s byte 0x11;
          if `m`'s byte 0x24 is 0, set it to 255 and byte 0x25 to 0x18.
        - Otherwise:
          1. `m2` = `Mem_Alloc(0x3C)`; `items[k]` = `m2`; `k` += 1.
          2. Texture `t`: if `MatRec_IsGlobalTexture?(reader, i, 1)`,
             `TextureSet_GetGlobalItem?(tex1)`; else if `textures` is not
             0, `textures.items[tex1]` when `tex1` < `textures.count`,
             else 0; else see **[quirk Q-1901]**.
          3. `Material_Init(m2)`; `Material_SetTexture(m2, t)`;
             `Material_SetBlendFunc(m2, 0, 10, 10, 0xFFFFFF, 0xFFFFFF)`;
             `m2` byte 0x11 = 1.
          4. `m2` colour from layer 1 as in step 3 (red, green, blue, alpha
             read in that order; no id).
          5. If `t` is not 0: texture byte 0x14 = 0, byte 0x18 = 2.
          6. Set bit 1 of `m`'s byte 0x11; if `m`'s byte 0x24 is 0, set it
             to 255 and byte 0x25 to 0x18.
  6. `Reader_Close?(reader, 0)`.

### Model_GetChunk (model, reader, type, inMemory) -> chunk

Original: func_08993C80

- **Behaviour:** `model` is not used. If `inMemory` (u8) is 0, return
  `Reader_ReadChunk?(reader, type, 1)`; otherwise
  `Reader_FindChunk?(reader, type)`.

### Model_DropChunk (model, chunk, inMemory)

Original: func_08993CCC

- **Behaviour:** if `inMemory` (u8) is 0, free the chunk: `Heap_Free` on
  a local copy of `chunk` (the caller's variable is not cleared).

### Model_Free (model)

Original: func_08993CF4

- **Description:** frees everything a model owns (not the model object).
- **Behaviour:** if bit 2 of `flags` is set, do nothing. Otherwise, in
  this order, for each field that is not 0, call the free function and then
  `Heap_Free(address of the field)`:
  `textures` (`TextureSet_Free?`), `materials` (`MaterialSet_Free`),
  `lightRig` (`Lighting_Forget`), `records68` (`Records68_Free?`), `meshes`
  (`MeshSet_Free`), `patches` (`PatchSet_Free`), `frames`
  (`FrameList_Free`), `nodes` (`Nodes_Free`), `skins` (`SkinSet_Free`),
  `skinMeshes` (`SkinMeshSet_Free`), `root` (`Frame_Free`), `anim`
  (`Anim_Free`).

### Model_Update (model)

Original: func_08993E7C

- **Behaviour:**
  1. If `root` is not 0, `Frame_UpdateTree(root, 0)`; else if `frames` is
     not 0, `FrameList_UpdateAll(frames)`.
  2. If `nodes` is not 0, `Nodes_Update(nodes)`.

### Model_Draw (model)

Original: func_08993EE0

- **Behaviour:**
  1. If `root` is not 0, `Frame_DrawTree(root, 0)`; else if `frames` is
     not 0, `FrameList_DrawRoots(frames, 0)`.
  2. If `skins` is not 0: `SkinSet_Draw(skins, nodes, root)` (`root` may
     be 0; `root` and `nodes` re-read).
  3. If `skinMeshes` is not 0: `SkinMeshSet_Draw(skinMeshes, nodes, root,
     0)`.

### Model_ApplyPose (model, target)

Original: func_08993FB0

- **Behaviour:** if `nodes` is not 0, `Nodes_ApplyPose(nodes, target)`.

### Model_SavedSize (model) -> bytes

Original: func_08993FE4

- **Output:** u32: 0x40, plus `FrameList_SavedSize(frames)` if `frames`
  is not 0, plus `Nodes_SavedSize(nodes)` if `nodes` is not 0, plus 0xA0 if
  `root` is not 0.

### Model_Save (model, out) -> end

Original: func_08994050

- **Description:** makes a copy of a model that has its own frames, root
  and nodes (so it can be posed separately) and shares everything else.
- **Behaviour:**
  1. Copy the 15 words 0x00–0x38 of `model` to `out`. `p` = align16(`out`
     + 0x3C).
  2. If `model.root` is not 0: `out.root` = `p`; `p` += 0xA0;
     `Frame_Init(out.root, none, none, 0x10000, 0, 0, 0)`. Otherwise
     `out.root` = 0.
  3. If `model.frames` is not 0: `out.frames` = `p`; `p` =
     `FrameList_Save(model.frames, p, model.root, out.root)`. Otherwise 0.
  4. If `model.nodes` is not 0: `out.nodes` = `p`; `p` =
     `Nodes_Save(model.nodes, p)`. Otherwise 0.
  5. Set bit 2 of `out.flags`. Return `p`.

### Model_FreeRoot (model)

Original: func_089941C8

- **Behaviour:** if `root` is not 0, `Frame_Free(root)` then
  `Heap_Free(address of root)`.

### Model_StoredSize (model) -> bytes

Original: func_08994204

- **Output:** u32: 0x40, plus `TextureSet_StoredSize?(textures)` if set,
  plus `MaterialSet_StoredSize(materials)` if set, plus
  `MeshSet_SavedSize(meshes)` if set, plus `FrameList_StoredSize(frames)`
  if set, plus 0xA0 if `root` is set. The other parts add nothing
  **[quirk Q-1903]**.

### Model_Unpack (model, reader, makeRoot, applyLights)

Original: func_08994308

- **Description:** builds a model object from a packed model file.
- **Inputs:** `model`, a 0x3C-byte object; `reader`, the packed-file
  reader (its u32 at 0x10 is its mode: 2 = data in memory); `makeRoot`,
  `applyLights`, u8.
- **Reads / changes:** `compileMaterials`; writes the whole model.
- **Behaviour:** `inMemory` = 1 if the reader's mode is 2, else 0. Every
  "get" below is `Model_GetChunk(model, reader, type, inMemory)` and every
  "drop" `Model_DropChunk(model, chunk, inMemory)`. **[exact]** order:
  1. Set `flags`, `root`, `textures`, `materials`, `frames`, `meshes`,
     `patches`, `nodes`, `records68`, `lightRig`, `anim`, `skins` and
     `skinMeshes` to 0 (0x30 and 0x34 are left alone).
  2. Get type 6; if found: `textures` = `Mem_Alloc(0x10)`;
     `TextureSet_Unpack?(textures, chunk)`; drop.
  3. Get type 3; if found: `materials` = `Mem_Alloc(0x10)`;
     `MaterialSet_Unpack(materials, chunk, textures)`; if its `count` is 0,
     `Heap_Free(address of materials)`; drop.
  4. Get type 0x50; if found: `records68` = `Mem_Alloc(8)`;
     `Records68_Build?(records68, chunk)`; drop.
  5. Get type 7; if found: `meshes` = `Mem_Alloc(0x10)`;
     `MeshSet_Unpack(meshes, chunk, materials, 0)`; if its `count` is 0,
     `Heap_Free(address of meshes)`; drop.
  6. Get type 0x23; if found: `patches` = `Mem_Alloc(0x10)`;
     `PatchSet_Unpack(patches, chunk, materials, 0)`; drop.
  7. Get type 0xB; if found: get type 0x53 (`events`, may be 0), then type
     0x56 (`curves`, may be 0); `anim` = `Mem_Alloc(0x20)`;
     `Anim_Build(anim, chunk, curves, events, 0)`; drop the 0xB chunk;
     if `events` is not 0, drop it. `curves` is never dropped
     **[quirk Q-1900]**.
  8. Get type 1; if found: `frames` = `Mem_Alloc(0x10)`;
     `NodeList_Build(frames, chunk, meshes, patches, records68, anim)`;
     drop.
  9. Get type 0x10; if found: `nodes` = `Mem_Alloc(0x10)`;
     `Nodes_Load(nodes, chunk)`; drop.
  10. Get type 9; if found: `skins` = `Mem_Alloc(0x10)`;
      `SkinSet_Unpack(skins, chunk, materials)` (the original also hands
      over `nodes`); drop.
  11. Get type 0xA; if found: `skinMeshes` = `Mem_Alloc(0x10)`;
      `SkinMeshSet_Unpack(skinMeshes, chunk, materials)`; drop.
  12. Get type 0x51; if found: `lightRig` = `Mem_Alloc(0x84)`;
      `Lighting_Load(lightRig, chunk)`; if `applyLights`,
      `Lighting_Apply(lightRig, textures)`; drop.
  13. If `materials` is not 0 and `compileMaterials` is not 0:
      `MaterialSet_CompileAll(materials)`.
  14. If `makeRoot`: `root` = `Heap_Alloc(16, 0xA0)`; `Frame_Init(root,
      none, none, 0x10000, 0, 0, 0)`; if `frames` is not 0,
      `FrameList_AttachRoots(frames, root)`. Otherwise `root` = 0.
  15. If not `inMemory`, `Reader_Finish?(reader)`.

### Model_Fixup (model, unused, base, makeRoot, applyLights)

Original: func_0899480C

- **Description:** turns a stored model (offsets from `base`) into a
  usable one in place.
- **Inputs:** `model`; the second input is not used; `base`, u32;
  `makeRoot`, `applyLights`, u8.
- **Behaviour:** for each field below, only if it is not 0, in this
  order:
  1. `textures` += `base`; `TextureSet_Load?(textures, base)`.
  2. `materials`: `table` = 0; if `TextureSet_GetGlobal?()` is not 0,
     `table` = the `items` of `TextureSet_GetGlobal?()` (called again).
     Then `materials` += `base`; `MaterialSet_Load(materials, base,
     table)` **[quirk Q-1908]**.
  3. `meshes` += `base`; `MeshSet_Load(meshes, base, 0)`.
  4. `patches` += `base`; `PatchSet_Relocate(patches, base, 0)`.
  5. `frames` += `base`; `NodeList_Relocate(frames, base, 0, 0, 0)`.
  6. `nodes` += `base`; `Nodes_Relocate(nodes, base)`.
  7. `skinMeshes` += `base`; `SkinMeshSet_Load(skinMeshes, base, 0)`.
  8. `records68` += `base`; `Records68_Load?(records68, base, 0)`.
  9. `lightRig` += `base`; `Empty_129(lightRig, base)`; if
     `applyLights`, `Lighting_Apply(lightRig, textures)`.
  10. `anim` += `base`; `Anim_Relocate(anim, base)`.
  11. `skins` += `base` (nothing else).
  12. Root: as `Model_Unpack` step 14.

### Model_Store (model, out, base) -> end

Original: func_08994A2C

- **Description:** writes a model into a save image with offsets from
  `base`.
- **Behaviour:**
  1. `Lib_MemCopy(out, model, 0x3C)`; `p` = align16(`out` + 0x3C).
  2. If `textures`: `out.textures` = `p` − `base`; `p` =
     `TextureSet_Store?(textures, p, base)`.
  3. If `materials`: `out.materials` = `p` − `base`; `p` =
     `MaterialSet_Store(materials, p, base)`.
  4. If `meshes`: `out.meshes` = `p` − `base`; `p` =
     `MeshSet_Save(meshes, p, base)`.
  5. If `patches`: `out.patches` = `p` − `base` (no data written).
  6. If `frames`: `out.frames` = `p` − `base`; `p` =
     `NodeList_Pack(frames, p, base)`.
  7. For `nodes`, `skinMeshes`, `records68`, `lightRig`, `anim`, `skins`
     in this order: if set, the field in `out` = `p` − `base` (no data).
  8. If `root`: `out.root` = `p` − `base`; `p` += 0xA0 (nothing written
     there). **[quirk Q-1903]**
  9. Return `p`.

### ModelPack_Free (pack)

Original: func_08994BC0

- **Behaviour:** if `hasRoots` is not 0, `Model_FreeRoot(entries[i])` for
  each `i` while `i` < `count` (re-read). Then `entries` = 0 and `count`
  = 0.

### ModelPack_Fixup (pack, makeRoot, applyLights, compile)

Original: func_08994C38

- **Description:** fixes up every model of a stored pack in place.
- **Inputs:** u8 `makeRoot`, `applyLights`, `compile`.
- **Behaviour:**
  1. `entries` += address of `pack`.
  2. For `i` while `i` < `count` (re-read): `entries[i]` += address of
     `pack`; `m` = `entries[i]`; `Model_Fixup(m, m, m, makeRoot,
     applyLights)` (each model's offsets are from its own start); then
     `compileMaterials` = `compile`. (With no models the global is not
     written.)
  3. `hasRoots` = `makeRoot`; byte 0x0C = 0.

### ModelPack_Get (pack, index) -> model

Original: func_08994D0C

- **Output:** `entries[index]` (no range check).

### DrawQueue_Compare (a, b) -> order

Original: func_08994D20

- **Output:** s32: −1 if the sort key (u32 at 0x0C) of `a` is below that
  of `b` (unsigned), 1 if above, 0 if equal.

### Frame_SetBox (frame, corners)

Original: func_08994D60

- **Description:** gives a frame a box from 8 corner points.
- **Behaviour:**
  1. If `corners` is 0, do nothing.
  2. If `box` is 0, `box` = `Heap_Alloc(16, 0x90)` (its distances are not
     initialised, see **[quirk Q-1904]**). In both cases set flag
     0x01000000.
  3. Copy the 8 × 16 bytes of `corners` into the box.

### Frame_SetFadeFar (frame, distance)

Original: func_08994E1C

- **Behaviour:** if `box` is 0 do nothing. If `distance` ≤ 0.0 is false
  (NaN counts as above): box far distance = `distance`, set flag
  0x800000. Otherwise far distance = 0.0, clear flag 0x800000.

### Frame_SetFadeStart (frame, distance)

Original: func_08994E74

- **Behaviour:** if `box` is not 0, its fade start distance = `distance`.

### Frame_Init (frame, matrix, parent, flags, slotCount, kind, withPlayer)

Original: func_08994E8C

- **Description:** sets up a frame.
- **Inputs:** `matrix`, 64 bytes or none; `parent`, frame or none;
  `flags`, u32; `slotCount`, s32; `kind`, s32; `withPlayer`, u8.
- **Behaviour:**
  1. If `matrix` is given, copy it into `local` and `world`; otherwise
     `Matrix_Identity(local)`, `Matrix_Identity(world)`.
  2. `parent` field = `parent`; `next` = 0; `child` = 0; `state` = 0;
     `glowLevel` = 0.
  3. Frame `flags` = (`flags` AND 0x8FFFFFFF AND NOT 0x8000) OR ((`kind` <<
     28) AND 0x70000000).
  4. `slotCount` = `slotCount` (low 8 bits). If `slotCount` (s32) > 0,
     `slots` = `Mem_Alloc(slotCount × 4)` (contents not initialised),
     else 0. `slot` = 0.
  5. If `flags` has 0x01000000: `box` = `Heap_Alloc(16, 0x90)` (not
     initialised, Q-1904); else 0.
  6. If `withPlayer`: `player` = `Heap_Alloc(16, 0x20)` with `anim` = 0,
     `end` = 0, `time` = 0.0, 0x08 = 0, `mode` = 0, `value` = 1.0,
     `start` = 0, `loopStart` = 0, `end2` = `end` (0); `track` is not
     set. Otherwise `player` = 0.
  7. If `parent` is given, `Frame_AddChild(parent, frame)`.

### Frame_Free (frame)

Original: func_089951C0

- **Behaviour:** if `box` is set, `Heap_Free(address of box)`; if
  `player` is set, `Heap_Free(address of player)`; if `slots` is set, free
  it and set `slots` to 0. Links are not touched.

### Frame_AddChild (parent, child)

Original: func_08995224

- **Behaviour:** `child.parent` = `parent`. If `parent.child` is 0:
  `child.next` = 0 (the old, empty `parent.child`) and `parent.child` =
  `child`. Otherwise walk `next` from `parent.child` to the last child;
  its `next` = `child`; `child.next` = 0.

### Frame_GetChild (frame, index) -> child

Original: func_08995274

- **Output:** the child at position `index` (0 = first) along the `next`
  links, or 0 if there are fewer children (or `index` is negative).

### Frame_RemoveChild (frame, index)

Original: func_089952A4

- **Behaviour:** `c` = `Frame_GetChild(frame, index)`. If `c` is not 0:
  if `index` is 0, `frame.child` = `c.next`; otherwise
  `Frame_GetChild(frame, index − 1).next` = `c.next`. Then `c.next` = 0,
  `c.parent` = 0.

### Frame_Update (frame)

Original: func_08995318

- **Description:** advances the frame's animation player and computes its
  world matrix.
- **Reads / changes:** `animFrameStep`; the player; `local`, `world`,
  `state`.
- **Behaviour:**
  1. If `player` is set, its `anim` is set and `mode` has bit 1
     (playing), with `s` = `animFrameStep` and the u16 fields converted
     exactly to f32 **[exact]**:
     - Backwards (bit 13 set): `time` = `time` − `s` (stored). If `time`
       ≤ `start` or `time` ≤ 0.0: clear bit 13, set bit 12; then if bit 3
       (ping-pong) is set, `time` = `time` + `s` (stored); otherwise clear
       bit 1 and `time` = `start`.
     - Forwards: `time` = `time` + `s` (stored). If not (`time` < `end`)
       or not (`time` < `end2`): if bit 3 is set, clear bit 12, `time` =
       `time` − `s`, set bit 13; else if bit 2 (loop) is set, `time` =
       `loopStart`; else `time` = `end2` and clear bit 1.
     - Then `Anim_SampleTrackMatrix(anim, local, track, time)`; `v` = 1.0;
       if `Anim_SampleCurve(anim, track, address of v, time)` is not 0,
       `Frame_SetAnimValueTree(frame, v)`. (`time` is the stored value.)
  2. World matrix: if `parent` is 0, copy `local` into `world`. Else if
     the frame's flags have 0x08100000 (either bit), copy the parent's
     `world` into `world`. Otherwise `Matrix_Multiply(world, parent's
     world, local)`.
  3. Set bit 0 of `state`.

### Frame_DrawTree (frame, tag)

Original: func_089956EC

- **Behaviour:** `r` = `Frame_Draw(frame, tag, 0, 0, 255)`. If `r` has
  bit 3, or the frame's flags (read after the draw) lack 0x02000000: for
  each child along the `next` links, `Frame_DrawTree(child, tag)`.

### Frame_UpdateTree (frame, option)

Original: func_08995774

- **Behaviour:** `Frame_Update(frame)`; then `Frame_UpdateTree(child,
  option)` for each child in order (`option`, u8, is only passed on).

### Frame_SetAnimValueTree (frame, value)

Original: func_089957D0

- **Behaviour:** if `player` is set, its `value` = `value`. Then the same
  for every child, recursively, in order.

### Frame_SetVisible (frame, on)

Original: func_08995830

- **Behaviour:** if `on` (u8) is not 0 set flag 0x10000, else clear it.

### Frame_SetVisibleTree (frame, on)

Original: func_08995864

- **Behaviour:** `Frame_SetVisible`'s effect on `frame`, then
  `Frame_SetVisibleTree(child, on)` for each child in order.

### DrawQueue_Init (capacity)

Original: func_089958E0

- **Behaviour:** `queueBuffer` = `Mem_Alloc(capacity × 0x18)`;
  `queueCapacity` = `capacity`; `queueCount` = 0.

### DrawQueue_Shutdown ()

Original: func_08995928

- **Behaviour:** if `queueBuffer` is set, `Heap_Free(address of
  queueBuffer)`. `queueCapacity` = 0, `queueCount` = 0.

### DrawQueue_Clear ()

Original: func_08995964

- **Behaviour:** `queueCount` = 0.

### DrawQueue_Begin ()

Original: func_08995970

- **Behaviour:** if `queueBuffer` is set: `DrawQueue_Clear()`, then
  `queueing` = 1.

### DrawQueue_Add (frame, tag, cull, alpha)

Original: func_089959A8

- **Behaviour:**
  1. Do nothing if `frame` is 0, `queueing` is 0, or `queueCount` ≥
     `queueCapacity` (signed).
  2. Record `queueCount`: frame; tag (low 16 bits); flags = the frame's
     flags AND 0x8FFFFFFF; sort key = `slots[0]` if `slotCount` is not 0,
     else 0; cull = `cull`; pass bits = 0; alpha = `alpha`.
  3. If `alpha` < 255 (unsigned), add 0x80000 to the record's flags.
  4. Pass bits: 4 if the record's flags have 0x400, else 2 if they have
     0x80000, else 1.
  5. `queueCount` += 1.

### DrawQueue_Sort ()

Original: func_08995A94

- **Behaviour:** if `queueBuffer` is set and `queueCount` > 0 (signed):
  `Lib_QSort?(queueBuffer, queueCount, 0x18, DrawQueue_Compare)`.

### DrawQueue_Draw (passMask)

Original: func_08995AE4

- **Description:** replays the queued frame draws of the chosen passes.
- **Inputs:** `passMask`, u16.
- **Behaviour:** if `queueBuffer` is not set, do nothing. Otherwise set
  `queueing` to 0 (and leave it so); for `i` from 0 while `i` <
  `queueCount` (signed, re-read): if the record's pass bits AND
  `passMask` are not 0, `Frame_Draw(record.frame, record.tag, 1,
  record.cull, record.alpha)`.

### DrawQueue_End ()

Original: func_08995BA0

- **Behaviour:** if `queueBuffer` is set: `queueing` = 0, then
  `DrawQueue_Clear()`.

### Frame_StoredSizeEx (frame, extraOut) -> bytes

Original: func_08995BD0

- **Behaviour:** `s` = 0x90 if `box` is set, else 0. If `player` is set,
  `s` = align4(`s`) + 0x20. If `slots` is set, `s` = align4(`s`) +
  `slotCount` × 4. `s` = align16(`s`). If `extraOut` is given, store `s`
  there. Return `s` + 0xA0.

### Frame_Load (frame, base, slotTable, animOverride)

Original: func_08995C60

- **Description:** fixes up a stored frame.
- **Behaviour:**
  1. Add `base` to each of `parent`, `next`, `child`, `box` that is not 0.
  2. If `player` is not 0: `player` += `base`; if the player's `anim` is
     not 0, it becomes `animOverride` if that is not 0, else `anim` +
     `base`.
  3. If `slots` is not 0, add `base`.
  4. For `i` from 0 while `i` < `slotCount`: `v` = `slots[i]`. If (`v`
     AND 0xFF000000) = 0xFF000000: if `slotTable` is not 0, `slots[i]` =
     the u32 at `slotTable` + 4 × (`v` AND 0xFFFFFF) (otherwise left
     alone). Else if `v` is not 0, `slots[i]` = `v` + `base`.
  5. Clear flag 0x8000.

### Frame_StoredSize (frame) -> bytes

Original: func_08995D90

- **Output:** `Frame_StoredSizeEx(frame, none)`.

### Frame_Store (frame, out, base) -> end

Original: func_08995DAC

- **Description:** writes a frame and its attachments into a save image.
- **Behaviour:** `p` = `out`.
  1. If `box`: `Lib_MemCopy(p, box, 0x90)`; `Reloc_Register?(box, p −
     base)`; `p` += 0x90.
  2. If `player`: `Lib_MemCopy(p, player, 0x20)`; `Reloc_Register?(player,
     p − base)`; if the player's `anim` is not 0, the copy's `anim` =
     `Reloc_Lookup?(anim)`; `p` += 0x20.
  3. If `slots`: `Reloc_Register?(slots, p − base)`; for each `i` <
     `slotCount`: write `Reloc_Lookup?(slots[i])` at `p`, `p` += 4.
  4. `p` = align16(`p`). `Lib_MemCopy(p, frame, 0xA0)`. For `parent`,
     `next`, `child`, `box`, `player`, `slots` in this order: if not 0,
     the copy's field = `Reloc_Lookup?(field)`.
  5. `Reloc_Register?(frame, p − base)`. Return `p` + 0xA0.

### Frame_Draw (frame, tag, replay, cullIn, alphaIn) -> result

Original: func_08995F80

- **Description:** draws (or queues) one frame's current slot.
- **Inputs:** `tag`, u32 (only stored in the queue); `replay`, u8: 1 when
  called from `DrawQueue_Draw`; `cullIn`, `alphaIn`, u32, used when
  replaying.
- **Output:** u32: the view test result (0 when not drawn for the reasons
  in steps 1–2 or 6).
- **Reads / changes:** `frameDrawMask`, `hiddenFrameId`, `mainView`,
  `queueing`, `patchDetail`; lighting state.
- **Behaviour:** `f` = the frame's flags, read now.
  1. If `f` AND `frameDrawMask` is 0, return 0.
  2. If `hiddenFrameId` is not 0 and (flags AND 0x3FF) equals it, return 0.
  3. If `replay`: `r` = `cullIn`, `alpha` = `alphaIn`; go to step 6.
  4. `r` = 0x18, `fade` = 255, `alpha` = 255. If `box` is set:
     1. `d` = 0.0; `r` = `View_TestBox?(mainView, box, 8, world, address of
        d, far)` where `far` is the box's far distance if flag 0x800000 is
        set, else 0.0.
     2. If `r` lacks bit 3, return `r`.
     3. **[exact]** `start` = the box's fade start; `limit` = the box's
        far distance, or 500.0 if it is < 1.0. If `start` ≤ 0, or `limit`
        ≤ `start`: no fade. Else if not (`d` ≤ `limit`): `fade` = 0. Else
        if `d` ≤ `start`: no fade. Else `fade` = U(((`limit` − `d`) /
        (`limit` − `start`)) × 255.0), where U converts f32 to u32 by
        truncation (values ≥ 2^31 by subtracting 2^31, truncating, and
        adding 0x80000000).
  5. If `player` is set, `alpha` = U(`value` × 255.0). If `fade` < 255
     (unsigned), `alpha` = (`alpha` × `fade`, low 32 bits) >> 8 (logical).
     **[quirk Q-1906]**
  6. If `slotCount` is 0 or `slots` is 0, return `r`. If `queueing`:
     `DrawQueue_Add(frame, tag, r, alpha)` and return `r`. If `alpha` is
     0, return 0 **[quirk Q-1909]**.
  7. If `alpha` < 255: if the frame's flags have 0x20000, clear 0x20000 in
     `f` and `Lights_WriteAllOff(alpha AND 0xFF)`; else
     `Lights_WriteAmbientAlpha(alpha AND 0xFF)`.
  8. If the frame's flags have 0x10000 and `state` bit 0 is set: `item` =
     `slots[slot]` if `slot` < `slotCount`, else 0; `near` = 1 if `r` has
     bit 4, else 0. By kind (flags bits 28–30):
     - 2: if `item` is not 0: `Gu_PatchDivision(u, v)` with, for
       `patchDetail` 1: (16, 16) if `r` has 0x20, else (8, 8) if `r` has
       0x40, else (4, 4); for `patchDetail` 2: (32, 4) if `r` has 0x20,
       else (4, 4); any other value: (8, 8). Then `PatchMesh_Draw(item,
       world, f, near)`.
     - 1 or 4: if `item` is not 0: if the flags (re-read) have 0x8000,
       `Mesh_DrawGlow(item, world, f, near, glowLevel)`, else
       `Mesh_Draw(item, world, f, near)`.
     - 3: if `r` has 0x100 and `item` is not 0: `ShadowVolume_Add(item,
       world, f, near)`.
  9. If `alpha` < 255, `Lights_Restore()`. Return `r`.

### Pointers_IndexOf (value, array, count) -> index

Original: func_08996584

- **Output:** s32: the first `i` < `count` (signed) with `array[i]` =
  `value`, else −1.

### FrameList_Free (list)

Original: func_089965CC

- **Behaviour:** if `items` is set: for each `i` (count re-read)
  `Frame_Free(items[i])`, `Heap_Free(address of items[i])`; then
  `Heap_Free(address of items)`. `count` = 0 (always).

### FrameList_SavedSize (list) -> bytes

Original: func_08996654

- **Output:** align16(`count` × 4 + 0x10) + `count` × 0xA0.

### FrameList_Save (list, out, oldRoot, newRoot) -> end

Original: func_08996688

- **Description:** copies a frame list with its links redirected to the
  copies; boxes, players and slots stay shared.
- **Behaviour:**
  1. `out.count` = `list.count`; `out.items` = `out` + 0x10; `frames` =
     align16(`out` + 0x10 + 4 × `count`).
  2. For each `i` < `out.count`: `out.items[i]` = `frames` + `i` × 0xA0;
     copy the 0xA0 bytes of `list.items[i]` there.
  3. For each `i` < `out.count`, with `f` = `list.items[i]` and `c` =
     `out.items[i]`:
     - `c.parent` = 0 if `f.parent` is 0; `newRoot` if `f.parent` =
       `oldRoot`; else `out.items[Pointers_IndexOf(f.parent, list.items,
       list.count)]`.
     - `c.next` = 0 if `f.next` is 0, else `out.items[` index of `f.next`
       `]`; `c.child` likewise. **[quirk Q-1902]**
  4. If `oldRoot` is not 0: `newRoot.child` = 0 if `oldRoot.child` is 0,
     else `out.items[` index of `oldRoot.child` `]`.
  5. Return `frames` + `list.count` × 0xA0.

### FrameList_DrawRoots (list, tag)

Original: func_08996910

- **Behaviour:** if `count` is 0, do nothing. `p` = `items[0].parent`. For
  each `i` (count re-read): if `items[i].parent` = `p`,
  `Frame_DrawTree(items[i], tag)`. **[quirk Q-1907]**

### FrameList_UpdateAll (list)

Original: func_089969AC

- **Behaviour:** `Frame_Update(items[i])` for each `i` in list order
  (count re-read). **[quirk Q-1905]**

### FrameList_FindById (list, id) -> frame

Original: func_08996A14

- **Output:** the first frame whose flags AND 0x3FF equal `id`, or 0.
  `count` read once.

### FrameList_IndexOfId (list, id) -> index

Original: func_08996A60

- **Output:** u32: the index of that frame, or 0xFFFFFFFF.

### FrameList_AttachRoots (list, root)

Original: func_08996AAC

- **Behaviour:** for each frame in order whose `parent` is 0:
  `Frame_AddChild(root, frame)`.

### FrameList_StoredSize (list) -> bytes

Original: func_08996B34

- **Output:** u32: `count` × 4 + 0x10, plus (4 − (`count` AND 3)) × 4 when
  `count` AND 3 is not 0, plus `Frame_StoredSize(items[i])` for every
  frame in order.

## Quirks

- **Q-1900 (`Model_Unpack`).** When chunks are read from a file (not in
  memory), the curve chunk (type 0x56) read for the animation is never
  freed: its heap block (taken from the end of the heap) leaks once per
  model with an animation that has curves.
- **Q-1901 (`MaterialSet_Unpack`).** Second-layer materials are counted
  only when `textures` is not 0 but created whenever a record has a
  second texture and `singleLayerMaterials` is 0. With no texture set,
  they are stored past the end of the `items` array (heap overrun) and
  their texture is not looked up: it is the texture chosen for the
  previous second-layer material of this call, or, for the first one, the
  address of `set` itself; if that value is not 0 its bytes 0x14 and 0x18
  are written (0 and 2).
- **Q-1902 (`FrameList_Save`).** A link (parent other than `oldRoot`,
  next or child) to a frame that is not in the list gives index −1, and
  the copy gets the word just before `out.items` (the `out` record's 8
  unused bytes, i.e. its u32 at 0x0C).
- **Q-1903 (`Model_StoredSize`, `Model_Store`).** Patches, nodes, skin
  meshes, `records68`, the light rig, the animation and skins get an
  offset in the stored model but no data and no size; the offset points at
  whatever is written next. The root gets 0xA0 bytes reserved and an
  offset, but nothing is written there. `Model_Fixup` would relocate those
  fields into that unrelated data.
- **Q-1904 (`Frame_Init`, `Frame_SetBox`).** A new box's far and fade
  start distances are not initialised. With the shipped heap settings
  (blocks filled with 0xBC when freed or created) they read as
  0xBCBCBCBC, a small negative float: the far distance counts as 500.0 and
  fading is off, and with flag 0x800000 that value goes to the view test.
  The engine should fill new boxes' distances with the bytes 0xBC.
- **Q-1905 (`FrameList_UpdateAll`).** Frames update in list order; a
  frame listed before its parent uses the parent's world matrix from the
  previous update.
- **Q-1906 (`Frame_Draw` alpha).** Fading uses `>> 8`, so a frame that
  is fading never reaches full alpha through the fade (fade 254 with alpha
  255 gives 253). The player value is not clamped: above 1.0 gives
  alpha > 255 (treated as opaque), a negative value converts to a huge
  u32 (also opaque).
- **Q-1907 (`FrameList_DrawRoots`).** "Roots" are the frames whose parent
  equals the first frame's parent, not frames without a parent.
- **Q-1908 (`Model_Fixup`).** Stored materials' texture indices are
  resolved against the global texture set, not the model's own
  `textures`; with no global set, indexed textures are left unresolved.
- **Q-1909 (`Frame_Draw`).** With alpha 0 it returns 0 instead of the
  view result, so `Frame_DrawTree` skips the children of a fully faded
  frame that has flag 0x02000000.

## Open questions

- Provisional names used: `Reader_FindChunk?`, `Reader_ReadChunk?`,
  `Reader_Finish?`, `TextureSet_*?`, `NodeList_Build`,
  `NodeList_Relocate`, `NodeList_Pack`, `Records68_*?`, `LightRig_*?`,
  `View_TestBox?`, the
  `MatRec_*?` accessors; `Reader_Open?`, `Reader_Close?`, `Reloc_*?`,
  `Lib_QSort?` are reused from other pages.
- What the 0x68-byte `records68` are.
- Exact meaning of `View_TestBox?`'s result bits 0x10, 0x20, 0x40, 0x100.
- `Frame_Store` registers each frame only after looking up its links, so
  links to frames stored later come out as 0 unless `NodeList_Pack`
  handles that (outside this page).
- Whether the second-layer texture bytes 0x14/0x18 are wrap modes.
- Whether any shipped model hits Q-1901 (materials with a second texture
  but no texture chunk) or Q-1903 (stored models with patches/nodes).

## Derived from

The functions named on each entry; the chunk accessors and reader
functions they call (read only to name fields); the initial values of the
globals in the executable's data; [../formats/models.md](../formats/models.md)
for the frame layout seen in the files.
