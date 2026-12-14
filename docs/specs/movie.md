# Movie player, transform nodes, colour conversion, effect libraries and chunk readers

This page covers one stretch of the original code that holds several small
subsystems side by side:

- **Movie player** (`Movie_…`, `MovieSound_…`, `MovieFile_…`): plays one
  `.pmf` movie file (PSP "PSMF" container: H.264 video plus ATRAC3plus
  audio) from start to end, with a skip button, on top of the PSP's MPEG
  library and three worker threads. `Movie_Play` ([startup.md](startup.md))
  is its only caller. The parts that decode, display and read ahead live
  in the functions just after this range (provisional names below).
- **View matrix** (`Render_SetViewMatrix`): hands the camera's view matrix
  to the graphics layer.
- **Transform nodes** (`Node_…`): the 0x110-byte hierarchy nodes used by
  the node sets of [audio-draw.md](audio-draw.md).
- **Colour conversion** (`RgbToHsv`, `HsvToRgb`): used by
  `Texture_AdjustPalette` ([platform.md](platform.md)).
- **Effect libraries** (`EffectLib_…`, `ParticleDef…`, `EffectTemplate…`):
  release, relocation and bucket registration of a particle effect library
  ([particles.md](particles.md)).
- **Chunk record readers** (`NodeReader_…`, `PatchRec_…`, `SkinRec_…`,
  `SkinMeshRec_…`): small accessors that find records inside packed model
  chunks for the builders of [meshes.md](meshes.md) and
  [audio-draw.md](audio-draw.md).

One entry per original function. All integers are little-endian; "u32",
"s32" and so on give width and signedness. Floats are IEEE single precision
and every operation rounds to single precision.

## Data

### Platform notes (what the PC engine replaces)

| PSP mechanism | Meaning on this page | PC engine |
|---------------|----------------------|-----------|
| PSP MPEG library (`sceMpeg…`: init, ring buffer, create, register stream, access units, stream offset and size queries, flush, delete, finish) | demuxing and decoding a `.pmf` file: one H.264 video stream (stream type 0) and one ATRAC3plus audio stream (stream type 1) | any PSMF demuxer plus H.264 and ATRAC3plus decoders; keep every decision this page makes on their results |
| kernel threads, priorities, start, wait-for-end, terminate-and-delete | the sound, display and read workers | ordinary threads or a cooperative loop; only the order of the steps matters |
| kernel semaphore (one count) | a lock | a mutex |
| kernel event flags | two 32-bit bit sets that workers set, read and wait on (see "Movie events") | condition variables or atomics |
| `sceKernelPowerTick` | keeps the console from dimming or sleeping | nothing |
| `sceKernelCheckCallback` | lets pending system callbacks run | nothing |
| `sceKernelDelayThread(1000)` | sleep about 1 ms | sleep about 1 ms |
| UMD drive status (bit 0x20 = ready) and "wait for drive ready" | the disc is in and readable | always ready |
| asynchronous open / read plus "wait for async" | open or read a file and collect the result | a synchronous call |
| audio channel 1, block length 0x800 samples, output at volume 0x8000 both sides | the movie's sound output | a stereo 16-bit stream |

### Movie player globals

| Name | Type | Meaning |
|------|------|---------|
| movieHasAudio | s32 | 1 while a movie is set up with its audio stream. `Movie_PlayFile` sets it to 1 at the start and nothing ever sets another value, so every "if movieHasAudio is 1" test on this page is true in the shipped game. |
| movieStatus | s32 | 10: normal; 1: the disc was found not ready during playback (the movie is restarted). Set to 10 by `Movie_PlayFile` before the first pass and after a restart, to 10 by a skip, to 1 by `Movie_DecodeLoop` |
| movieThreadSound, movieThreadDisplay, movieThreadRead | s32 | the three worker thread ids |
| soundBuffers | ptr[2] | two output buffers of `bufferSize` bytes the sound worker plays from in turn |
| soundBufferIndex | s32 | 0 or 1: the output buffer used next. Initial value 0; never reset on this page |
| soundFramesPlayed | s32 | count of sound blocks played (statistic; never read on this page) |
| soundIdleCount | s32 | count of 1 ms waits of the sound worker (statistic; never read on this page) |
| soundTimestampStep | s32 | 0x1053 (4179): the timestamp increment of one audio block, in 90 kHz ticks; set by `MovieSound_Init` |
| deviceMode | s32 | the file layer's device mode ([files.md](files.md)); 2 means "reading from the disc" |

Constants: ring buffer of 0x3C0 packets of 2048 bytes; the movie frame
buffer width is 0x200 pixels; the "no data yet" result of the MPEG library
is 0x80618001; the skip button is the PSP Start button (`Input_Value(8)`).

### Movie events (8 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | id | event set A |
| 0x04 | id | event set B |

Bits of set A used on this page:

| Bit | Set by | Meaning |
|-----|--------|---------|
| 0x01 | `Movie_CheckPrimed` | the buffers are primed: presentation may start |
| 0x02 | outside this page | the sound worker waits for it before playing |
| 0x04 | the read worker (outside) | the whole file has been read into the ring buffer |
| 0x08 | `Movie_DecodeLoop` | no more input: the ring buffer is empty and the file is fully read |
| 0x20 | `MovieSound_Thread` | the sound worker has finished |
| 0x800 | outside this page | a worker hit an error |

`MovieEvents_StopAll` sets bits 0x01–0x80 at once (value 0xFF) to release
every waiter. Set B bit 0x02 is the "tick" the decode loop waits for (and
clears) once per pass; it is set outside this page.

### Movie file (stack object of `Movie_PlayFile`)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | handle | the open file, negative when the open failed |
| 0x04 | char[…] | device | a device name compared with `disc0:` by `MovieFile_Read`, `MovieFile_ReadWait` and `MovieFile_Release`. **Nothing writes it** (see Q-2303). |

