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
| Q-1600 | [contacts.md](contacts.md#quirks) | `Contact_Process`: when A is driven and B is not, B is moved by `+vec` (the push-out vector meant for A), i.e. | yes |
| Q-1601 | [contacts.md](contacts.md#quirks) | `ShapeTrigger_Clone`: when the allocation fails, the original still writes 1 to address 0x43 and the group to address 0x38 (a crash on most systems). | yes |
| Q-1602 | [contacts.md](contacts.md#quirks) | `RayBox_Hit`: the hit parameter has no upper limit, so a box beyond the segment's end still reports a hit (the reported distance is then longer than the segment); only faces facing the ray are tested, in the order x, z, y, and a hit exactly on a face edge is missed (strict comparisons). | yes |
| Q-1603 | [contacts.md](contacts.md#quirks) | `CompoundRay_Hit`: `found` is set by any child hit, even one whose distance is not below the best so far; if the first hitting child reports a distance ≥ 100000.0 the hit record receives an unset index, normal and point. | yes |
| Q-1604 | [contacts.md](contacts.md#quirks) | `BodyContact_Solve`: the restitution is always 0.25 (factor −1.25) and no friction is applied; the contact record's friction and restitution are ignored between two dynamic bodies (unlike against static bodies). | yes |
| Q-1605 | [contacts.md](contacts.md#quirks) | `MeshTree_RayWalk`: the whole 0x50-byte local hit record is copied up, but the leaf test writes only 0x40, 0x44 and 0x4C; the other fields of the caller's record get unset values. | yes |
| Q-1606 | [contacts.md](contacts.md#quirks) | `MeshTree_RayHit`: the hit point is the tree-space start plus the **world-space** direction × t, and the distance is world length; both are right only when the tree's matrix is a pure translation of zero (identity). | yes |
| Q-1607 | [contacts.md](contacts.md#quirks) | `Trigger_SaveTo` on a shape trigger saves only the first 0x60 bytes: the shape is not saved and the shape field holds a live address, which relocation would then offset. | yes |
| Q-1608 | [contacts.md](contacts.md#quirks) | The solvers read the joint's contact record without checking it. | yes |
| Q-1610 | [contacts.md](contacts.md#quirks) | `MeshTree_RayWalk`: a split axis other than 1–3 leaves both child boxes equal to the parent's (with `h` not halved) and visits the right child first. | yes |
| Q-1611 | [contacts.md](contacts.md#quirks) | `PairSet_Add`: the peak is updated with the count before the pair is added, so it lags one addition behind. | yes |
| Q-1612 | [contacts.md](contacts.md#quirks) | `MeshLeaf_GetBounds` ignores the matrix rotation and takes the minimum from 0x20 and the maximum from 0x10 (the tree header uses 0x10 as the minimum). | yes |
| Q-1700 | [effects-text.md](effects-text.md#quirks) | Landscape keeps both buffers near a section's centre. | yes |
| Q-1701 | [effects-text.md](effects-text.md#quirks) | Ties favour the second. | yes |
| Q-1702 | [effects-text.md](effects-text.md#quirks) | Last pool position never used. | yes |
| Q-1703 | [effects-text.md](effects-text.md#quirks) | Rebuild leaks and ignores the pool. | yes |
| Q-1704 | [effects-text.md](effects-text.md#quirks) | Stale effect tag. | yes |
| Q-1705 | [effects-text.md](effects-text.md#quirks) | Ignored argument. | yes |
| Q-1706 | [effects-text.md](effects-text.md#quirks) | Wrong ellipsoid test. | yes |
| Q-1707 | [effects-text.md](effects-text.md#quirks) | Font release frees through the texture-set word. | yes |
| Q-1708 | [effects-text.md](effects-text.md#quirks) | Wrap loop hang. | yes |
| Q-1709 | [effects-text.md](effects-text.md#quirks) | White 0xA5. | yes |
| Q-1710 | [effects-text.md](effects-text.md#quirks) | Advance from page 0. | yes |
| Q-1711 | [effects-text.md](effects-text.md#quirks) | Number alignment. | yes |
| Q-1712 | [effects-text.md](effects-text.md#quirks) | More than 8 digits. | yes |
| Q-1713 | [effects-text.md](effects-text.md#quirks) | Jittered last digit. | yes |
| Q-1714 | [effects-text.md](effects-text.md#quirks) | Glow alpha overflow. | yes |
| Q-1715 | [effects-text.md](effects-text.md#quirks) | Text bottom from page 3. | yes |
| Q-1800 | [ini-glow-font.md](ini-glow-font.md#quirks) | The `.ini` parser has no end-of-text checks. | yes |
| Q-1801 | [ini-glow-font.md](ini-glow-font.md#quirks) | Fixed 256-byte buffers. | yes |
| Q-1802 | [ini-glow-font.md](ini-glow-font.md#quirks) | A key without a value takes the next line. | yes |
| Q-1803 | [ini-glow-font.md](ini-glow-font.md#quirks) | Failed allocation of a nested group. | yes |
| Q-1804 | [ini-glow-font.md](ini-glow-font.md#quirks) | Zero string offsets are relocated. | yes |
| Q-1805 | [ini-glow-font.md](ini-glow-font.md#quirks) | `IniGroup_CountKey` is case-sensitive while the group searches ignore case. | yes |
| Q-1806 | [ini-glow-font.md](ini-glow-font.md#quirks) | Glow intensity is never reset. | yes |
| Q-1807 | [ini-glow-font.md](ini-glow-font.md#quirks) | A group is its own glow. | yes |
| Q-1808 | [ini-glow-font.md](ini-glow-font.md#quirks) | Swapped debug numbers. | yes |
| Q-1809 | [ini-glow-font.md](ini-glow-font.md#quirks) | Chunk numbers are stored in a signed byte. | yes |
| Q-1810 | [ini-glow-font.md](ini-glow-font.md#quirks) | `Glow_Rebind` reads the old node The node id is read through the glow's previous node pointer, without checking it; a glow with no node rebound to a model reads the u32 at address 0x8C. | yes |
| Q-1811 | [ini-glow-font.md](ini-glow-font.md#quirks) | `FontFace_Release` frees pointers into the file The glyph, kerning and character-map pointers are passed to `Heap_Free`, which finds no block for them and does nothing; only the glyph pointer is then cleared, the other two keep their values. | yes |
| Q-1812 | [ini-glow-font.md](ini-glow-font.md#quirks) | `FontFace_CodeForGlyph` returns 0 both for "not found" and for code 0. | yes |
| Q-1900 | [models.md](models.md#quirks) | When chunks are read from a file (not in memory), the curve chunk (type 0x56) read for the animation is never freed: its heap block (taken from the end of the heap) leaks once per model with an animation that has curves. | yes |
| Q-1901 | [models.md](models.md#quirks) | Second-layer materials are counted only when `textures` is not 0 but created whenever a record has a second texture and `singleLayerMaterials` is 0. | yes |
| Q-1902 | [models.md](models.md#quirks) | A link (parent other than `oldRoot`, next or child) to a frame that is not in the list gives index −1, and the copy gets the word just before `out.items` (the `out` record's 8 unused bytes, i.e. | yes |
| Q-1903 | [models.md](models.md#quirks) | Patches, nodes, skin meshes, `records68`, the light rig, the animation and skins get an offset in the stored model but no data and no size; the offset points at whatever is written next. | yes |
| Q-1904 | [models.md](models.md#quirks) | A new box's far and fade start distances are not initialised. | yes |
| Q-1905 | [models.md](models.md#quirks) | Frames update in list order; a frame listed before its parent uses the parent's world matrix from the previous update. | yes |
| Q-1906 | [models.md](models.md#quirks) | Fading uses `>> 8`, so a frame that is fading never reaches full alpha through the fade (fade 254 with alpha 255 gives 253). | yes |
| Q-1907 | [models.md](models.md#quirks) | "Roots" are the frames whose parent equals the first frame's parent, not frames without a parent. | yes |
| Q-1908 | [models.md](models.md#quirks) | Stored materials' texture indices are resolved against the global texture set, not the model's own `textures`; with no global set, indexed textures are left unresolved. | yes |
| Q-1909 | [models.md](models.md#quirks) | With alpha 0 it returns 0 instead of the view result, so `Frame_DrawTree` skips the children of a fully faded frame that has flag 0x02000000. | yes |
| Q-2000 | [particles.md](particles.md#quirks) | The search stops as soon as the middle index reaches either bound and then only checks the middle entry, so the entry at index `pvsCount` − 1 can only be found when it is the only entry. | yes |
| Q-2001 | [particles.md](particles.md#quirks) | Insertion moves to bucket (`b` × (`h` / `bucketCount`)) mod `bucketCount` until it finds an empty one, with no limit. | yes |
| Q-2002 | [particles.md](particles.md#quirks) | A file that is not a PAK is used anyway. | yes |
| Q-2003 | [particles.md](particles.md#quirks) | The first vertex of every oriented quad gets texture u = the particle's v instead of u. | yes |
| Q-2004 | [particles.md](particles.md#quirks) | The translation is put into the matrix before it is multiplied by the size scale, so the mesh is drawn at position × size (from the world origin). | yes |
| Q-2005 | [particles.md](particles.md#quirks) | The 512 quads are taken once per call and every bucket writes from the start of the buffer, while `Gfx_DrawQuads3D` draws from that memory (and shifts it in place by the camera origin). | yes |
| Q-2006 | [particles.md](particles.md#quirks) | A sprite particle with flag 0x8 whose emitter is gone keeps whatever position the billboard slot held before. | yes |
| Q-2007 | [particles.md](particles.md#quirks) | Reaching the end values sets them but leaves the mid→end rates in place, so size and colour go on changing past the end values until the particle dies (colours are clamped only when drawn). | yes |
| Q-2008 | [particles.md](particles.md#quirks) | Lifetimes and frame timers use `timeStep` (the frame time when the handler was created) while motion, gravity, drag and spin use the current `frameTime`. | yes |
| Q-2009 | [particles.md](particles.md#quirks) | When no bucket is free the result is 0, so the texture's particles go into bucket 0 and are drawn with its texture. | yes |
| Q-2010 | [particles.md](particles.md#quirks) | `freeCount` starts at 512 but `freeHead` is none, so `Particles_Spawn` does nothing until `Particles_Update` has built the list. | yes |
| Q-2011 | [particles.md](particles.md#quirks) | `material` still points at the freed record afterwards. | yes |
| Q-2012 | [particles.md](particles.md#quirks) | The fifth light's colour becomes light 1's specular colour and every light after the fourth entry is dropped. | yes |
| Q-2013 | [particles.md](particles.md#quirks) | A parent index not smaller than the node's own index reads a node pointer not yet set (heap contents). | yes |
| Q-2014 | [particles.md](particles.md#quirks) | The random term is negated before use, so the brightening branch runs only when the random value is exactly 0.0 (and then changes nothing but the `brightness` scale). | yes |
| Q-2015 | [particles.md](particles.md#quirks) | Mid and end colour bytes are stored as the low 8 bits of the truncated result, so a `brightness` above 1.0 can wrap bright colours to dark ones; the ≥ 256 tests that follow can never fire. | yes |
| Q-2016 | [particles.md](particles.md#quirks) | The frame index is trunc((n − 1) × (r + 0.5)), which ranges up to about 1.5 × (n − 1), and the frame offset is not added to the first frame's u/v, so random start frames can lie beyond the frame grid. | yes |
| Q-2017 | [particles.md](particles.md#quirks) | `pvsCurrent` still points into the freed file; `Pvs_Current` returns it while `pvsEnabled` is set. | yes |
| Q-2100 | [grid-chunks.md](grid-chunks.md#quirks) | `Reloc_Register`, `Reloc_Lookup`), the relocation table is never set up: Its address, capacity and count stay 0 for the whole game, so `Reloc_Register` never records anything and `Reloc_Lookup` always returns 0. | yes |
| Q-2101 | [grid-chunks.md](grid-chunks.md#quirks) | `Grid_Animate`, `Grid_Draw`), outside nodes depend on the cell pool: `Grid_Animate` does nothing at all, not even the nodes outside the cells, when the grid's cell pool size is 0 or less. | yes |
| Q-2102 | [grid-chunks.md](grid-chunks.md#quirks) | `Grid_AddNode`), negative cells other than −1: Only −1 means "outside"; any other negative cell passes the upper-bound test and reads the cell table before its start (and may then write there). | yes |
| Q-2103 | [grid-chunks.md](grid-chunks.md#quirks) | `Grid_AddNode`), node not linked but counted: When the node link pool is full the node is not added to the cell (so it is never updated or drawn through the cell), but the cell's box still grows to hold it. | yes |
| Q-2104 | [grid-chunks.md](grid-chunks.md#quirks) | `Grid_CellOf`), truncation toward zero: There is no range check and the conversion truncates toward zero, so a position up to one cell before the origin gives column (or row) 0 instead of −1. | yes |
| Q-2105 | [grid-chunks.md](grid-chunks.md#quirks) | `Grid_Relocate`), all links are relocated: The node link loop runs over the pool's whole size, not its used count, so unused links (whatever bytes they hold) are fixed too: a non-zero word gets `base` added, and a word with top byte 0xFF is looked up in the node table. | yes |
| Q-2106 | [grid-chunks.md](grid-chunks.md#quirks) | `Rng_NextFloat`), 1.0 can come out: The u32 is converted through a signed conversion plus 2^32, both rounded to f32, so values of 0xFFFFFF80 and above round to 2^32 and the result is exactly 1.0 (not below 1.0 as usual). | yes |
| Q-2200 | [view-records.md](view-records.md#quirks) | `AnimTrack_Build`), packed key encoding: Values are packed by truncating the mantissa to its top 9 bits (no rounding) and clamping the exponent: any non-zero value below 2^−31 in magnitude (including denormals) is stored with exponent 0, which decodes to ±(1 + m/512) × 2^−31 (never 0); magnitudes from 2^33 up, infinities and NaNs are stored with exponent 63 and keep their top mantissa bits. | yes |
| Q-2201 | [view-records.md](view-records.md#quirks) | `VertexFormat_Read`), colour expansion: Short colour formats are widened by a plain shift, without copying the top bits down: 5551 alpha 1 becomes 0x80 (not 0xFF), a 5-bit 31 becomes 0xF8, a 4-bit 15 becomes 0xF0. | yes |
| Q-2202 | [view-records.md](view-records.md#quirks) | `VertexFormat_Write`, `VertexFormat_Read`), morph offset: For `morph` not 0 the offset is (`stride` × `morph`) / `m` with `m` from the flags; a format with a morph count of 0 divides by zero (the PSP gives an undefined quotient, see [fidelity.md](fidelity.md)). | yes |
| Q-2203 | [view-records.md](view-records.md#quirks) | `View_BuildProjection`), clear depth: The far-plane point is projected at +`far`, on the side the camera does not look at, so `z` = (`far` + `near`) / (`far` − `near`) (just above 1.0 for the usual ranges), and the clear depth is that value truncated and multiplied by 16: 16 for the defaults (near 5, far 4096). | yes |
| Q-2204 | [view-records.md](view-records.md#quirks) | `View_TestBox`), points with w = 0: A point whose clip w is ±0 marks every outcode in `any` (so the result gets 0x10 and never 0x100 when the box is visible) but does not clear any bit of `all`, and adds no depth hint or distance. | yes |
| Q-2300 | [movie.md](movie.md#quirks) | `HsvToRgb`), hue of exactly 360 writes nothing: The hue is wrapped once, by a formula that for negative hues adds one 360 too many when the hue is an exact negative multiple of 360 (−360 becomes 360, −720 becomes 360), and a tiny negative hue such as −0.00001 rounds to 360.0. | yes |
| Q-2302 | [movie.md](movie.md#quirks) | `Node_Update`), root test by index: A node is treated as a root only when its parent index is −1. | yes |
| Q-2303 | [movie.md](movie.md#quirks) | `MovieFile_Read`, `MovieFile_ReadWait`, `MovieFile_Release`), device name never written: These compare the movie file's `device` field with `disc0:`, but nothing writes that field: it is whatever was on the stack. | yes |
| Q-2304 | [movie.md](movie.md#quirks) | `Movie_PlayFile`), cleanup of things never set up: A failure in steps 3–7 reaches cleanup B before the file is opened: the original then closes whatever handle value the stack held (if it is ≥ 0), deletes an MPEG instance and ring buffer that were never created and shuts the library down. | yes |
| Q-2305 | [movie.md](movie.md#quirks) | `MovieSound_Init`), failed output buffers count as success, and an unset count: If either output buffer cannot be allocated, everything is freed but the function returns 0, and `Movie_PlayFile` carries on with freed sound buffers. | yes |
| Q-2306 | [movie.md](movie.md#quirks) | `Movie_PlayFile`), disc removal restarts the movie: If the disc drive is found not ready while waiting for the first data, the decode loop waits for the disc, and the movie is then played again from its start (the workers are restarted). | yes |
| Q-2308 | [movie.md](movie.md#quirks) | `MovieFile_Open`), disc open not checked: For a `disc0:` path the open's result is stored but the function returns 1 even if it failed; the failure only shows when `Movie_ReadHeader`'s first seek fails. | yes |
| Q-2400 | [movie-internals.md](movie-internals.md#quirks) | Failed frame-ring set-up frees by a stale count. | yes |
| Q-2401 | [movie-internals.md](movie-internals.md#quirks) | The two refresh waits steal each other's tick. | yes |
| Q-2402 | [movie-internals.md](movie-internals.md#quirks) | The stop mode is overwritten at once. | yes |
| Q-2403 | [movie-internals.md](movie-internals.md#quirks) | The read thread mixes bytes and packets. | yes |
| Q-2404 | [movie-internals.md](movie-internals.md#quirks) | Opening a missing file is retried for ever. | yes |
| Q-2405 | [movie-internals.md](movie-internals.md#quirks) | Voice defaults never applied. | yes |
| Q-2406 | [movie-internals.md](movie-internals.md#quirks) | The time queue is unchecked. | yes |
| Q-2407 | [movie-internals.md](movie-internals.md#quirks) | A positive completion-wait result is taken as a byte count. | yes |
| Q-2500 | [wave-runtime.md](wave-runtime.md#quirks) | `AudioOut_*`: Channel numbers are checked against 4, but only channels 0–2 exist; channel 3 uses the word after the channel table, which is the exception arena's first-block "previous" field (0). | yes |
| Q-2501 | [wave-runtime.md](wave-runtime.md#quirks) | `Wave_Shutdown`: Refused while the mixer thread runs (state 3): the channels stay reserved and the error is returned. | yes |
| Q-2502 | [wave-runtime.md](wave-runtime.md#quirks) | `WavePlayer_Play`: Calling it on a playing player does not just change the volume: after a 112-frame fade-out the player restarts from offset 0 at the new volumes. | yes |
| Q-2503 | [wave-runtime.md](wave-runtime.md#quirks) | `Vag_DecodeBlock`: Predictor values 5–15 read coefficients past the 5-entry table (values in Data); shift values 13–15 are used unclamped, and with shift 15 every high-half sample contributes 0. | yes |
| Q-2504 | [wave-runtime.md](wave-runtime.md#quirks) | `Wave_MixSegment`: A playing player with no data (or a callback player with no callback) mixes the stale scratch buffer left by the previous player in the same segment. | yes |
| Q-2505 | [wave-runtime.md](wave-runtime.md#quirks) | `WavePlayer_DecodeNext`: Modes 1 and 2 both obey loop-end and loop-start blocks; mode 2 only differs at the end of the data (stop instead of wrap). | yes |
| Q-2506 | [wave-runtime.md](wave-runtime.md#quirks) | `WavePlayer_CopyPcm`: A looping PCM sound shorter than one chunk is repeated within the chunk; with size 0 the repeat loop never ends (the original hangs the mixer thread). | yes |
| Q-2507 | [wave-runtime.md](wave-runtime.md#quirks) | `Rt_AbortMessage`: Codes outside 1–9 give a null text. | yes |
| Q-2508 | [wave-runtime.md](wave-runtime.md#quirks) | `Rt_RunStaticConstructors`: Priority 0 is rewritten to 0x10000 in the table itself; sorting happens only when some item had a non-zero priority. | yes |
| Q-2509 | [wave-runtime.md](wave-runtime.md#quirks) | `Eh_ThrowSpecAllows`: With no exception specification on the stack the original reads address 8. | yes |
| Q-2510 | [wave-runtime.md](wave-runtime.md#quirks) | `Eh_ArrayCleanup`: The byte count passed to a size-taking deallocator is `size ×` the number of elements destroyed in this cleanup, not the array's full size. | yes |

New entries are added as the behaviour specs are written.
