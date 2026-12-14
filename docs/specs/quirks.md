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
| Q-600 | [gu.md](gu.md#quirks) | The clear colour has no alpha; alpha comes from the stencil. | yes |
| Q-601 | [gu.md](gu.md#quirks) | What a clear covers. | yes |
| Q-602 | [gu.md](gu.md#quirks) | A clear changes the vertex state. | yes |
| Q-603 | [gu.md](gu.md#quirks) | Unmasked fields. | yes |
| Q-604 | [gu.md](gu.md#quirks) | Texture sizes are rounded down to powers of two; 0 breaks the word. | yes |
| Q-605 | [gu.md](gu.md#quirks) | Float parameters keep 24 bits. | yes |
| Q-606 | [gu.md](gu.md#quirks) | Integer halving. | yes |
| Q-607 | [gu.md](gu.md#quirks) | Fog with no distance. | yes |
| Q-608 | [gu.md](gu.md#quirks) | Swapping buffers writes no command. | yes |
| Q-609 | [gu.md](gu.md#quirks) | Enabling a state number above 21. | yes |
| Q-610 | [gu.md](gu.md#quirks) | Matrix shapes. | yes |
| Q-611 | [gu.md](gu.md#quirks) | Default depth buffer. | yes |
| Q-612 | [gu.md](gu.md#quirks) | Mipmap bias range. | yes |
| Q-613 | [gu.md](gu.md#quirks) | Failed finish leaves the list open. | no (PSP only) |
| Q-614 | [gu.md](gu.md#quirks) | Draws without a vertex address continue. | yes |
| Q-700 | [anim-audio.md](anim-audio.md#quirks) | Packed float zero. | yes |
| Q-701 | [anim-audio.md](anim-audio.md#quirks) | Sampling before the first key. | yes |
| Q-702 | [anim-audio.md](anim-audio.md#quirks) | Finish callback argument. | yes |
| Q-703 | [anim-audio.md](anim-audio.md#quirks) | Rates above 44 100 Hz are clamped. | yes |
| Q-704 | [anim-audio.md](anim-audio.md#quirks) | Whole sectors copied for banks. | yes |
| Q-705 | [anim-audio.md](anim-audio.md#quirks) | Loose bank files are not closed. | yes |
| Q-706 | [anim-audio.md](anim-audio.md#quirks) | Paused sounds ignore the volume settings. | yes |
| Q-707 | [anim-audio.md](anim-audio.md#quirks) | Stream without memory. | yes |
| Q-800 | [audio-draw.md](audio-draw.md#quirks) | A sound with both flags 0x2 (speech) and 0x1 starts at the effects volume but every later refresh uses the speech volume, so its volume jumps on the first refresh if the two settings differ. | yes |
| Q-801 | [audio-draw.md](audio-draw.md#quirks) | Only sounds with flag 0x1 are marked for refresh. | yes |
| Q-802 | [audio-draw.md](audio-draw.md#quirks) | When the loose file cannot be opened the sample record has already been taken and is never released; −1 is returned. | yes |
| Q-803 | [audio-draw.md](audio-draw.md#quirks) | When the loose file cannot be opened it returns 0, a valid bank index, and the bank record it took stays in use with no data. | yes |
| Q-804 | [audio-draw.md](audio-draw.md#quirks) | A name missing from the archive gives size 0, so the data size is 0xFFFFFFD0: the allocation fails and the copy of that many bytes would crash the original. | yes |
| Q-805 | [audio-draw.md](audio-draw.md#quirks) | The screen offset, halved colour and camera-origin subtraction are applied to the caller's vertices in place. | yes |
| Q-806 | [audio-draw.md](audio-draw.md#quirks) | Starting a sound whose sample is still fading out on another record takes over that record's voice: the sample is **not** restarted (it continues from where the fading sound is), its volume ramps from the fading sound's current level, and the fading record's callback is never called. | yes |
| Q-807 | [audio-draw.md](audio-draw.md#quirks) | The loop ends as soon as the decoder reports the end of a non-looping stream; the decoded data still in the ring buffer (up to 0x6000 bytes, about 0.1 s) is never played, so the end of win/lose jingles is cut. | yes |
| Q-808 | [audio-draw.md](audio-draw.md#quirks) | The thread is deleted without being stopped; if it is still running the deletion fails silently and the record is marked free while the thread goes on playing. | yes |
| Q-900 | [math.md](math.md#quirks) | Stale fourth component. | yes |
| Q-901 | [math.md](math.md#quirks) | Vector-unit precision. | yes |
| Q-902 | [math.md](math.md#quirks) | Cosine table scale. | yes |
| Q-903 | [math.md](math.md#quirks) | Huge arguments. | yes |
| Q-904 | [math.md](math.md#quirks) | Text to float. | yes |
| Q-905 | [math.md](math.md#quirks) | Load file name not bounded. | no (PSP only) |
| Q-906 | [math.md](math.md#quirks) | Vertex format from polygon 0. | yes |
| Q-907 | [math.md](math.md#quirks) | Batch material not cleared. | yes |
| Q-908 | [math.md](math.md#quirks) | Quadratic solver edge cases. | yes |
| Q-1000 | [meshes.md](meshes.md#quirks) | Quaternion product writes w first. | yes |
| Q-1001 | [meshes.md](meshes.md#quirks) | Slerp of perpendicular quaternions. | yes |
| Q-1002 | [meshes.md](meshes.md#quirks) | Scale maximum carried between records. | yes |
| Q-1003 | [meshes.md](meshes.md#quirks) | Skin index size. | yes |
| Q-1004 | [meshes.md](meshes.md#quirks) | Skin batch numbering. | yes |
| Q-1005 | [meshes.md](meshes.md#quirks) | Skin limits. | yes |
| Q-1006 | [meshes.md](meshes.md#quirks) | Skins are never freed. | yes |
| Q-1007 | [meshes.md](meshes.md#quirks) | Bounds "size" is negative. | yes |
| Q-1008 | [meshes.md](meshes.md#quirks) | Strip winding ignored. | yes |
| Q-1009 | [meshes.md](meshes.md#quirks) | Skin mesh reads its vertex count early. | yes |
| Q-1010 | [meshes.md](meshes.md#quirks) | Null material slots in skin meshes. | yes |
| Q-1011 | [meshes.md](meshes.md#quirks) | Shadow queue limit. | yes |
| Q-1012 | [meshes.md](meshes.md#quirks) | Submeshes without material are invisible. | yes |
| Q-1013 | [meshes.md](meshes.md#quirks) | Morph weight cache. | yes |
| Q-1100 | [physics.md](physics.md#quirks) | Debug overlay draw target ignores its pixel format. | yes |
| Q-1101 | [physics.md](physics.md#quirks) | Compound methods ignore the compound's transform. | yes |
| Q-1102 | [physics.md](physics.md#quirks) | Empty compound bounds. | yes |
| Q-1103 | [physics.md](physics.md#quirks) | Reset origin has an undefined w. | yes |
| Q-1104 | [physics.md](physics.md#quirks) | Failed world allocation. | yes |
| Q-1105 | [physics.md](physics.md#quirks) | World pointer left after shutdown. | yes |
| Q-1106 | [physics.md](physics.md#quirks) | Closest hit uses strict less-than. | yes |
| Q-1107 | [physics.md](physics.md#quirks) | Destroying a loaded compound frees nothing. | yes |
| Q-1108 | [physics.md](physics.md#quirks) | `Body_SetShapeExtents` does not check the shape. | yes |
| Q-1200 | [collision.md](collision.md#quirks) | Handler tables are freed but not cleared. | yes |
| Q-1201 | [collision.md](collision.md#quirks) | Pyramid projection uses the absolute value of a sum. | yes |
| Q-1202 | [collision.md](collision.md#quirks) | Terrain segment method. | yes |
| Q-1203 | [collision.md](collision.md#quirks) | Shapeless bodies always touch. | yes |
| Q-1204 | [collision.md](collision.md#quirks) | Body kinds 0 and ≥ 5 are not relocated. | yes |
| Q-1205 | [collision.md](collision.md#quirks) | Some shape types are not relocated. | yes |
| Q-1206 | [collision.md](collision.md#quirks) | Ground query defaults. | yes |
| Q-1207 | [collision.md](collision.md#quirks) | Pyramid point test reuses the x slope for z. | yes |
| Q-1208 | [collision.md](collision.md#quirks) | Ignored arguments. | yes |
| Q-1209 | [collision.md](collision.md#quirks) | Partly built point matrix. | yes |
| Q-1300 | [shapes.md](shapes.md#quirks) | Steps through the triangle index list 8 bytes per triangle while `RayMesh_Hit` steps 6 bytes over the same kind of shape. | yes |
| Q-1301 | [shapes.md](shapes.md#quirks) | The handlers fill the record inconsistently: the mesh stores the ray parameter at 0x40 and a shape-space point at 0x30; the pyramid base stores a world point at 0x10 and no normal; the pyramid sides a shape-space point and normal at 0x30/0x20; spheres, grid meshes and walls a world point at 0x10 and a normal at 0x00. | yes |
| Q-1302 | [shapes.md](shapes.md#quirks) | Computes `end − start` twice, so the plane tests compare a value with its own absolute value plus a margin; the axis tests project only the start point. | yes |
| Q-1303 | [shapes.md](shapes.md#quirks) | The distance at 0x40 uses the unclamped entry parameter, negative when the ray starts inside the sphere, while the hit point uses the clamped one. | yes |
| Q-1304 | [shapes.md](shapes.md#quirks) | The normal is computed from the last triangle tested in the cell, not from the nearest one that was hit. | yes |
| Q-1305 | [shapes.md](shapes.md#quirks) | Sub-cell indices are compared with the level-0 end cell index; a match stops the sub-level walk early. | yes |
| Q-1306 | [shapes.md](shapes.md#quirks) | When the ray starts outside the mesh's box, the start is moved to the box hit point without checking whether the box was hit; on a miss the point is whatever the record held (unknown stack contents). | yes |
| Q-1307 | [shapes.md](shapes.md#quirks) | A driven body's velocity is set to (previous position − current position) / dt: the opposite of its real velocity. | yes |
| Q-1308 | [shapes.md](shapes.md#quirks) | For spheres that do not move relative to each other, the contact point and normal come from a stack vector that the function never writes; its value is left over from earlier calls. | yes |
| Q-1309 | [shapes.md](shapes.md#quirks) | The shade is the sum of the three vertex values (clamped to 255), not their average. | yes |
| Q-1310 | [shapes.md](shapes.md#quirks) | After drawing a leaf cell's triangles, the loop continues with the same cell, so they are drawn once per remaining level (up to three times). | yes |
| Q-1311 | [shapes.md](shapes.md#quirks) | No range check of the cell coordinates: a point outside the grid reads cell words outside the table. | yes |
| Q-1312 | [shapes.md](shapes.md#quirks) | In the cell search, the shade is stored without the 255 clamp (the clamped value is computed and dropped), and the material left in `materialOut` is that of the last triangle containing the point, not of the chosen one. | yes |
| Q-1400 | [water.md](water.md#quirks) | Pool overflow stops the game. | yes |
| Q-1401 | [water.md](water.md#quirks) | Lone rows are freed from the front. | yes |
| Q-1402 | [water.md](water.md#quirks) | Lone rows overwrite a slot. | yes |
| Q-1403 | [water.md](water.md#quirks) | Last query cell order differs. | yes |
| Q-1404 | [water.md](water.md#quirks) | Saved strips are not copied. | yes |
| Q-1405 | [water.md](water.md#quirks) | Junction list overflow. | yes |
| Q-1406 | [water.md](water.md#quirks) | Mean level of nothing. | yes |
| Q-1407 | [water.md](water.md#quirks) | Probe records from nowhere. | yes |
| Q-1500 | [collision-pairs.md](collision-pairs.md#quirks) | (`ObjectList_Relocate`): objects of kind 4 in a loaded list get the kind-2 class, not the kind-4 class the object factory gives them (kind 3 and kind 0 objects get no class at all). | yes |
| Q-1501 | [collision-pairs.md](collision-pairs.md#quirks) | (`ContactPool_Add`): no check against the pool's capacity; a frame with more contacts than the capacity writes past the array. | yes |
| Q-1502 | [collision-pairs.md](collision-pairs.md#quirks) | (`BoxBox_Overlap`): the nine cross-axis tests pair B's extents with the absolute-rotation entries in the exact pattern of the table (it differs from the textbook test), so some separations are missed or invented. | yes |
| Q-1503 | [collision-pairs.md](collision-pairs.md#quirks) | (`Sap_FixEndpoint`): the upward pass starts at the original index even when the downward pass already moved the endpoint; with equal coordinates it can then swap two unrelated endpoints (and update their pairs and open counts). | yes |
| Q-1504 | [collision-pairs.md](collision-pairs.md#quirks) | (`CylinderCylinder_Overlap`): only the horizontal distance is compared with the radius sum; heights are ignored (the broadphase boxes still have to overlap first). | yes |
| Q-1530 | [collision-pairs.md](collision-pairs.md#quirks) | (`BoxBox_Collide`, edge loops): wherever the edge loops walk the edges along a box's z axis, the original means to visit start corners 2, 3, 6, 7 but its skip from 3 to 6 is followed by the loop's own increment, so it visits **2, 3, 7** and never corner 6 (the corner (c − a + b) − d). | yes |
| Q-1531 | [collision-pairs.md](collision-pairs.md#quirks) | (`BoxBox_Collide`, step 7): when testing A's corners against B's faces, the face on each B axis (positive or negative side) is chosen from the sign of the motion direction expressed in **A's** box space (`dA`), while the ray direction used is −`dB`. | yes |
| Q-1532 | [collision-pairs.md](collision-pairs.md#quirks) | (`BoxBox_Collide`, step 13): the contact point stored in the record has its y replaced by the y of the first box's centre (`matA` row 3), whatever the computed contact point's y was. | yes |
| Q-1550 | [collision-pairs.md](collision-pairs.md#quirks) | `BoxGround_Collide`: the contact normal is the ground normal returned by the height query for corner 7 (the last one asked), not the one under the deepest corner. | yes |
| Q-1551 | [collision-pairs.md](collision-pairs.md#quirks) | `BoxWall_Overlap`: when gathering candidate vertices, the projection on the third flattened box axis is compared with the second axis's extent (`ext1`), not its own. | yes |
| Q-1552 | [collision-pairs.md](collision-pairs.md#quirks) | `BoxWall_Overlap`: a box axis whose X–Z projection is shorter than 0.0001 (e.g. | yes |
| Q-1553 | [collision-pairs.md](collision-pairs.md#quirks) | `BoxCylinder_Collide`: when the cylinder centre is within the rectangle (or on the dividing values where neither side nor end case applies) it returns 0 although `BoxCylinder_Overlap` reported overlap: no contact is made. | yes |
| Q-1554 | [collision-pairs.md](collision-pairs.md#quirks) | Box–cylinder tests use the X–Z plane only: heights are ignored, the box orientation is its forward row flattened, and the contact point is at the box centre's height. | yes |
| Q-1555 | [collision-pairs.md](collision-pairs.md#quirks) | Wall loops run while `i` < `count` − 1 in u32: a wall with 0 vertices would loop about 4 billion times over unrelated memory. | yes |
| Q-1556 | [collision-pairs.md](collision-pairs.md#quirks) | No closing edge: walls are tested as open polylines (edges `i`→`i`+1 only) even when not flagged "open". | yes |
| Q-1557 | [collision-pairs.md](collision-pairs.md#quirks) | `BoxWall_Collide`: the contact point's height is always the box centre's height; a vertex contact uses the wall vertex itself (not displaced). | yes |
| Q-1559 | [collision-pairs.md](collision-pairs.md#quirks) | `BoxWall_Collide` uses the candidate vertex list left in the single shared handler object by the latest `BoxWall_Overlap`; for an open wall, or when Overlap returned early (centre inside), the list is whatever was last gathered (cleared to 0 entries at the start of every closed-wall Overlap; left as is by open-wall Overlaps). | yes |
| Q-1561 | [collision-pairs.md](collision-pairs.md#quirks) | `Edge2D_Intersect`: the parallel test uses the unnormalized dot product against 0.00001; it returns −1.0 and leaves `*sOut` unwritten, so callers must reject `t` ≤ 0 before reading `s` (they do). | yes |
| Q-1575 | [collision-pairs.md](collision-pairs.md#quirks) | `CylinderCylinder_Collide`: the contact point is the centre of cylinder 1 plus `n`·`r1`, where `n` points from cylinder 2 towards cylinder 1, so the point lies on the far side of cylinder 1, not between the two. | yes |
| Q-1576 | [collision-pairs.md](collision-pairs.md#quirks) | `CylinderCylinder_Collide`: the separation direction drops y, so the contact never accounts for height (one cylinder above another still gets a horizontal push). | yes |
| Q-1577 | [collision-pairs.md](collision-pairs.md#quirks) | `CylinderWall_Overlap`, open wall: an edge counts as touching whenever the signed distance to its infinite line is below the radius, including any negative distance (centre behind the line) and any position beyond the edge's ends. | yes |
| Q-1578 | [collision-pairs.md](collision-pairs.md#quirks) | `CylinderWall_Collide`, closed wall: a corner hit sets the depth and normal unconditionally, so a later shallower corner overrides an earlier deeper edge or corner. | yes |
| Q-1579 | [collision-pairs.md](collision-pairs.md#quirks) | `CylinderWall_Collide`: the contact point is the cylinder centre pushed by the depth along the normal (not a point on the wall or on the cylinder surface). | yes |
| Q-1580 | [collision-pairs.md](collision-pairs.md#quirks) | `AabbGeom_DebugDraw` builds a matrix and discards it: kind 3 geoms draw nothing in the debug view. | yes |

New entries are added as the behaviour specs are written.