### Movie sound (0x28 bytes, `Mem_Alloc`)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | id | lock | a lock (semaphore named `sound_lockSema`, count 1) guarding `filled` |
| 0x04 | ptr | buffers | table of `count` pointers to decoded-audio buffers of `bufferSize` bytes (64-byte aligned) |
| 0x08 | ptr | timestamps | table of `count` u32 timestamps, one per buffer |
| 0x0C | s32 | writeIndex | the buffer the decoder fills next |
| 0x10 | s32 | readIndex | the buffer the sound worker plays next |
| 0x14 | s32 | filled | buffers decoded and not yet played |
| 0x18 | s32 | count | number of buffers (4 in the game) |
| 0x1C | s32 | bufferSize | bytes per buffer (the decoder's output size) |
| 0x20 | ptr | events | the movie events |
| 0x24 | s32 | lastTimestamp | the timestamp given to the last decoded block; never initialised on this page (see Q-2305) |

### Movie session (the objects `Movie_PlayFile` sets up)

| Name | Size | Meaning |
|------|------|---------|
| mpeg | handle | the MPEG library instance |
| ringbuffer | 0x2C bytes | the MPEG ring buffer descriptor (0x3C0 packets); its read callback is `Movie_RingbufferRead` with the movie file as its argument |
| videoStream, audioStream | handles | the registered streams (0 = none) |
| videoAu, audioAu | 0x18 bytes each | access-unit descriptors |
| path | 256 bytes | the full file name |
| file | see "Movie file" | |
| streamSize, streamOffset | s32 | from the file header |
| audioEsSize, audioOutSize | s32 | from the MPEG library: size of an audio elementary-stream buffer, size of one decoded audio block |
| display | 0x28 bytes | the display object (outside this page); its 0x18 = buffers in use, 0x1C = buffer count |
| reader | 0x10 bytes | the read-ahead object (outside); 0x08 ring buffer, 0x0C events |
| decoder | 0x20 bytes | the decode object (outside); 0x00 display, 0x04 movie sound |
| events | 8 bytes | the movie events |
| auContext | 0x10 bytes | video stream, video access unit, audio stream, audio access unit |
| ringData, mpegData, audioEsBuffer, videoEsBuffer | buffers | memory handed to the MPEG library |

Every one of these starts as 0 / none, except `path`, `file` and the
descriptors, which start undefined.

### Transform node (0x110 bytes)

Matrices are 4×4 f32, row-major, acting on row vectors ([math.md](math.md)).

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | matrix | inverseBind | the inverse of the node's world matrix at load time (written by the node set code) |
| 0x40 | matrix | skin | `inverseBind` × `world`, written by `Node_Update` |
| 0x80 | matrix | local | the node's matrix relative to its parent |
| 0xC0 | matrix | world | the node's matrix in model space |
| 0x100 | ptr | parent | the parent node, or none |
| 0x104 | s32 | parentIndex | −1 for a root node |
| 0x108 | u32 | value | a per-node value (written by the node set code) |

### Effect library fields used here

| Offset | Type | Meaning |
|--------|------|---------|
| 0x40 | ptr | texture set, or none |
| 0x44 | ptr | material set, or none |
| 0x48 | ptr | mesh set, or none |
| 0x4C | ptr | particle definition list, or none |
| 0x50 | ptr | effect template list, or none |

A **list** (both kinds) is 8 bytes: 0x00 `items` (pointer to `count`
pointers), 0x04 `count` (u32).

In a loaded library image every pointer above, every `items` pointer and
every entry of an `items` table is an offset from the image start until
`EffectLib_Bind` adds the image address.

Particle definition fields used here (the rest are in
[particles.md](particles.md)): 0x50 mesh pointer or none; 0x54 texture: a
pointer, none (0), or a global texture reference `0xFF000000 | index`;
0x58 u8 blend key (1 = additive); 0x94 s32 bucket index.

Effect template field used here: 0x80, a pointer or none.

### Particle buckets

The particle code's bucket table ([particles.md](particles.md)):
`bucketCount` (u32), `buckets` (array of 0x10-byte buckets: 0x00 texture,
0x04 list head, 0x08 s32 key, −1 = not yet keyed).

### Chunk readers

A **reader** is opened on a packed chunk by `Reader_Open`
([meshes.md](meshes.md)); its first word is the chunk's address. Every
chunk starts with a u32 record count; the records start at chunk + 0x10
and follow each other. Indices passed to the accessors are u32 and are not
checked against the count.

**Node record** (0x48 bytes each, fixed size):

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | s32 | parent index (−1 = none) |
| 0x04 | u32 | value |
| 0x08 | matrix | local matrix |

**Patch record** (chunk type 0x23), variable size:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | size of this record in bytes (distance to the next one) |
| 0x04 | u32 | vertex count |
| 0x08 | u32 | patch count |
| 0x0C | u32 | flags |
| 0x14, 0x18 | f32 | x min, x max |
| 0x1C, 0x20 | f32 | y min, y max |
| 0x24, 0x28 | f32 | z min, z max |
| 0x2C | 0x30 bytes each | vertices |
| after the vertices | 0x48 bytes each | patches |

**Skin record** (chunk type 9), variable size:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | vertex count |
| 0x10 | u32 | size of this record in bytes (distance to the next one) |
| 0x40 | 0x58 bytes each | vertices |
| after the vertices | 0x10 bytes each | triangles |

**Skin mesh record**, variable size:

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | u32 | size of this record in bytes |
| 0x04 | u32 | vertex count |
| 0x08 | u32 | group count |
| 0x0C | u32 | unknown (read and ignored by its caller) |
| 0x20, 0x24 | f32 | x min, x max |
| 0x28, 0x2C | f32 | y min, y max |
| 0x30, 0x34 | f32 | z min, z max |

### Functions outside this page

| Name | Meaning |
|------|---------|
| `Gu_SetMatrix(type, matrix)` | [gu.md](gu.md); type 1 is the view matrix |
| `mirrorFaces?` | u8 global of [meshes.md](meshes.md): the scene is drawn mirrored |
| `Movie_DecodeAudio(mpeg, auContext, decoder, first)` | decodes one audio access unit into the next free movie sound buffer; negative on error, 0x80618001 when no data is available yet |
| `Movie_DecodeVideo(mpeg, auContext, decoder)` | decodes one video access unit; same results |
| `Movie_DecodeRemaining(mpeg, decoder)` | decodes what is left at the end; negative on error, 0 when finished, positive while frames remain |
| `MovieDisplay_Init(display, 0x88000, 4, events)`, `MovieDisplay_Reset(display)`, `MovieDisplay_Free(display)`, `MovieDisplay_FreeCount(display)` | the display object; `FreeCount` is buffer count − buffers in use |
| `MovieDisplay_Thread` | the display worker (thread name `displayThread`) |
| `MovieReader_Init(reader, ringbuffer, events)`, `MovieReader_Reset(reader, size)` | the read-ahead object |
| `MovieReader_IsReady(reader)` | 1 if the file is fully read (events bit 0x04) or the ring buffer has no free space, else 0 |
| `MovieReader_IsDone(reader)` | 1 if events bit 0x04 is set, else 0 |
| `MovieReader_Thread` | the read worker (thread name `readThread`) |
| `MovieDecoder_Init(decoder, display, sound, 6)`, `MovieDecoder_Reset(decoder)`, `MovieDecoder_Free(decoder)` | the decode object |
| `MovieAu_Init(auContext, videoStream, videoAu, audioStream, audioAu)` | stores the four values |
| `MovieEvents_Init(events)`, `MovieEvents_Clear(events)`, `MovieEvents_Free(events)` | create, clear and delete the two event sets |
| `MovieEvents_Set(events, bits)`, `MovieEvents_Get(events, out)` | set bits of set A; read set A's bits |
| `MovieEvents_WaitTick(events)` | wait until set B has bit 0x02, then clear it |
| `MovieEvents_WaitStart(events)` | wait until set A has bit 0x02 (not cleared) |
| `UmdLock_Create()`, `UmdLock_Destroy()` | the disc access lock |
| `UmdFile_Open(path, mode, 0)`, `UmdFile_Read(handle, buffer, size)`, `UmdFile_ReadAsync(handle, buffer, size)` | disc file access with retries |
| `AudioOut_SetBlockLength(channel, samples)`, `AudioOut_Output(channel, left, right, buffer)` | [audio-draw.md](audio-draw.md) |
| `AudioOut_GetRestLength(channel)` | samples the channel still has to play |
| `Lib_MemCompare?(a, b, n)` | compares `n` bytes; 0 if equal |
| `TextureSet_Free`, `TextureSet_Load(set, base)`, `TextureSet_GetGlobal()` | [models.md](models.md); the global texture set's 0x04 is its item table |

## Functions

### Render_SetViewMatrix (matrix)

Original: func_089B8898

- **Description:** sends a camera view matrix to the graphics layer,
  converted to the graphics chip's axis convention.
- **Inputs:** `matrix`, 16 f32 (not modified).
- **Output:** none.
- **Reads / changes:** `mirrorFaces?`.
- **Behaviour:**
  1. Copy `matrix` into a local matrix `V`.
  2. If `mirrorFaces?` is not 0, negate the first value (x) of rows 0, 1
     and 2 of `V` (row 3 is left alone).
  3. Negate the third value (z) of all four rows of `V`.
  4. `Gu_SetMatrix(1, V)`.

### Movie_RingbufferRead (data, packets, file) -> s32

Original: func_089B88F0

- **Description:** the ring buffer's read callback: fills ring-buffer
  packets from the movie file.
- **Inputs:** `data`, destination; `packets`, s32 count of 2048-byte
  packets wanted; `file`, the movie file.
- **Output:** s32: packets read, −1 if a partial packet was read, or the
  read's negative error.
- **Behaviour:**
  1. `n` = `MovieFile_Read(file, data, packets × 2048)`.
  2. If `n` < 0, return `n`.
  3. If `n` is not a multiple of 2048, return −1. Otherwise return `n` /
     2048.

### Movie_CheckPrimed (decoder, reader, events) -> s32

Original: func_089B895C

- **Description:** during the start of playback, decides whether enough
  has been decoded to start presenting.
- **Inputs:** `decoder` (its 0x00 display, 0x04 movie sound); `reader`;
  `events`.
- **Output:** s32: 0 when primed (and bit 0x01 has been set), −1 otherwise.
- **Behaviour:**
  1. `full` is true when `MovieDisplay_FreeCount(display)` is 0 and, if
     `movieHasAudio` is 1, also `MovieSound_FreeCount(sound)` is 0 (each
     test is made only if the one before passed).
  2. If `full` and `MovieReader_IsReady(reader)` is not 0:
     `MovieEvents_Set(events, 0x01)` and return 0.
  3. Otherwise, if `MovieEvents_IsInputEnded(events)` is 1:
     `MovieEvents_Set(events, 0x01)` and return 0.
  4. Otherwise return −1.

### MovieEvents_IsInputEnded (events) -> s32

Original: func_089B8A54

- **Output:** s32: 1 if set A has bit 0x08, else −1.
- **Behaviour:** `MovieEvents_Get(events, bits)`; return 1 if `bits` AND
  0x08 is not 0, else −1.

### MovieEvents_CheckError (events) -> s32

Original: func_089B8A8C

- **Output:** s32: −1 if set A has bit 0x800, else 0.
- **Behaviour:** `MovieEvents_Get(events, bits)`; return −1 if `bits` AND
  0x800 is not 0, else 0.

### MovieEvents_StopAll (events) -> s32

Original: func_089B8AC4

- **Behaviour:** `MovieEvents_Set(events, 0xFF)`; return 0.

### Movie_DecodeLoop (mpeg, ringbuffer, auContext, reader, decoder, events, skipAfter) -> s32

Original: func_089B8AE4

- **Description:** the main thread's part of playback: waits for the first
  data, then decodes audio and video once per tick until the movie ends,
  the player skips it, the disc goes missing or an error occurs.
- **Inputs:** the session objects; `skipAfter`, s32: the skip button is
  accepted only once the pass counter exceeds it; negative means the movie
  cannot be skipped.
- **Output:** s32: 0 when the movie played to the end; 1 when it was
  skipped (`movieStatus` = 10) or the disc was found not ready before the
  start (`movieStatus` = 1); a negative error otherwise.
- **Reads / changes:** `deviceMode`, `movieHasAudio`, `movieStatus`,
  input.
- **Behaviour:** **[exact]** (order of tests)
  1. `priming` = −1, `firstAudio` = 1, `passes` = 0.
  2. Wait for data: while `MovieReader_IsReady(reader)` is not 1:
     1. If `deviceMode` is 2 and the disc drive is not ready: wait for it
        to be ready, set `movieStatus` to 1, `MovieEvents_StopAll(events)`
        and return 1.
     2. `MovieEvents_WaitTick(events)`.
  3. Main pass, repeated:
     1. Keep the console awake (PSP only).
     2. If `deviceMode` is 2 and the drive is not ready, wait for it to be
        ready (nothing else changes).
     3. If `priming` is not 0: `priming` =
        `Movie_CheckPrimed(decoder, reader, events)`. Otherwise:
        `passes` += 1; if `skipAfter` ≥ 0: `Input_Update()`, and if
        `skipAfter` < `passes` (signed) and `Input_Value(8)` (Start) is
        not 0: flush the video decoder (PSP `sceMpegAvcDecodeFlush`),
        `MovieEvents_StopAll(events)`, set `movieStatus` to 10 and return
        1.
     4. If `MovieReader_IsDone(reader)` is 1 and the ring buffer is empty
        (its free space equals all 0x3C0 packets):
        `MovieEvents_Set(events, 0x08)` and go to step 4.
     5. `r` = `MovieEvents_CheckError(events)`. If `r` is not 0:
        `MovieEvents_StopAll(events)` and return `r` (−1).
     6. If `movieHasAudio` is 1: `r` = `Movie_DecodeAudio(mpeg,
        auContext, decoder, firstAudio)`. If `r` ≥ 0, `firstAudio` = 0.
        Else if `r` is not 0x80618001: `MovieEvents_StopAll(events)` and
        return `r`.
     7. `r` = `Movie_DecodeVideo(mpeg, auContext, decoder)`. If `r` < 0
        and `r` is not 0x80618001: `MovieEvents_StopAll(events)` and
        return `r`.
     8. `MovieEvents_WaitTick(events)`; let system callbacks run (PSP
        only); next pass.
  4. Drain, repeated: `r` = `Movie_DecodeRemaining(mpeg, decoder)`. If
     `r` < 0: `MovieEvents_StopAll(events)` and return `r`. Then
     `MovieEvents_WaitTick(events)`. If `r` is 0:
     `MovieEvents_StopAll(events)` and return 0.

### Movie_ReadHeader (mpeg, file, sizeOut, offsetOut) -> s32

Original: func_089B8DCC

- **Description:** reads the file's first 2048 bytes and asks the MPEG
  library where the stream starts and how long it is.
- **Output:** s32: 0 on success, −1 on any failure.
- **Behaviour:**
  1. `MovieFile_Seek(file, 0, start)`; if the result (s64) is negative,
     return −1.
  2. `n` = `MovieFile_ReadWait(file, header, 2048)` into a 2048-byte local
     buffer; if `n` < 2048 (signed), return −1.
  3. Ask the MPEG library for the stream offset from `header`
     (`*offsetOut`); if that fails, return −1.
  4. Ask it for the stream size (`*sizeOut`); if that fails, return −1.
  5. `MovieFile_Seek(file, 0, start)`; if negative, return −1. Return 0.

The header format is the PSMF header; on PC the engine's demuxer reads the
same two values.

### Movie_PlayFile (name, skipAfter)

Original: func_089B8F14

- **Description:** plays one movie file to the end (or until skipped),
  blocking. Called by `Movie_Play` with a name such as
  `MOVIES/Intro.pmf`.
- **Inputs:** `name`, a file name relative to the game folder;
  `skipAfter`, s32, passed to `Movie_DecodeLoop`.
- **Output:** none (the caller ignores the result).
- **Reads / changes:** the movie globals, `deviceMode`, the heap, the
  display.
- **Behaviour:** **[exact]** (call order; every failure goes to the
  cleanup named)
  1. All session objects = none. If `deviceMode` is 2 and the drive is
     not ready, wait for it.
  2. `movieHasAudio` = 1. `path` = a copy of `File_BuildPath(name)`.
  3. Initialise the MPEG library; on failure go to cleanup B.
  4. `ringSize` = the memory a ring buffer of 0x3C0 packets needs; if
     negative go to cleanup B. `mpegSize` = the memory the MPEG instance
     needs; if negative go to cleanup B.
  5. `ringData` = `Mem_Alloc(ringSize)`, then `mpegData` =
     `Mem_Alloc(mpegSize)`; if either is 0, go to cleanup B.
  6. Build the ring buffer (0x3C0 packets in `ringData`, read callback
     `Movie_RingbufferRead` with `file`); on failure cleanup B. Create the
     MPEG instance in `mpegData` on that ring buffer, frame width 0x200;
     on failure cleanup B.
  7. `MovieFile_Init(file, path)` (always succeeds).
     `MovieFile_Open(file, path, 1)`; if negative, cleanup B.
  8. `Movie_ReadHeader(mpeg, file, streamSize, streamOffset)`; if not 0,
     cleanup B.
  9. `videoStream` = register stream type 0 (video), number 0; if 0,
     cleanup B. If `movieHasAudio` is 1: `audioStream` = register stream
     type 1 (ATRAC audio), number 0; if 0, cleanup B.
  10. `videoEsBuffer` = the library's video buffer; if none, cleanup B.
      Initialise `videoAu` with it; on failure cleanup B.
  11. If `movieHasAudio` is 1: query `audioEsSize` and `audioOutSize`
      (failure: cleanup B); `audioEsBuffer` = `Heap_Alloc(0x40,
      audioEsSize)` (0: cleanup B); initialise `audioAu` with it
      (failure: cleanup B).
  12. Each of the following is allocated with `Mem_Alloc`; if it returns
      0, go to cleanup A:
      1. `auContext` (0x10); `MovieAu_Init(auContext, videoStream,
         videoAu, audioStream, audioAu)`.
      2. `events` (8); `MovieEvents_Init(events)`.
      3. `display` (0x28); `MovieDisplay_Init(display, 0x88000, 4,
         events)`; if negative, cleanup A.
      4. If `movieHasAudio` is 1: `sound` (0x28);
         `MovieSound_Init(sound, audioOutSize, 4, events)`; if negative,
         cleanup A.
      5. `reader` (0x10); `MovieReader_Init(reader, ringbuffer,
         events)`; if negative, cleanup A.
      6. `decoder` (0x20); `MovieDecoder_Init(decoder, display, sound,
         6)`; if negative, cleanup A.
  13. Threads (PSP: the main thread drops to priority 0x3F): create the
      display worker (`MovieDisplay_Thread`, priority 0x3E), the read
      worker (`MovieReader_Thread`, 0x40) and, if `movieHasAudio` is 1,
      the sound worker (`MovieSound_Thread`, 0x3D, the highest of the
      four). All have 0x800-byte stacks.
  14. `movieStatus` = 10. Playback pass, repeated:
      1. `MovieFile_Seek(file, streamOffset (sign-extended), start)`; if
         negative, go to step 15.
      2. If `movieHasAudio` is 1, `MovieSound_Reset(sound)`.
         `MovieDisplay_Reset(display)`; `MovieReader_Reset(reader,
         streamSize)`; `MovieDecoder_Reset(decoder)`;
         `MovieEvents_Clear(events)`.
      3. Start the sound worker (if `movieHasAudio` is 1) with `decoder`,
         then the display worker with `decoder`, then the read worker with
         `reader`.
      4. `r` = `Movie_DecodeLoop(mpeg, ringbuffer, auContext, reader,
         decoder, events, skipAfter)`.
      5. If `r` is 0: wait for the sound (if `movieHasAudio` is 1),
         display and read workers to end; go to step 15.
      6. If `r` < 0, go to step 15.
      7. If `movieStatus` is 1 (the disc was missing): wait for the sound
         (if `movieHasAudio`), display and read workers to end; flush all
         streams (failure: go to step 15); set `movieStatus` to 10 and
         repeat the playback pass (the movie starts again from its
         beginning). **[quirk Q-2306]**
      8. Else if `movieStatus` is 10, go to step 15. Any other value
         repeats the pass (cannot happen).
  15. Stop: wait for the sound (if `movieHasAudio` is 1), display and read
      workers to end (again, if step 14.5 already did), then delete the
      sound (if `movieHasAudio`), display and read workers.
  16. Cleanup A, in this order, each only if the object is not none:
      `reader` (its release does nothing, then `Heap_Free`);
      `MovieDecoder_Free(decoder)` and `Heap_Free`;
      `MovieSound_Free(sound)` and `Heap_Free`;
      `MovieDisplay_Free(display)` and `Heap_Free`;
      `MovieEvents_Free(events)` and `Heap_Free`; `Heap_Free` of
      `auContext`.
  17. Cleanup B: if `movieHasAudio` is 1 and `audioEsBuffer` is set,
      `Heap_Free` it. If `videoEsBuffer` is set, give it back to the
      library. Unregister `videoStream` if set, and `audioStream` if set
      and `movieHasAudio` is 1. `MovieFile_Close(file)`;
      `MovieFile_Release(file)`. Delete the MPEG instance, destroy the
      ring buffer, shut the MPEG library down. `Heap_Free` of `mpegData`
      if set, then of `ringData` if set. **[quirk Q-2304]**
  18. Twice: `Render_BeginFrame(1, 1)`, `Render_Flush(0)`,
      `Render_EndFrame(1)` (two cleared frames to wipe the last movie
      picture).

### MovieSound_Reset (sound) -> s32

Original: func_089B97FC

- **Behaviour:** `soundFramesPlayed` = 0; `soundIdleCount` = 0;
  `writeIndex`, `readIndex` and `filled` = 0. Return 0. (`lastTimestamp`,
  `soundBufferIndex` are not touched.)

### MovieSound_Free (sound) -> s32

Original: func_089B9820

- **Behaviour:**
  1. Delete `lock`.
  2. If `buffers` is set: for `i` from 0 while `i` < `count` (signed,
     re-read): if entry `i` is set, `Heap_Free(address of entry i)`. Then
     `Heap_Free(address of buffers)`.
  3. If `timestamps` is set, `Heap_Free(address of timestamps)`.
  4. For `k` = 0, 1: if `soundBuffers[k]` is set, `Heap_Free(address of
     soundBuffers[k])`. Return 0.

### MovieSound_GetWriteBuffer (sound, out) -> s32

Original: func_089B9914

- **Behaviour:** `f` = `MovieSound_FreeCount(sound)`. If `f` > 0 (signed),
  `*out` = `buffers[writeIndex]`; else `*out` = 0. Return `f` (the
  original sets no result of its own; this is the value left over).

### MovieSound_SetTimestamp (sound, timestamp) -> s32

Original: func_089B996C

- **Inputs:** `timestamp`, s32; −1 means "none".
- **Behaviour:** **[exact]** If `timestamp` is −1, `timestamp` =
  `lastTimestamp` + `soundTimestampStep` (32-bit wrap-around). Then
  `lastTimestamp` = `timestamp` and `timestamps[writeIndex]` =
  `timestamp`. Return 0.

### MovieSound_GetReadTimestamp (sound, out) -> s32

Original: func_089B99A4

- **Behaviour:** `*out` = `timestamps[readIndex]`; return 0.

### MovieSound_Commit (sound) -> s32

Original: func_089B99C4

- **Description:** marks the buffer just filled as ready to play.
- **Behaviour:** under `lock`: `filled` += 1. Then (outside the lock)
  `writeIndex` = (`writeIndex` + 1) mod `count` (signed remainder). Return
  0.

### MovieSound_FreeCount (sound) -> s32

Original: func_089B9A2C

- **Output:** `count` − `filled` (s32).

### MovieSound_FilledCount (sound) -> s32

Original: func_089B9A3C

- **Output:** `filled`.

### MovieSound_IsInputEnded (sound) -> s32

Original: func_089B9A44

- **Behaviour:** `MovieEvents_Get(events, bits)`; return 1 if `bits` AND
  0x08 is not 0, else 0.

### MovieSound_Thread (argSize, arg) -> s32

Original: func_089B9A80

- **Description:** the sound worker: plays decoded audio buffers in order
  until the input has ended and every buffer has been played.
- **Inputs:** `arg`, the address of a pointer to the decoder; `sound` =
  the decoder's 0x04.
- **Behaviour:**
  1. `MovieEvents_WaitStart(events)`.
  2. Repeat:
     1. If `MovieSound_IsInputEnded(sound)` is not 0 and
        `MovieSound_FilledCount(sound)` is 0, leave the loop.
     2. If `MovieSound_FilledCount(sound)` > 0 (signed, read again):
        `MovieSound_PlayNext(sound)`; under `lock`, `filled` −= 1;
        `soundFramesPlayed` += 1.
     3. Otherwise `soundIdleCount` += 1 and sleep 1 ms.
  3. While `AudioOut_GetRestLength(1)` is not 0, sleep 1 ms.
  4. `MovieEvents_Set(events, 0x20)`; end the thread (result 0).

### MovieSound_Output (sound, source) -> s32

Original: func_089B9B94

- **Behaviour:** **[exact]**
  1. Copy `bufferSize` bytes from `source` to
     `soundBuffers[soundBufferIndex]` (`Lib_MemCopy`).
  2. `readIndex` = (`readIndex` + 1) mod `count` (signed remainder).
  3. `AudioOut_Output(1, 0x8000, 0x8000,
     soundBuffers[soundBufferIndex])` (blocks until the channel takes it).
  4. `soundBufferIndex` = `soundBufferIndex` XOR 1. Return 0.

### MovieSound_PlayNext (sound) -> s32

Original: func_089B9C30

- **Behaviour:** `MovieSound_Output(sound, buffers[readIndex])`; return 0.

### MovieSound_Init (sound, bufferSize, count, events) -> s32

Original: func_089B9C60

- **Description:** prepares the movie sound object and the audio output.
- **Inputs:** `bufferSize`, s32; `count`, s32 (4); `events`.
- **Output:** s32: 0, or −1 on failure (see Q-2305).
- **Behaviour:**
  1. `buffers` = none, `timestamps` = none, `soundBuffers[0]` and
     `soundBuffers[1]` = none. `result` = 0.
  2. If `AudioOut_SetBlockLength(1, 0x800)` is not 0: `result` = −1, go
     to step 9.
  3. `lock` = a new lock (count 1, maximum 1).
  4. `buffers` = `Mem_Alloc(count × 4)`; if 0, `result` = −1, go to step
     9.
  5. Set each of the `count` entries to 0; then for each entry `i` in
     order: entry `i` = `Heap_Alloc(0x40, bufferSize)`; if 0, `result` =
     −1, go to step 9.
  6. `timestamps` = `Mem_Alloc(count × 4)`; if 0, `result` = −1, go to
     step 9.
  7. For `k` = 0, 1: `soundBuffers[k]` = `Mem_Alloc(bufferSize)`; if 0, go
     to step 9 with `result` still 0. **[quirk Q-2305]**
  8. `bufferSize`, `count` and `events` fields = the inputs;
     `soundTimestampStep` = 0x1053. Return 0.
  9. Failure cleanup: if `buffers` is set: for `i` from 0 while `i` <
     the `count` **field** (signed, re-read; not yet written, see
     Q-2305): if entry `i` is set, `Heap_Free(address of entry i)`; then
     `Heap_Free(address of buffers)`. If `timestamps` is set,
     `Heap_Free(address of timestamps)`. For `k` = 0, 1, if
     `soundBuffers[k]` is set, `Heap_Free` it. Return `result`. (The lock
     is not deleted here.)

### MovieFile_Init (file, path) -> s32

Original: func_089B9EEC

- **Behaviour:** if the first 6 bytes of `path` are `disc0:`
  (`Lib_MemCompare?`), `UmdLock_Create()`. Return 1. `file` is not
  touched.

### MovieFile_Open (file, path, mode) -> s32

Original: func_089B9F2C

- **Description:** opens the movie file on the device its path names.
- **Output:** s32: 1 on success, −1 on failure.
- **Behaviour:**
  1. If `path` starts with `host0:` (6 bytes) or, failing that, `ms0:` (4
     bytes): open it read-only with flags `mode` and wait for the result.
     `handle` = the open's result (or the wait's own non-zero result if
     the wait itself failed). If `handle` ≥ 0 return 1; otherwise print
     `fatal error : sceIoOpen() 0x%x\n` with `handle` (`Lib_Printf`) and
     return −1.
  2. Else if it starts with `disc0:` (6 bytes): `handle` =
     `UmdFile_Open(path, mode, 0)` and return 1 without checking it.
     **[quirk Q-2308]**
  3. Otherwise print `fatal error : not supported device\n` and return
     −1.
