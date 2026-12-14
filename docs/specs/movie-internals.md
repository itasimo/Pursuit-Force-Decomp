# Movie player helpers, disc-safe file calls, sound voice wrappers

Most of this page is the inside of the cutscene player that
`Movie_PlayFile` ([movie.md](movie.md)) runs for `Movie_Play`
([startup.md](startup.md)): the **frame ring** (movie's "display object") of decoded video
frames, the **clock** (movie's "decode object") that keeps video in
step with the sound, the **sync events** (movie's "movie events", set A
= `control`, set B = `tick`) shared by the player's threads, the **display thread** and the **read
thread**, and the decode steps that feed them. The movie files are
described in [../formats/movies.md](../formats/movies.md).

The page also holds, because they sit in the same part of the original:

- three record accessors used when models are unpacked (skin-mesh
  vertices and face groups, [meshes.md](meshes.md); texture-set items,
  [models.md](models.md));
- the **disc-safe file calls** used by the movie player's file layer
  (open and read with a wait for the disc and a retry);
- reading and writing the FPU control register (`System_Init`,
  [platform.md](platform.md));
- the **sound voice wrappers** (`Sas_…`) through which the mixer of
  [anim-audio.md](anim-audio.md) and [audio-draw.md](audio-draw.md) drives
  the 32 hardware voices.

One entry per original function; *when* the game calls them belongs to the
pages of their callers.

## Data

All integers are little-endian; "s32" is signed, "u32" unsigned.

### Platform notes (what the PC engine replaces)

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| event flag | a 32-bit set of bits shared between threads. Operations: set bits (OR them in); clear all bits; read the current bits; wait until a given bit is set, optionally clearing **all** bits when the wait ends (the "clearing wait") |
| semaphore with count 1 | a lock: "take" waits until it is free, "give" frees it |
| vblank sub-interrupt handler | a function called once per display refresh (about 59.94 times a second) |
| `sceMpeg…` (AVC / ATRAC access units, ring buffer) | the engine's own PSMF demuxer and H.264 / ATRAC3plus decoders: "get the next video (or audio) access unit", "decode it", "flush the decoder", "free packets in the stream ring buffer", "put packets into the ring buffer" (the put reads the file through the ring buffer's read callback, outside this page) |
| VRAM address, DMA copy, "set frame buffer" | present a decoded 480×272 frame (32-bit pixels, rows 512 pixels apart) at the next display refresh; "set frame buffer to none" blanks the screen |
| display mode (0, 480, 272) | the normal 480×272 output; on PC always succeeds |
| display frame rate | the f32 value 59.94006 (60000/1001 rounded to f32) |
| thread exit / delay | end the current thread; sleep the given number of microseconds |
| UMD drive status | on PC the medium is always present and ready (status bits 0x02 and 0x20 set, 0x01 clear); the waits return 0 at once |
| SAS core | the software mixer's voice model (see [anim-audio.md](anim-audio.md), platform notes) |
| FPU control register | the floating-point control word (rounding mode, exception enables); PC: see `Fpu_SetControl` |

PSP error codes are kept as the 32-bit values the functions return or
compare against (written in hex); where an entry tests for a specific code,
the PC engine's replacement must return the same code in the same
situation.

### Skin-mesh record and texture-set item (unpacked model chunks)

The model unpackers use a **chunk reader** (`Reader_Open` /
`Reader_Close`, [meshes.md](meshes.md)); its first word is the address of
the chunk data. In both chunk kinds the records start at chunk data
+ 0x10 and are packed one after the other.

Skin-mesh record (found with `SkinMeshRec_Get(reader, index)`, outside this
page):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | record length in bytes (the step to the next record) |
| 0x04 | u32 | vertex count `n` |
| 0x08 | u32 | face-group count |
| 0x38 | `n` × 0x58 bytes | the vertices |
| 0x38 + `n` × 0x58 | … | the face groups, one after the other |

Face group: u32 material at 0x00, u32 index count `k` at 0x04, u32 flags
at 0x08, then `k` u32 indices from 0x0C; so a group is 0x0C + 4 × `k`
bytes long.

Texture-set item: 0x100 bytes (a name), then a u32 at 0x100 giving the
step from this item to the next one, then the texture's `.tga` file from
0x104.

### Movie player globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| frameDuration | s32 | 0 | time of one video frame in 90 kHz ticks; set by `MovieDecoder_Init` (3003 on a 59.94 Hz display) |
| decodeOutput | u32 | 0 | the single-entry list of output buffers handed to the video decoder (it holds one frame buffer address) |
| framesShown | s32 | 0 | frames taken from the frame ring by the display thread (shown or dropped) |
| framesMissed | s32 | 0 | display passes that found the frame ring empty |
| displayBuffers | 2 × u32 | 0 | the two screen buffers in video memory: [0] is the one the next frame is copied into, [1] the one on screen; `MovieDisplay_Init` sets [0] to the start of video memory and [1] to 0x88000 bytes further |
| ioLock | s32 | −1 | the lock of the disc-safe file calls; −1 when it does not exist |

0x88000 bytes = 512 × 272 pixels × 4 bytes: one frame buffer.

### Sync events (8 bytes)

Shared by the player's threads.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | control | event flag "controlFlag" (bits below) |
| 0x04 | s32 | tick | event flag "waitFlag": the vblank handler sets bits 0x1 and 0x2 at every display refresh |

Control bits, as far as this page uses them:

| Bit | Set by | Meaning |
|-----|--------|---------|
| 0x1 | the player, outside this page | start: decoding may begin (the display thread waits for it) |
| 0x2 | the display thread, every pass | a display pass has been made (the sound thread, outside this page, waits for it) |
| 0x4 | the read thread | the whole file has been put into the ring buffer |
| 0x8 | the player | stop requested: show what is left, then end |
| 0x10 | the display thread | the display thread has ended |
| 0x400, 0x800 | the read thread (together, 0xC00) | read error |
| 0xFF | the player's stop, outside this page | stop everything (the read thread tests "low 8 bits all set") |

### Clock (0x20 bytes)

Matches decoded pictures to their presentation times and compares the
video time with the sound time.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | frames | the frame ring |
| 0x04 | ptr | sound | the movie sound object ([movie.md](movie.md)), or 0 when the movie plays without sound |
| 0x08 | ptr | times | array of `capacity` s32 presentation times (a queue) |
| 0x0C | s32 | writeIndex | next queue slot to write |
| 0x10 | s32 | readIndex | next queue slot to read |
| 0x14 | s32 | count | entries in the queue |
| 0x18 | s32 | capacity | queue size (the player uses 6) |
| 0x1C | s32 | lastTime | the last time pushed |

### Frame ring (0x28 bytes)

Decoded frames waiting to be shown.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | lock | lock "display_lockSema" (count 1) guarding `filled` and `writeIndex` |
| 0x04 | s32 | delayFlag | event flag "display_delay_flag" |
| 0x08 | ptr | buffers | array of `count` frame buffer addresses |
| 0x0C | ptr | times | array of `count` s32 presentation times, one per buffer |
| 0x10 | s32 | writeIndex | buffer the next decoded frame goes into |
| 0x14 | s32 | readIndex | buffer the display thread takes next |
| 0x18 | s32 | filled | frames decoded and not yet taken |
| 0x1C | s32 | count | number of buffers (the player uses 4) |
| 0x20 | s32 | mode | how the display thread treats the next frame (see below) |
| 0x24 | ptr | sync | the sync events |

Modes: 1 = show it; 2 = drop it (video late); 4 = hold it (video early);
0xFF = stop requested (written by `MovieDisplay_CheckStop`).

### Access-unit set (0x10 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | video stream handle |
| 0x04 | ptr | video access unit record |
| 0x08 | u32 | audio stream handle |
| 0x0C | ptr | audio access unit record |

An access unit record holds, among other fields, the presentation time
(low 32 bits, u32) at offset 0x04. Its other fields belong to the decoder.

### File feeder (0x10 bytes; movie's "read-ahead object")

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | total | size of the stream to read, in bytes |
| 0x04 | s32 | state | 1 = reading, 2 = read error, 3 = finished / stop |
| 0x08 | ptr | ring | the stream ring buffer (2048-byte packets) |
| 0x0C | ptr | sync | the sync events |

### Sound voice globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| sasReady | s32 | 0 | 1 once `Sas_Init` has succeeded |
| sasCore | block | — | the voice hardware's working area (PC: the mixer state) |

Error codes returned by the wrappers: 0x80420100 (not initialised),
0x80420101 (already initialised), 0x80420005 (bad mix buffer),
0x80420012 (bad pitch).

## Functions

### SkinMeshRec_Vertex (reader, record, vertex) -> address

Original: func_089BB198

- **Description:** address of one vertex of a skin-mesh record.
- **Inputs:** `reader`, a chunk reader; `record`, u32 record index;
  `vertex`, u32 vertex index.
- **Output:** the vertex address.
- **Reads / changes:** reads the chunk. Changes nothing.
- **Behaviour:**
  1. `r` = `SkinMeshRec_Get(reader, record)`.
  2. Return `r` + 0x38 + `vertex` × 0x58 (u32 arithmetic, no range check).

### SkinMeshRec_Group (reader, record, group) -> address

Original: func_089BB1D8

- **Description:** address of one face group of a skin-mesh record.
- **Inputs:** `reader`; `record`, u32; `group`, u32 group index.
- **Output:** the group address.
- **Reads / changes:** reads the chunk.
- **Behaviour:**
  1. `r` = `SkinMeshRec_Get(reader, record)`; `p` = `r` + 0x38 + (u32 at
     `r` + 0x04) × 0x58.
  2. Repeat `group` times (unsigned count): `p` = `p` + 0x0C + 4 × (u32 at
     `p` + 0x04).
  3. Return `p`.

### TextureSetRec_Tga (reader, item) -> address

Original: func_089BB264

- **Description:** address of the `.tga` file of one texture-set item.
- **Inputs:** `reader`; `item`, u32 index.
- **Output:** the address of the item's `.tga` data.
- **Behaviour:**
  1. `p` = (reader's chunk data) + 0x10.
  2. Repeat `item` times (unsigned count): `p` = `p` + (u32 at `p` +
     0x100).
  3. Return `p` + 0x104.

### MovieDecoder_Init (clock, frames, sound, capacity) -> status

Original: func_089BB298

- **Description:** sets up a clock and works out `frameDuration`.
- **Inputs:** `clock`; `frames`, the frame ring; `sound`, the sound ring
  or 0; `capacity`, s32 queue size.
- **Output:** s32: 0, or −1 if the queue could not be allocated.
- **Reads / changes:** clock fields 0x00, 0x04, 0x08, 0x18;
  `frameDuration`; allocates heap memory.
- **Behaviour:**
  1. Set `frames`, `sound`, and `times` to 0.
  2. `times` = `Mem_Alloc(capacity × 4)` ([system.md](system.md)). If
     that is 0, return −1 (`capacity` is not stored).
  3. Set `capacity`.
  4. **[exact]** `frameDuration` = truncation toward zero of
     ((90000.0 ÷ rate) × 2.0), computed in f32, where `rate` is the
     display frame rate (f32). With 59.94006 this gives 3003.
  5. Return 0.

### MovieDecoder_Reset (clock) -> 0

Original: func_089BB318

- **Behaviour:** set `lastTime` to 0, then `MovieDecoder_ClearQueue(clock)`. Return 0.

### MovieDecoder_Free (clock) -> 0

Original: func_089BB338

- **Behaviour:** if `times` is not 0, `Heap_Free(address of times)`
  ([files.md](files.md)) and set `times` to 0. Return 0.

### MovieDecoder_ClearQueue (clock) -> 0

Original: func_089BB370

- **Behaviour:** set `writeIndex`, `readIndex` and `count` to 0. Return 0.

### MovieDecoder_PushTime (clock, time) -> 0

Original: func_089BB384

- **Description:** queues the presentation time of a frame given to the
  decoder.
- **Inputs:** `time`, s32; −1 means "one frame after the last one".
- **Reads / changes:** `lastTime`, `times[writeIndex]`, `writeIndex`,
  `count`; reads `frameDuration`.
- **Behaviour:** **[exact]**
  1. If `time` is −1, `time` = `lastTime` + `frameDuration` (s32,
     wrapping).
  2. Set `lastTime` to `time` and `times[writeIndex]` to `time`.
  3. `writeIndex` = (`writeIndex` + 1) remainder `capacity` (signed
     remainder); `count` = `count` + 1. No check that the queue is full
     **[quirk Q-2406]**.
  4. Return 0.

### MovieDecoder_PopTime (clock, timeOut) -> 0

Original: func_089BB3E0

- **Description:** takes the oldest queued time.
- **Behaviour:** **[exact]**
  1. `*timeOut` = `times[readIndex]`.
  2. `readIndex` = (`readIndex` + 1) remainder `capacity` (signed);
     `count` = `count` − 1. No check that the queue is empty
     **[quirk Q-2406]**.
  3. Return 0.

### MovieDecoder_Compare (clock) -> verdict

Original: func_089BB424

- **Description:** compares the time of the next frame to show with the
  sound's time and says what the display thread should do.
- **Output:** s32: 1 = show (in step, or nothing to compare); 2 = drop
  (video more than two frames late); 4 = hold (video more than two
  frames early).
- **Reads / changes:** reads the sound ring, the frame ring,
  `frameDuration`.
- **Behaviour:** **[exact]**
  1. If `sound` is 0, return 1.
  2. If `MovieSound_FilledCount(sound)` is 0, return 1. Then, if
     `MovieDisplay_FilledCount(frames)` is 0, return 1.
  3. `a` = `MovieSound_GetReadTimestamp(sound)`; `v` = `MovieDisplay_GetReadTimestamp(frames)`.
     `d` = `a` − `v` (s32, wrapping). `limit` = 2 × `frameDuration`.
  4. If `d` < −`limit` (signed): return 2 if `limit` < `d` as well, else
     4. (Both can hold only if `limit` is negative, which a normal
     `frameDuration` never is; so this is "return 4".)
  5. Else if `limit` < `d` (signed), return 2.
  6. Else return 1.

### MovieEvents_OnVblank (number, sync)

Original: func_089BB4E8

- **Description:** the vblank handler installed by `MovieEvents_Init`.
- **Inputs:** `number`, the interrupt number (unused); `sync`.
- **Behaviour:** set bits 0x3 of the `tick` event. (The result of the
  call is returned and not used.)

### MovieEvents_Init (sync) -> 0

Original: func_089BB508

- **Description:** creates the two events and starts the per-refresh
  ticks.
- **Behaviour:**
  1. Create event "controlFlag" (all bits clear, several waiters
     allowed) into `control`.
  2. Create event "waitFlag" (same) into `tick`.
  3. `VBlank_SetHandler(0, MovieEvents_OnVblank, sync)` (handler slot 0).
  4. Return 0. Failures are not checked.

### MovieEvents_Free (sync) -> 0

Original: func_089BB578

- **Behaviour:** `VBlank_SetHandler(0, none, 0)` (remove the handler);
  delete the `control` event, then the `tick` event. Return 0.

### MovieEvents_Clear (sync) -> 0

Original: func_089BB5BC

- **Behaviour:** clear all bits of `control`, then all bits of `tick`.
  Return 0.

### MovieEvents_WaitRefresh (sync) -> 0

Original: func_089BB5F8

- **Description:** waits for the next display refresh (used by the
  display thread).
- **Behaviour:** wait until bit 0x1 of `tick` is set, clearing **all**
  bits of `tick` when the wait ends **[quirk Q-2401]**. Return 0.

### MovieEvents_WaitTick (sync) -> 0

Original: func_089BB628

- **Description:** waits for the next display refresh (used by the
  decode loop).
- **Behaviour:** wait until bit 0x2 of `tick` is set, clearing all bits
  of `tick` when the wait ends **[quirk Q-2401]**. Return 0.

### MovieEvents_Set (sync, bits) -> result

Original: func_089BB658

- **Behaviour:** set `bits` in `control`. Return the result of that
  operation (0 on success; callers ignore it).

### MovieEvents_Get (sync, bitsOut) -> 0

Original: func_089BB674

- **Behaviour:** `*bitsOut` = the current bits of `control` (u32).
  Return 0.

### MovieEvents_WaitPrimed (sync) -> 0

Original: func_089BB6B4

- **Behaviour:** wait until bit 0x1 of `control` is set (bits are not
  cleared). Return 0.

### MovieEvents_WaitStart (sync) -> 0

Original: func_089BB6E4

- **Behaviour:** wait until bit 0x2 of `control` is set (bits are not
  cleared). Return 0.

### MovieAu_Init (set, videoStream, videoAu, audioStream, audioAu) -> 0

Original: func_089BB714

- **Behaviour:** store the four values at 0x00, 0x04, 0x08, 0x0C (in the
  order of the table). Return 0.

### Movie_DecodeAudio (decoder, units, clock, first) -> status

Original: func_089BB72C

- **Description:** decodes one audio access unit into the sound ring.
- **Inputs:** `decoder`, the stream decoder; `units`, an access-unit set;
  `clock`; `first`, s32: non-zero for the priming call whose output is
  not kept.
- **Output:** s32: 0 = done; 1 = the sound ring is full (nothing done);
  otherwise the decoder's error code (negative).
- **Reads / changes:** the sound ring (through its functions); prints on
  a decode error.
- **Behaviour:** **[exact]**
  1. If `MovieSound_FreeCount(sound)` is 0 (`sound` = the clock's sound ring),
     return 1.
  2. Get the next audio access unit (stream `units` 0x08, into record
     `units` 0x0C). If that returns non-zero, return that value (for
     example "no access unit yet"; the caller decides).
  3. `buffer` = `MovieSound_GetWriteBuffer(sound)`.
  4. Decode the access unit (record `units` 0x0C) into `buffer`, passing
     `first` as the decoder's "initialise" argument. If that returns
     non-zero `e`: `Lib_Printf("fatal error : sceMpegAtracDecode()
     0x%x\n", e)` and return `e`.
  5. `MovieSound_SetTimestamp(sound, the record's presentation time)`.
  6. If `first` is 0, `MovieSound_Commit(sound)`.
  7. Return 0.

### Movie_DecodeVideo (decoder, units, clock) -> status

Original: func_089BB824

- **Description:** decodes one video access unit into the frame ring.
- **Output:** s32: 0 = done; 1 = the frame ring is full; otherwise the
  decoder's error code.
- **Reads / changes:** `decodeOutput`, the frame ring, the clock.
- **Behaviour:** **[exact]**
  1. If `MovieDisplay_Free(frames)` is 0 (`frames` = the clock's frame
     ring), return 1.
  2. Get the next video access unit (stream `units` 0x00, record `units`
     0x04). If non-zero, return that value.
  3. `MovieDisplay_GetWriteBuffer(frames, buffer out)`; `decodeOutput` =
     `buffer`.
  4. Decode the access unit into the buffer list `decodeOutput`, row
     length 512 pixels; the decoder reports `pictures`, the number of
     pictures it output (0 or 1). If that returns non-zero `e`:
     `Lib_Printf("fatal error : sceMpegAvcDecode() 0x%x\n", e)` and return
     `e`.
  5. `MovieDecoder_PushTime(clock, the record's presentation time)` (the u32 read as
     s32).
  6. If `pictures` is exactly 1: `MovieDecoder_PopTime(clock, t)`;
     `MovieDisplay_SetTimestamp(frames, t)`; `MovieDisplay_Commit(frames)`.
  7. Return 0.

H.264 output is delayed, so the time pushed for this unit is usually not
the time of the picture output now; the queue pairs them up in order.

### Movie_DecodeRemaining (decoder, clock) -> status

Original: func_089BB940

- **Description:** gets one of the pictures still inside the decoder at
  the end of the movie.
- **Output:** s32: 0 = done (whether or not a picture came out); 1 = the
  frame ring is full; otherwise the decoder's error code.
- **Behaviour:** **[exact]**
  1. If `MovieDisplay_Free(frames)` is 0, return 1.
  2. `MovieDisplay_GetWriteBuffer(frames, buffer out)`; `decodeOutput` =
     `buffer`.
  3. Ask the decoder to stop and output a remaining picture into
     `decodeOutput` (row length 512); it reports `status`. If the call
     returns non-zero `e`: `Lib_Printf("fatal error :
     sceMpegGetAvcDecodeStop() 0x%x\n", e)` and return `e`.
  4. If `status` > 0 (signed): `MovieDecoder_PopTime(clock, t)`;
     `MovieDisplay_SetTimestamp(frames, t)`; `MovieDisplay_Commit(frames)`.
  5. Return 0.

### MovieDisplay_Init (ring, bufferSize, count, sync) -> status

Original: func_089BBA08

- **Description:** creates the frame ring and its buffers and sets up
  the screen buffers.
- **Inputs:** `bufferSize`, u32 bytes per frame (0x88000); `count`, s32
  number of buffers; `sync`.
- **Output:** s32: the display-mode result (0 or more) on success; a
  negative display-mode error; or −1 if an allocation failed.
- **Reads / changes:** all ring fields; `displayBuffers`; allocates heap
  memory.
- **Behaviour:** **[exact]**
  1. Set `buffers` and `times` to 0.
  2. Set the display mode (0, 480, 272); keep its result `r`. If `r` is
     negative, go to step 9.
  3. Create lock "display_lockSema" (free, count 1) into `lock` and event
     "display_delay_flag" (all clear, several waiters allowed) into
     `delayFlag`. Results are not checked.
  4. `buffers` = `Mem_Alloc(count × 4)`. If 0: `r` = −1, go to step 9.
  5. For `i` from 0 while `i` < `count` (signed): `buffers[i]` = 0.
  6. For `i` from 0 while `i` < `count`: `buffers[i]` =
     `Heap_Alloc(16, bufferSize)`; if that is 0, `r` = −1, go to step 9.
  7. `times` = `Mem_Alloc(count × 4)`. If 0: `r` = −1, go to step 9.
  8. `displayBuffers[0]` = start of video memory; `displayBuffers[1]` =
     that + 0x88000. Set `count`, and `sync`. Return `r`.
  9. Failure clean-up: if `buffers` is not 0, then for `i` from 0 while
     `i` < the ring's `count` field (read again each pass; **this
     function has not set it** **[quirk Q-2400]**): if `buffers[i]` is
     not 0, `Heap_Free(address of buffers[i])` and set it to 0; then
     `Heap_Free(address of buffers)`, `buffers` = 0. Then if `times` is
     not 0, free it the same way and set it to 0. The lock and event are
     not deleted. Return `r`.

### MovieDisplay_Present (frame) -> 0

Original: func_089BBC34

- **Description:** shows a decoded frame.
- **Reads / changes:** `displayBuffers`.
- **Behaviour:**
  1. Copy 0x88000 bytes from `frame` into `displayBuffers[0]`.
  2. Show `displayBuffers[0]` (row length 512, 32-bit pixels) from the
     next display refresh.
  3. Swap `displayBuffers[0]` and `displayBuffers[1]`. Return 0.

### MovieDisplay_Reset (ring) -> status

Original: func_089BBC94

- **Description:** resets the ring and the counters before playback and
  blanks the screen.
- **Output:** s32: 0, or the negative display-mode error.
- **Reads / changes:** `framesShown`, `framesMissed`, ring `writeIndex`,
  `readIndex`, `filled`, `mode`, `delayFlag`.
- **Behaviour:**
  1. `framesShown` = 0, `framesMissed` = 0; `writeIndex`, `readIndex`,
     `filled` = 0.
  2. `MovieDisplay_SetMode(ring, 1)`.
  3. Clear all bits of `delayFlag`.
  4. Set the display mode (0, 480, 272); if negative, return it.
  5. Set the frame buffer to none (blank screen; row length 512, 32-bit,
     from the next refresh). Return 0.

### MovieDisplay_Free (ring) -> 0

Original: func_089BBD20

- **Behaviour:**
  1. If `buffers` is not 0: for `i` from 0 while `i` < `count` (signed,
     re-read each pass): if `buffers[i]` is not 0, `Heap_Free(address of
     buffers[i])` and set it to 0. Then `Heap_Free(address of buffers)`
     and set `buffers` to 0.
  2. If `times` is not 0, `Heap_Free(address of times)`, set it to 0.
  3. Delete `lock`, then `delayFlag`. Return 0.

### MovieDisplay_GetWriteBuffer (ring, bufferOut) -> free

Original: func_089BBDE0

- **Behaviour:** `free` = `MovieDisplay_FreeCount(ring)`. If `free` > 0 (signed), `*bufferOut` =
  `buffers[writeIndex]`, else `*bufferOut` = 0. Return `free` (callers
  ignore it).

### MovieDisplay_SetTimestamp (ring, time) -> 0

Original: func_089BBE38

- **Behaviour:** `times[writeIndex]` = `time`. Return 0.

### MovieDisplay_GetReadTimestamp (ring, timeOut) -> 0

Original: func_089BBE54

- **Behaviour:** `*timeOut` = `times[readIndex]`. Return 0.

### MovieDisplay_Commit (ring) -> 0

Original: func_089BBE74

- **Description:** marks the frame at `writeIndex` as decoded.
- **Behaviour:** **[exact]** take `lock`; `writeIndex` = (`writeIndex` +
  1) remainder `count` (signed); `filled` = `filled` + 1; give `lock`.
  Return 0.

### MovieDisplay_FreeCount (ring) -> count

Original: func_089BBEDC

- **Behaviour:** return `count` − `filled` (s32), read without the lock.

### MovieDisplay_FilledCount (ring) -> count

Original: func_089BBEEC

- **Behaviour:** return `filled` (s32), read without the lock.

### MovieDisplay_CheckStop (ring) -> 0 or 1

Original: func_089BBEF4

- **Description:** tests for a stop request.
- **Behaviour:** read the `control` bits of the ring's `sync`
  (`MovieEvents_Get`). If bit 0x8 is set, `MovieDisplay_SetMode(ring, 0xFF)` and
  return 1; else return 0.

### MovieDisplay_SetMode (ring, mode) -> 0

Original: func_089BBF48

- **Behaviour:** set `mode`. Return 0.

### MovieDisplay_GetMode (ring) -> mode

Original: func_089BBF54

- **Behaviour:** return `mode`.

### MovieDisplay_ClearDelay (ring) -> result

Original: func_089BBF5C

- **Behaviour:** clear all bits of `delayFlag`; return the result of
  that operation (ignored).

### MovieDisplay_DelayRequested (ring) -> 0 or 1

Original: func_089BBF7C

- **Behaviour:** return 1 if the current bits of `delayFlag` are exactly
  1, else 0.

### MovieDisplay_Thread (argumentSize, arguments) -> 0

Original: func_089BBFC8

- **Description:** the display thread ("displayThread", priority 0x3E,
  2 KB stack, started by `Movie_PlayFile`): once per display refresh it
  shows, drops or holds the next decoded frame according to the clock.
- **Inputs:** `arguments` points to a pointer to the clock
  (`argumentSize` unused).
- **Output:** 0 (the thread ends itself).
- **Reads / changes:** the frame ring, `framesShown`, `framesMissed`,
  the sync events, the screen.
- **Behaviour:** **[exact]** `clock` = the pointer; `ring` = the clock's
  frame ring; `sync` = the ring's `sync`.
  1. `MovieEvents_WaitPrimed(sync)`.
  2. Loop:
     1. If `MovieDisplay_CheckStop(ring)` is 1 and `MovieDisplay_FilledCount(ring)`
        is 0: set the frame buffer to none (blank screen, from the next
        refresh), `MovieEvents_Set(sync, 0x10)`, end the thread with result 0.
     2. If `MovieDisplay_DelayRequested(ring)` is 1: sleep 1,000,000 µs,
        then `MovieDisplay_ClearDelay(ring)`.
     3. `MovieDisplay_SetMode(ring, MovieDecoder_Compare(clock))`. This replaces
        the 0xFF written in step 2.1 **[quirk Q-2402]**.
     4. If `MovieDisplay_FilledCount(ring)` > 0 (signed):
        - if `MovieDisplay_GetMode(ring)` is 4 (hold): nothing;
        - otherwise: `MovieDisplay_Next(ring)`; take `lock`; `filled` =
          `filled` − 1; give `lock`; `framesShown` = `framesShown` + 1.

        Otherwise `framesMissed` = `framesMissed` + 1.
     5. `MovieEvents_Set(sync, 0x2)`; `MovieEvents_WaitRefresh(sync)`; repeat.

A shown frame is followed by two refresh waits (one in `MovieDisplay_Next`,
one in step 2.5), so frames are shown at half the display rate (29.97
per second); a dropped frame costs one refresh, a held one also one.

### MovieDisplay_Next (ring) -> 0

Original: func_089BC154

- **Description:** shows or drops the frame at `readIndex` and moves on.
- **Behaviour:** **[exact]**
  1. If `MovieDisplay_GetMode(ring)` is 1, or (read again) is 0xFF:
     `MovieDisplay_Present(buffers[readIndex])`; `readIndex` = (`readIndex`
     + 1) remainder `count` (signed); `MovieEvents_WaitRefresh(sync)`.
  2. Otherwise: `readIndex` = (`readIndex` + 1) remainder `count`.
  3. Return 0.

### MovieReader_Init (feeder, ring, sync) -> 0

Original: func_089BC1F0

- **Behaviour:** set `ring` and `sync`. Return 0.

### MovieReader_Reset (feeder, total) -> 0

Original: func_089BC200

- **Behaviour:** set `state` to 1 and `total` to `total`. Return 0.

### MovieReader_GetState (feeder) -> state

Original: func_089BC21C

- **Behaviour:** return `state`.

### MovieReader_SetState (feeder, state) -> 0

Original: func_089BC224

- **Behaviour:** set `state`. Return 0.

### MovieReader_IsDone (feeder) -> 0 or 1

Original: func_089BC230

- **Behaviour:** `MovieEvents_Get(sync)`; return 1 if bit 0x4 is set, else 0.

### MovieReader_IsReady (feeder) -> 0 or 1

Original: func_089BC25C

- **Description:** says whether enough data has been read to start:
  the whole file, or a full ring buffer.
- **Behaviour:**
  1. `MovieEvents_Get(sync)` (the value is not used).
  2. If `MovieReader_IsDone(feeder)` is non-zero, return 1.
  3. Return 1 if `MovieReader_FreePackets(feeder)` is 0, else 0.

### MovieReader_FreePackets (feeder) -> count

Original: func_089BC2AC

- **Behaviour:** return the number of free 2048-byte packets in `ring`
  (s32).

### MovieReader_SignalError (feeder) -> 0

Original: func_089BC2C8

- **Behaviour:** `MovieEvents_Set(sync, 0xC00)`. Return 0.

### MovieReader_SignalDone (feeder) -> 0

Original: func_089BC2EC

- **Behaviour:** `MovieEvents_Set(sync, 0x4)`. Return 0.

### MovieReader_CheckStop (feeder) -> 0

Original: func_089BC310

- **Behaviour:** `MovieEvents_Get(sync)`; if its low 8 bits are all set
  (0xFF), `MovieReader_SetState(feeder, 3)`. Return 0.

### MovieReader_Thread (argumentSize, arguments) -> 0

Original: func_089BC360

- **Description:** the read thread ("readThread", priority 0x40, 2 KB
  stack): keeps the stream ring buffer filled from the file.
- **Inputs:** `arguments` points to a pointer to the feeder.
- **Output:** 0 (the thread ends itself).
- **Reads / changes:** the feeder, the ring buffer, the sync events.
- **Behaviour:** **[exact]** `sent` = 0 (s32, bytes put so far).
  Loop:
  1. `MovieReader_CheckStop(feeder)`. If `MovieReader_GetState` is 3, end the
     thread (result 0).
  2. `free` = the number of free packets in `ring` (asked of the ring
     directly, not through `MovieReader_FreePackets`).
  3. If `MovieReader_GetState` is 1:
     1. Choose `n`: if `free` ≥ 32 (signed), `n` = 32. Otherwise
        `rest` = `total` − `sent`; if `rest` < `free` (signed), `n` =
        `rest`, else `n` = `free` **[quirk Q-2403]**.
     2. `got` = put `n` packets into the ring (the call is also given
        `free`). If `got` is negative: `Lib_Printf("fatal error:
        sceMpegRingbufferPut 0x%x total = %d\n", got, sent)`;
        `MovieReader_SetState(feeder, 2)`; `MovieReader_SignalError(feeder)`; `got`
        = 0.
     3. `sent` = `sent` + `got` × 2048.
  4. If `sent` equals `total` and `MovieReader_GetState` is 1:
     `MovieReader_SetState(feeder, 3)`; `MovieReader_SignalDone(feeder)`; end
     the thread (result 0).
  5. Sleep 100 µs; repeat.

### UmdLock_Create () -> status

Original: func_089BC4D4

- **Description:** creates the lock shared by the disc-safe file calls.
- **Output:** s32: 0, or the negative error of the lock creation.
- **Reads / changes:** `ioLock`.
- **Behaviour:**
  1. If `ioLock` ≥ 0, return 0.
  2. Create lock "UMD_SAMPLE_IO_SEMA" (free, count 1). If that fails
     (negative), return the error (`ioLock` unchanged). Otherwise store
     it in `ioLock` and return 0.

### UmdLock_Destroy () -> 0

Original: func_089BC53C

- **Behaviour:** if `ioLock` ≥ 0: cancel any wait for the disc drive
  (PSP only); take `ioLock` (waits for a call in progress to finish); set
  `ioLock` to −1; delete the lock (the old value). Return 0.

### UmdFile_Open (path, flags, mode) -> handle

Original: func_089BC594

- **Description:** opens a file, waiting for the disc and retrying.
- **Inputs:** `path`, string; `flags`, `mode`: passed to the open.
- **Output:** s32: a file handle (≥ 0) or a negative error.
- **Reads / changes:** `ioLock`; prints while waiting.
- **Behaviour:** **[exact]** Loop:
  1. If the drive status lacks bit 0x20 (ready):
     `Lib_Printf("WAITTING: %s(%d)\n", "DvdUmdRetryOpenCB", 397)`; wait
     (with callbacks) for status bit 0x20; if that wait returns a
     negative value, return it.
  2. Take `ioLock` (with callbacks); if that returns negative, return it.
  3. `h` = open `path` with `flags`, `mode`. Give `ioLock`.
  4. If `h` ≥ 0, return `h`. If `h` is one of 0x8001B002, 0x80010013,
     0x8001000C, 0x80010016, 0x8001005B, return `h`.
  5. Otherwise repeat from step 1 **[quirk Q-2404]**.

### UmdFile_Read (handle, buffer, size) -> result

Original: func_089BC700

- **Description:** reads from a file, waiting for the disc and retrying.
- **Output:** s32: bytes read (≥ 0) or a negative error.
- **Behaviour:** **[exact]** Loop:
  1. If the drive status lacks bit 0x20:
     `Lib_Printf("WAITTING: %s(%d)\n", "DvdUmdRetryRead", 471)`; wait (no
     callbacks) for bit 0x20; a negative result is returned.
  2. Take `ioLock` (no callbacks); a negative result is returned.
  3. `r` = read `size` bytes from `handle` into `buffer`. Give `ioLock`.
  4. If `r` ≥ 0, return `r`. If `r` is one of 0x80010009, 0x80010016,
     0x80010013, 0x8001B003, 0x8001000E, 0x80210002, 0x8001B001,
     0x8001005B, return `r`.
  5. `Lib_Printf("*** %s(0x%08x) *** \n", "DvdUmdRetryRead", r)`.
  6. If `r` is 0x80210003 or 0x80210001, or the drive status has bit
     0x01 (no disc): `Lib_Printf("WAITTING: %s(%d)\n", "DvdUmdRetryRead",
     509)`; wait for status bit 0x02 (disc present); a negative result is
     returned.
  7. Wait for status bit 0x20; a negative result is returned. Repeat
     from step 1.

### UmdFile_ReadAsync (handle, buffer, size) -> result

Original: func_089BC914

- **Description:** as `UmdFile_Read`, but issues the read asynchronously
  and waits for it, and every wait lets callbacks run.
- **Behaviour:** **[exact]** as `UmdFile_Read`, with these differences:
  1. The messages name "DvdUmdRetryReadCB", with lines 546 (step 1) and
     584 (step 6); all waits (drive status, lock, the read) run
     callbacks.
  2. Step 3 becomes: issue the read; if that returns negative, `r` is
     that value. Otherwise wait for its completion; if the wait returns
     non-zero, `r` is the wait's return value **[quirk Q-2407]**;
     otherwise `r` is the low 32 bits of the read's 64-bit result. Then
     give `ioLock`.
  3. The list of codes returned at once is the same eight codes as
     `UmdFile_Read`.

### Fpu_GetControl () -> value

Original: func_089BD390

- **Behaviour:** return the FPU control/status register (u32). PC: see
  `Fpu_SetControl`.

### Fpu_SetControl (value) -> old

Original: func_089BD39C

- **Behaviour:** read the FPU control/status register as `old`; write 0
  to it; write `value` to it; return `old`.
- **PC:** the only caller (`System_Init`) clears the exception-enable
  bits and the low rounding-mode bit, leaving round-to-nearest with no
  floating-point traps: the engine keeps the default round-to-nearest,
  exceptions masked, and may do nothing here. (Flush-to-zero, bit 24, is
  left as the PSP had it; see the open questions.)

### Sas_Mix (buffer) -> status

Original: func_089BD3B4

- **Description:** mixes one block of all voices (256 stereo s16 samples
  for this game) into `buffer`.
- **Output:** s32: the mixer's result (0 on success); 0x80420100 if not
  initialised; 0x80420005 if `buffer` is 0 or not a multiple of 64.
- **Behaviour:**
  1. If `sasReady` is 0, return 0x80420100.
  2. If `buffer` is 0, or `buffer` has any of its low 6 bits set, return
     0x80420005.
  3. Mix into `buffer` and return the result.

### Sas_Init (grain) -> status

Original: func_089BD40C

- **Description:** initialises the voice hardware: 32 voices, `grain`
  samples per block, normal output, 44 100 Hz.
- **Output:** s32: 0; 0x80420101 if already initialised; or the
  initialisation's error.
- **Reads / changes:** `sasReady`, the voice state.
- **Behaviour:** **[exact]**
  1. If `sasReady` is non-zero, return 0x80420101.
  2. Initialise (`grain`, 32 voices, output mode 0, 44 100 Hz). If that
     returns non-zero, return it.
  3. For each voice 0 to 31: only if `sasReady` is non-zero (it is not
     yet), set pitch 0x1000, then (re-tested) a simple envelope
     (0x000F, 0x5FC0), then (re-tested) all four volumes 0. Since
     `sasReady` is still 0, nothing is done **[quirk Q-2405]**.
  4. Set `sasReady` to 1 and return 0.

### Sas_KeyOn (voice) -> status

Original: func_089BD50C

- **Behaviour:** if `sasReady` is 0, return 0x80420100. Otherwise start
  `voice` and return the result.

### Sas_KeyOff (voice) -> status

Original: func_089BD548

- **Behaviour:** if `sasReady` is 0, return 0x80420100. Otherwise stop
  `voice` and return the result.

### Sas_SetVolume (voice, left, right, effectLeft, effectRight) -> status

Original: func_089BD584

- **Behaviour:** if `sasReady` is 0, return 0x80420100. Otherwise set the
  voice's four volumes (0x1000 = full) and return the result.

### Sas_SetPitch (voice, pitch) -> status

Original: func_089BD5E8

- **Behaviour:** if `sasReady` is 0, return 0x80420100. If `pitch` is 0,
  return 0x80420012. Otherwise set the voice's pitch (0x1000 = 44 100 Hz)
  and return the result.

## Quirks

- **Q-2400, failed frame-ring set-up frees by a stale count.** When
  `MovieDisplay_Init` fails after allocating `buffers`, its clean-up loops
  over the ring's `count` field, which only a successful set-up writes.
  The ring is fresh heap memory, so the loop count is whatever was there
  (0xBCBCBCBC, negative, if the memory was filled on a free; then no
  frame buffer is freed). The lock and the event are never deleted on
  failure. The engine uses the field's current value the same way (with
  the same heap fill, the buffers leak).
- **Q-2401, the two refresh waits steal each other's tick.** The vblank
  handler sets bits 0x1 and 0x2 of `tick`; the display thread waits for
  0x1 and the decode loop for 0x2, but each wait clears **all** bits when
  it ends. Whichever thread wakes first wipes the other's bit, so the
  other can miss that refresh and wait for the next one.
- **Q-2402, the stop mode is overwritten at once.** `MovieDisplay_CheckStop`
  sets the ring's mode to 0xFF ("show everything") but the display thread
  then sets the mode to the clock's verdict before using it, so during the
  drain after a stop frames are still shown, dropped or held by the clock.
- **Q-2403, the read thread mixes bytes and packets.** When fewer than 32
  packets are free, the number of packets to put is the smaller of the
  free packets and the remaining **bytes**; with 32 or more free it is 32
  whatever remains. The end test is `sent` = `total` exactly, with `sent`
  counted in whole 2048-byte packets: a stream whose size is not a
  multiple of 2048 never reaches it, and the thread then runs until the
  stop request (0xFF) ends it, without signalling "all read".
- **Q-2404, opening a missing file is retried for ever.** `UmdFile_Open`
  gives up only on the five listed errors; "no such file" (0x80010002)
  and any other error are retried without end.
- **Q-2405, voice defaults never applied.** `Sas_Init` tests its
  "initialised" flag before each per-voice default (pitch, envelope,
  volumes) but sets the flag only after the loop, so no voice gets these
  defaults; voices keep the hardware's own initial state.
- **Q-2406, the time queue is unchecked.** `MovieDecoder_PushTime` and `MovieDecoder_PopTime`
  never check for a full or empty queue: overflow overwrites the oldest
  times and `count` goes above `capacity`; underflow reads a stale time
  and `count` goes negative.
- **Q-2407, a positive completion-wait result is taken as a byte count.**
  In `UmdFile_ReadAsync`, a non-zero result of the completion wait is
  used as the read's result; if it were positive it would be returned as
  "bytes read".

## Open questions

- Functions called here are on [movie.md](movie.md)
  (`SkinMeshRec_Get`, `Movie_PlayFile`, `Movie_DecodeLoop`, the
  `MovieSound_…` functions, the `MovieFile_…` callers of the `UmdFile_…`
  functions; the sound thread waits with `MovieEvents_WaitStart`) and
  [meshes.md](meshes.md). Still provisional:
  `VBlank_SetHandler` ([platform.md](platform.md));
  the caller of `Sas_Init` (it passes a grain of 256).
- Does anything set `delayFlag` ("display_delay_flag")? Nothing on this
  page does; if nothing does, `MovieDisplay_DelayRequested` is always 0.
- The ring buffer's read callback and the exact decoder error codes
  ("no access unit yet", 0x80618001, is handled by the caller): the PC
  decoder must report the same codes for the decode loop to behave the
  same.
- `Fpu_SetControl`: the value the PSP starts with (and so whether
  flush-to-zero is on) was not read; to check on the hardware, since it
  decides how denormal floats behave everywhere in the game.
- Error codes listed in the `UmdFile_…` entries were taken as numbers; their
  meanings (for example 0x80010013 "no device", 0x80010016 "invalid
  argument") follow the usual PSP error numbering and are not needed to
  reproduce the behaviour.

## Derived from

The functions named on each entry; their callers (the movie player, the
mixer thread, `System_Init`, the mesh and texture-set unpackers) read only
to name the objects, the bits and the arguments; the thread and object
name strings in the executable; the f32 arithmetic of `MovieDecoder_Init` checked
with a script (59.94006 → 3003).