- **PC:** open the file read-only; return 1 or −1. The game always uses a
  `disc0:` path in the shipped configuration.

### MovieFile_Close (file) -> s32

Original: func_089BA048

- **Behaviour:** if `handle` ≥ 0, close it and return the close's result;
  else return −1.

### MovieFile_Release (file) -> s32

Original: func_089BA07C

- **Behaviour:** if the `device` field equals `disc0:` (string compare),
  `UmdLock_Destroy()`. Return 1. **[quirk Q-2303]**

### MovieFile_Read (file, buffer, size) -> s32

Original: func_089BA0C0

- **Behaviour:** if the `device` field equals `disc0:`, return
  `UmdFile_Read(handle, buffer, size)`; otherwise read up to `size` bytes
  and return the count read or a negative error. **[quirk Q-2303]**
- **PC:** a plain read.

### MovieFile_ReadWait (file, buffer, size) -> s32

Original: func_089BA130

- **Behaviour:** if the `device` field equals `disc0:`, return
  `UmdFile_ReadAsync(handle, buffer, size)`. Otherwise start an
  asynchronous read; if starting fails return its negative result; wait
  for it; if the wait returns non-zero, return that; else return the
  read's result (bytes read). **[quirk Q-2303]**
- **PC:** a plain read.

### MovieFile_Seek (file, offset, whence) -> s64

Original: func_089BA1D8

- **Inputs:** `offset`, s64; `whence`, 0 = from the start.
- **Behaviour:** seek `handle`; return the new position (s64) or a
  negative error.

### Node_Init (node, matrix, parent, parentIndex)

Original: func_089BA1F4

- **Description:** sets up one transform node.
- **Inputs:** `node`; `matrix`, 16 f32; `parent`, a node or none;
  `parentIndex`, s32.
- **Behaviour:**
  1. Copy the 16 values of `matrix` to `local`.
  2. `parent` field = `parent`; `parentIndex` field = `parentIndex`.
  3. If `parent` is not none, `Node_SetParent(parent, node)`.

Other pages call this `Frame_Init` in [audio-draw.md](audio-draw.md); it is
not the `Frame_Init` of [models.md](models.md).

### Node_SetParent (parent, node)

Original: func_089BA2EC

- **Behaviour:** `node`'s `parent` field = `parent`.

### Node_Update (node)

Original: func_089BA2F4

- **Description:** recomputes a node's world and skin matrices from its
  parent's world matrix.
- **Behaviour:** (`Matrix_Multiply(out, a, b)` gives out = a × b, see
  [audio-draw.md](audio-draw.md))
  1. If `parentIndex` is −1, `world` = a copy of `local`. Otherwise
     `Matrix_Multiply(world, parent's world, local)`. The test is on
     `parentIndex`, not on the `parent` pointer. **[quirk Q-2302]**
  2. `Matrix_Multiply(skin, world, inverseBind)`.

### HsvToRgb (h, s, v, rOut, gOut, bOut)

Original: func_089BA418

- **Description:** converts hue (degrees), saturation and value (0–1) to
  red, green and blue (0–1).
- **Inputs:** `h`, `s`, `v`: f32; three f32 outputs.
- **Behaviour:** **[exact]** (single precision throughout)
  1. Wrap the hue:
     - If `h` < 0: `k` = truncate((360 − `h`) / 360) as s32; `h` = `h` +
       float(`k` × 360).
     - Else if `h` is not < 360: `k` = truncate(`h` / 360); `h` = `h` −
       float(`k` × 360).
     (Only one of the two is done; the result is not checked again.)
  2. If `s` = 0: all three outputs = `v`. Done.
  3. `x` = `h` / 60; `i` = truncate(`x`) as s32; `f` = `x` − float(`i`).
     `p` = `v` × (1 − `s`); `q` = `v` × (1 − `f` × `s`); `t` = `v` × (1 −
     `s` × (1 − `f`)).
  4. By `i`: 0 → (`v`, `t`, `p`); 1 → (`q`, `v`, `p`); 2 → (`p`, `v`,
     `t`); 3 → (`p`, `q`, `v`); 4 → (`t`, `p`, `v`); 5 → (`v`, `p`, `q`)
     as (r, g, b). If `i` is outside 0–5 (compared unsigned), nothing is
     written. **[quirk Q-2300]**

### RgbToHsv (r, g, b, hOut, sOut, vOut)

Original: func_089BA5A8

- **Description:** converts red, green, blue (0–1) to hue (degrees 0–360),
  saturation and value.
- **Behaviour:** **[exact]**
  1. `max` = `r`, `which` = 0. If not (`g` ≤ `max`): `max` = `g`, `which`
     = 1. If not (`b` ≤ `max`): `max` = `b`, `which` = 2.
  2. `min` = `r`; if `g` < `min`, `min` = `g`; if `b` < `min`, `min` =
     `b`. `d` = `max` − `min`.
  3. `vOut` = `max`. If `max` = 0: `sOut` = 0, `hOut` = 0; done.
  4. `s` = `d` / `max`; `sOut` = `s`. If `s` = 0: `hOut` = 0; done.
  5. `h` = (`g` − `b`) / `d` if `which` is 0; (`b` − `r`) / `d` + 2 if 1;
     (`r` − `g`) / `d` + 4 if 2.
  6. `h` = `h` × 60, store it; if `h` < 0, `hOut` = `h` + 360.

### EffectLib_Release (lib)

Original: func_089BA6E8

- **Description:** frees everything an effect library owns.
- **Behaviour:** in this order, each only if the field is set:
  1. Texture set (0x40): `TextureSet_Free(set)`, then `Heap_Free(address
     of 0x40)`.
  2. Material set (0x44): `MaterialSet_Free(set)`, `Heap_Free(address of
     0x44)`.
  3. Particle definition list (0x4C): `ParticleDefList_Free(list)`,
     `Heap_Free(address of 0x4C)`.
  4. Effect template list (0x50): `EffectTemplateList_Free(list)`,
     `Heap_Free(address of 0x50)`.
  5. Mesh set (0x48): `MeshSet_Free(set)`, `Heap_Free(address of 0x48)`.

### EffectLib_RegisterBuckets (lib)

Original: func_089BA794

- **Description:** gives every particle definition of the library a
  render bucket for its texture and blend key, sharing buckets.
- **Reads / changes:** `bucketCount`, `buckets`, definition 0x94.
- **Behaviour:** **[exact]** for `i` from 0 while `i` < the definition
  list's `count` (u32; the list is re-read from 0x4C every pass):
  1. `d` = `ParticleDefList_Get(list, i)`.
  2. For `j` from 0 while `j` < `bucketCount` (u32, read once): if
     bucket `j`'s texture equals `d`'s texture (0x54) and its key is −1 or
     equals `d`'s blend key (0x58): set bucket `j`'s key to the blend key,
     `d`.0x94 = `j`, and stop searching.
  3. If no bucket matched, `d`.0x94 = `Particles_AddBucket(texture,
     blend key)`.

### EffectLib_Bind (lib, base)

Original: func_089BA898

- **Description:** turns the offsets of a loaded library image into
  addresses and binds its resources. The game passes the library itself
  as `base`.
- **Behaviour:**
  1. `g` = `TextureSet_GetGlobal()`; `globals` = `g`'s item table (0x04)
     if `g` is set, else none.
  2. If 0x40 is set: add `base`; `TextureSet_Load(set, base)`.
  3. If 0x44 is set: add `base`; `MaterialSet_Load(set, base, g's item
     table or none)` (read again from `g`).
  4. If 0x48 is set: add `base`; `MeshSet_Load(set, base, 0)`.
  5. If 0x4C is set: add `base`; `ParticleDefList_Relocate(list, base,
     globals)`.
  6. If 0x50 is set: add `base`; `EffectTemplateList_Relocate(list,
     base)`.

### EffectTemplate_Relocate (template, base)

Original: func_089BA990

- **Behaviour:** if the template's 0x80 is set, add `base` to it.

### EffectTemplateList_Free (list)

Original: func_089BA9AC

- **Behaviour:** for `i` from 0 while `i` < `count` (u32, re-read):
  `Heap_Free(address of items[i])` (`items` re-read). Then, if `items` is
  set, `Heap_Free(address of items)`. `count` = 0.

### EffectTemplateList_Relocate (list, base)

Original: func_089BAA28

- **Behaviour:** if `items` is 0, return. `items` += `base`. For `i` from 0
  while `i` < `count` (u32, re-read): `items[i]` += `base`;
  `EffectTemplate_Relocate(items[i], base)`.

### ParticleDef_Relocate (def, base, globals)

Original: func_089BAAC4

- **Behaviour:** **[exact]**
  1. Read `tex` = 0x54 first.
  2. If the mesh pointer (0x50) is set, add `base` to it.
  3. If `tex` AND 0xFF000000 is 0xFF000000: if `globals` is set, 0x54 =
     `globals[tex AND 0xFFFFFF]` (no range check); otherwise 0x54 is left
     as it is.
  4. Otherwise, if `tex` is not 0, 0x54 = `tex` + `base`.

### ParticleDefList_Free (list)

Original: func_089BAB24

- **Behaviour:** identical to `EffectTemplateList_Free`.

### ParticleDefList_Get (list, index) -> def

Original: func_089BABA0

- **Output:** `items[index]` if `index` < `count` (u32), else 0.

### ParticleDefList_Relocate (list, base, globals)

Original: func_089BABD0

- **Behaviour:** if `items` is 0, return. `items` += `base`. For `i` from 0
  while `i` < `count` (u32, re-read): `items[i]` += `base`;
  `ParticleDef_Relocate(items[i], base, globals)`.

### NodeReader_Parent (reader, index) -> s32

Original: func_089BAC7C

- **Output:** the parent index of node record `index`: the s32 at chunk +
  0x10 + `index` × 0x48.

### NodeReader_Value (reader, index) -> u32

Original: func_089BAC9C

- **Output:** the u32 at chunk + 0x10 + `index` × 0x48 + 4.

### NodeReader_Matrix (reader, index) -> matrix address

Original: func_089BACBC

- **Output:** the address chunk + 0x10 + `index` × 0x48 + 8.

### PatchRec_BoundsX (reader, index, minOut, maxOut)

Original: func_089BACDC

- **Behaviour:** find patch record `index`: start at chunk + 0x10 and step
  `index` times by the size word of the current record. `*minOut` = its
  f32 at 0x14. Find the record again the same way; `*maxOut` = its f32 at
  0x18.

### PatchRec_BoundsY (reader, index, minOut, maxOut)

Original: func_089BAD48

- **Behaviour:** as `PatchRec_BoundsX` with 0x1C and 0x20.

### PatchRec_BoundsZ (reader, index, minOut, maxOut)

Original: func_089BADB4

- **Behaviour:** as `PatchRec_BoundsX` with 0x24 and 0x28.

### PatchRec_Flags (reader, index) -> u32

Original: func_089BAE20

- **Output:** the u32 at 0x0C of patch record `index` (found as in
  `PatchRec_BoundsX`).

### PatchRec_VertexCount (reader, index) -> u32

Original: func_089BAE54

- **Output:** the u32 at 0x04 of patch record `index`.

### PatchRec_PatchCount (reader, index) -> u32

Original: func_089BAE88

- **Output:** the u32 at 0x08 of patch record `index`.

### PatchRec_Vertex (reader, index, vertex) -> address

Original: func_089BAEBC

- **Output:** record + 0x2C + `vertex` × 0x30.

### PatchRec_Patch (reader, index, patch) -> address

Original: func_089BAF00

- **Output:** record + 0x2C + (vertex count) × 0x30 + `patch` × 0x48.

### SkinRec_Vertex (record, vertex) -> address

Original: func_089BAF58

- **Inputs:** `record`, a skin record address (not a reader).
- **Output:** `record` + 0x40 + `vertex` × 0x58.

### SkinRec_Triangle (record, triangle) -> address

Original: func_089BAF78

- **Output:** `record` + 0x40 + (u32 at `record` + 0) × 0x58 + `triangle`
  × 0x10.

### SkinRec_Get (reader, index) -> record

Original: func_089BAFA4

- **Output:** start at chunk + 0x10; `index` times (u32 count) step by the
  u32 at 0x10 of the current record. Return that record's address.

### SkinMeshRec_Get (reader, index) -> record

Original: func_089BAFD8

- **Output:** start at chunk + 0x10; `index` times step by the u32 at 0x00
  of the current record. Return that address.

### SkinMeshRec_BoundsX (reader, index, minOut, maxOut)

Original: func_089BB00C

- **Behaviour:** `*minOut` = the f32 at 0x20 of `SkinMeshRec_Get(reader,
  index)`; then `*maxOut` = the f32 at 0x24 of `SkinMeshRec_Get(reader,
  index)` (looked up again).

### SkinMeshRec_BoundsY (reader, index, minOut, maxOut)

Original: func_089BB070

- **Behaviour:** as `SkinMeshRec_BoundsX` with 0x28 and 0x2C.

### SkinMeshRec_BoundsZ (reader, index, minOut, maxOut)

Original: func_089BB0D4

- **Behaviour:** as `SkinMeshRec_BoundsX` with 0x30 and 0x34.

### SkinMeshRec_Word0C (reader, index) -> u32

Original: func_089BB138

- **Output:** the u32 at 0x0C of `SkinMeshRec_Get(reader, index)`.

### SkinMeshRec_VertexCount (reader, index) -> u32

Original: func_089BB158

- **Output:** the u32 at 0x04 of `SkinMeshRec_Get(reader, index)`.

### SkinMeshRec_GroupCount (reader, index) -> u32

Original: func_089BB178

- **Output:** the u32 at 0x08 of `SkinMeshRec_Get(reader, index)`.

## Quirks

- **Q-2300 (`HsvToRgb`), hue of exactly 360 writes nothing.** The hue is
  wrapped once, by a formula that for negative hues adds one 360 too many
  when the hue is an exact negative multiple of 360 (−360 becomes 360,
  −720 becomes 360), and a tiny negative hue such as −0.00001 rounds to
  360.0. A hue of 360 gives sector 6, and the function then writes none
  of its three outputs, so the caller's variables keep what they held
  before (in `Texture_AdjustPalette`, the colour from before the
  conversion). Only when `s` is 0 is the sector not used.
- **Q-2302 (`Node_Update`), root test by index.** A node is treated as a
  root only when its parent index is −1. A node with another index but no
  parent pointer would read a parent world matrix from address 0xC0; the
  game's data never has one (the node set code derives both from the same
  index). The engine keeps the index test.
- **Q-2303 (`MovieFile_Read`, `MovieFile_ReadWait`,
  `MovieFile_Release`), device name never written.** These compare the
  movie file's `device` field with `disc0:`, but nothing writes that
  field: it is whatever was on the stack. In practice the comparison
  fails, so reads go through the plain file calls (without the disc
  retry wrapper) and the disc lock created by `MovieFile_Init` is never
  destroyed. The PC engine reads the file plainly and has no disc lock,
  which gives the same result.
- **Q-2304 (`Movie_PlayFile`), cleanup of things never set up.** A
  failure in steps 3–7 reaches cleanup B before the file is opened: the
  original then closes whatever handle value the stack held (if it is
  ≥ 0), deletes an MPEG instance and ring buffer that were never created
  and shuts the library down. The engine must just skip what was not set
  up; nothing visible depends on it (the movie is simply not shown).
- **Q-2305 (`MovieSound_Init`), failed output buffers count as
  success, and an unset count.** If either output buffer cannot be
  allocated, everything is freed but the function returns 0, and
  `Movie_PlayFile` carries on with freed sound buffers. The failure
  cleanup also loops over the `count` field before it has been written
  (its value is whatever the heap block held). `lastTimestamp` is never
  initialised either, so the first audio block without a timestamp gets
  an arbitrary one. With the game's memory budget none of the allocations
  fail; the engine may treat a failure as −1 but must give the first
  untimed block a timestamp based on an unspecified start value (see Open
  questions).
- **Q-2306 (`Movie_PlayFile`), disc removal restarts the movie.** If the
  disc drive is found not ready while waiting for the first data, the
  decode loop waits for the disc, and the movie is then played again from
  its start (the workers are restarted). Removal later in the movie only
  pauses the loop until the drive is ready. On PC the drive is always
  ready, so this never happens.
- **Q-2308 (`MovieFile_Open`), disc open not checked.** For a `disc0:`
  path the open's result is stored but the function returns 1 even if it
  failed; the failure only shows when `Movie_ReadHeader`'s first seek
  fails. The PC engine returns −1 at once if the open fails, which reaches
  the same cleanup with no visible difference.

## Open questions

- What sets events bit 0x02 (the sound worker's start signal), bit 0x800
  and set B's tick bit (probably the display worker and the vertical-blank
  handler installed by `MovieEvents_Init`). They belong to the functions
  just after this range.
- `lastTimestamp` (sound 0x24) starts with whatever the heap block held;
  after a free the game's heap fills memory with 0xBC, so it is most
  likely 0xBCBCBCBC on the first movie. Whether the timestamps matter for
  what is seen or heard depends on the display worker (outside this page).
- Provisional names used here for functions outside this page:
  `Movie_DecodeAudio`, `Movie_DecodeVideo`, `Movie_DecodeRemaining`,
  `MovieDisplay_Init`, `MovieDisplay_Reset`, `MovieDisplay_Free`,
  `MovieDisplay_FreeCount`, `MovieDisplay_Thread`, `MovieReader_Init`,
  `MovieReader_Reset`, `MovieReader_IsReady`, `MovieReader_IsDone`,
  `MovieReader_Thread`, `MovieDecoder_Init`, `MovieDecoder_Reset`,
  `MovieDecoder_Free`, `MovieAu_Init`, `MovieEvents_Init`,
  `MovieEvents_Clear`, `MovieEvents_Free`, `MovieEvents_Set`,
  `MovieEvents_Get`, `MovieEvents_WaitTick`, `MovieEvents_WaitStart`,
  `UmdLock_Create`, `UmdLock_Destroy`, `UmdFile_Open`, `UmdFile_Read`,
  `UmdFile_ReadAsync`, `AudioOut_SetBlockLength`, `AudioOut_Output`,
  `AudioOut_GetRestLength`, `Lib_MemCompare?`, `TextureSet_Free`,
  `TextureSet_Load`, `TextureSet_GetGlobal`, `Reader_Open`,
  `mirrorFaces?`.
- The skip delay `skipAfter` that `Movie_Play` passes for each movie, and
  how long one decode pass lasts (one tick of set B), decide how soon
  Start can skip a movie; to be measured on the running game.

## Derived from

- The original code of the functions listed, their callers (`Movie_Play`,
  `Camera_LookAt`, `Camera_SetMatrix`, `Nodes_Load`, `Nodes_Update`,
  `Nodes_Save`, `Texture_AdjustPalette`, `EffectLibs_Clear`,
  `EffectLibs_Add`, `PatchSet_Unpack`, `SkinSet_Unpack`, `Skin_Build`,
  `SkinMeshSet_Unpack`) and the movie functions just after this range, to
  learn what the event bits and objects mean.
- The strings `displayThread`, `readThread`, `soundThread`,
  `sound_lockSema`, `disc0:`, `host0:`, `ms0:` and the two error messages
  in the executable's data.
