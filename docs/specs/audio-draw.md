# Audio voices, music streams, draw helpers and material lists

The block of low-level code that sits just before the render-state setters
of [system.md](system.md). It holds four groups of functions:

- **Music and speech streams**: two ATRAC3 streams, each decoded and played
  by its own thread (start, stop, pause, the decoding thread itself).
- **Sound voices**: the table of 64 playing sounds, loading samples and
  sample banks, sound groups, the three volume settings, the 3-D listener,
  and the once-per-frame update that hands sounds to the hardware mixer.
- **Draw helpers**: the vertex pool, the 2-D primitive helpers (lines,
  triangles, strips, rectangles) that add the screen offset, the 3-D
  helpers that make positions relative to the camera, camera-facing
  billboards, and the frame begin / end functions.
- **Node hierarchies and material lists**: a small set of functions on an
  array of 0x110-byte transform nodes, the texture-animation words and the
  compiled command list of a material (the material record is on
  [system.md](system.md)), and three maths helpers (a cosine table
  lookup, the identity matrix, matrix product).

One entry per original function; *when* the game calls them belongs to the
pages of their callers. Names from [files.md](files.md) (`Heap_Alloc`,
`Heap_AllocFromEnd`, `Heap_Free`, `File_Open`, `File_Close`,
`File_ReadSectors`, `File_GetInfo`, `Lib_StrCaseCmp`, `Lib_StrCopy`,
`Lib_MemCopy`, `bundleLoaded`), [system.md](system.md)
(`Render_SetCamera`, `Materials_ForgetCurrent`, `FileQueue_Cancel`, the
render globals and the material record), [platform.md](platform.md)
(`Volatile_Alloc`, `Volatile_Free`, `Math_FloorLog2`, the texture object)
and [gu.md](gu.md) (all `Gu_…` operations) are used unchanged.

## Data

All integers are little-endian. Colours are 32-bit words: bits 0–7 red,
8–15 green, 16–23 blue, 24–31 alpha.

### Platform notes (what the PC engine replaces)

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| the hardware sound mixer ("SAS": `Sas_…?` operations below), 32 voices | the engine's software mixer with the same voice model: a voice plays one ADPCM (VAG) sample, at a pitch, with a left/right volume and a left/right effect-send volume |
| ATRAC3 decoder (`Atrac_…?`) | any decoder that turns the `.at3` file into 16-bit stereo PCM in the same chunk sizes (see `Stream_Thread`) |
| audio output channel, blocking output of one block | an audio stream that accepts blocks of 2048 stereo frames (0x2000 bytes) and blocks while its queue is full |
| kernel threads and event flags | engine threads (or any equivalent scheduling) and a set of request bits that the thread takes and clears |
| writing back / invalidating the data cache | nothing to do on PC |
| vertical blank count, waiting for vertical blank, sleeping 1000 µs | the display's frame counter, waiting for the next display refresh, a 1 ms sleep |

| Operation | Effect |
|-----------|--------|
| `Sas_SetVoice?(voice, data, size, loop)` | give a voice its sample data (`size` bytes of VAG ADPCM, no header); `loop` 1 = loop |
| `Sas_SetPitch?(voice, pitch)` | pitch, 0x1000 = 44 100 Hz (maximum 0x1000 here) |
| `Sas_SetADSR?(voice, mask, a1, a2, r1, r2)` | envelope; this page always passes (0xF, 0x40000000, 0, 0, 0x10000000) |
| `Sas_SetVolume?(voice, left, right, effectLeft, effectRight)` | volumes, 0x1000 = full |
| `Sas_SetReverbOn?(dry, wet)` | turn the dry / wet (reverb) paths on (1) or off (0) |
| `Sas_SetReverbVolume?(left, right)` | reverb return volume, 0x1000 = full |
| `AudioOut_SetBlockLength?(channel, samples)` | output block length of a channel |
| `AudioOut_Output?(channel, left, right, buffer)` | play one block of 16-bit stereo at volumes 0–0x8000; blocks until the channel can take it; a null buffer only waits |
| `Atrac_Decode?(id, buffer, samplesOut, endOut, remainOut)` | decode the next chunk; `samplesOut` = stereo frames written, `endOut` non-zero at the end of a non-looping stream; negative result = error |
| `Atrac_GetError?(id, out)`, `Atrac_Release?(id)` | read the decoder's internal error; free a decoder |
| `Thread_Start?(thread, argSize, args)` | start a thread; the thread receives its own **copy** of `argSize` bytes at `args` |
| `Thread_Delete?`, `Thread_WaitEnd?`, `Thread_ExitStatus?`, `Thread_Exit?` | delete a (stopped) thread; wait until it ends; its exit status (negative while it runs); end the calling thread |
| `Event_Set?(flag, bits)`, `Event_Delete?(flag)` | set request bits; delete the flag |
| `Event_Take?(flag, bits)` | non-blocking: return which of `bits` are set and clear them |
| `Event_WaitTake?(flag, bits)` | block until any of `bits` is set; return the bits that were set and clear the waited bits |

### Number conversions used on this page

- **U2F(x)** (u32 → f32): convert `x` as a signed 32-bit integer to f32
  (round to nearest), and if `x` ≥ 0x80000000 add 4294967296.0 in f32.
- **F2U(f)** (f32 → u32): if `f` < 2147483648.0, truncate toward zero to a
  signed 32-bit integer (a negative `f` gives that negative number's bit
  pattern); otherwise truncate `f` − 2147483648.0 and add 0x80000000.
- **trunc(f)**: truncate toward zero to s32.

These matter only for out-of-range values; the entries say which one is
used.

### Stream record (0x28 bytes, table of 2)

`streams` holds two records, numbered 0 and 1 (0 is the music). A record is
filled by `Stream_Open?` (outside this page; it is called as
`Stream_Open?(name, archive, loop, useSpeechVolume, option5)`).

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u8 | inUse | 1 while the stream is open |
| 0x01 | u8 | started | set by `Stream_Start`, cleared by `Stream_Stop` |
| 0x02 | u8 | loop | third argument of `Stream_Open?` |
| 0x03 | u8 | useSpeechVolume | 0: the stream uses `musicVolume`; otherwise `speechVolume` |
| 0x04 | u8 | paused | set by `Stream_Pause`, cleared by `Stream_Resume` |
| 0x05 | u8 | option5 | fifth argument of `Stream_Open?` (meaning decided outside this page) |
| 0x08 | s32 | slot | file slot the data is read from (the archive's slot for a stream inside an archive) |
| 0x0C | u32 | startOffset | where the stream's data starts in that file; 0 for a loose file |
| 0x10 | u32 | size | size of the stream's data |
| 0x14 | s32 | thread | the decoding thread, or −1 |
| 0x18 | s32 | atracId | the decoder, or −1 |
| 0x1C | s32 | events | the stream's request flag (bits below) |
| 0x20 | s32 | number | the stream's own number (0 or 1); its output channel is `number` + 1 |
| 0x24 | ptr | buffer | volatile-memory buffer (freed with `Volatile_Free`) |

Request bits of `events`: 0x1 stop, 0x2 pause, 0x4 resume, 0x8 hold,
0x10 release hold (0x8 and 0x10 are set outside this page).

### Sound record (0x2C bytes, table of 64)

`sounds` holds 64 records numbered 0–63. A record is free when `sample` is
−1. Records are filled by the sound-start functions outside this page.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | sample | index into `samples`, or −1 (free) |
| 0x04 | s32 | voice | hardware voice 0–27, or −1 (not playing yet) |
| 0x08 | s32 | priority | start order: lower values get voices first |
| 0x0C | s32 | rate | playback rate in Hz; −1 = the sample's default rate |
| 0x10 | u32 | flags | bits below |
| 0x14, 0x18 | u32 ×2 | targetLeft, targetRight | wanted volumes (0x1000 = full, before scaling) |
| 0x1C, 0x20 | u32 ×2 | currentLeft, currentRight | volumes reached so far (ramped by `Sound_Refresh`) |
| 0x24 | function | callback | called as `callback(recordNumber, user)` when the sound ends or is stopped, or none |
| 0x28 | u32 | user | passed to `callback` |

| Flag | Meaning |
|------|---------|
| 0x1 | effects category (with 0x2, see Q-800) |
| 0x2 | speech category: always hardware voice 0 |
| 0x4 | no category volume |
| 0x8 | also send to the reverb (effect) path |
| 0x10 | loop the sample |
| 0x20 | stop requested (fade out, then key off) |
| 0x40 | volume or pitch must be refreshed |
| 0x800 | playing: a hardware voice is assigned |
| 0x1000 | ignore `pitchScale` |

**Category scale.** Several entries scale a volume by "the category
volume" of a record. Unless an entry says otherwise it is, in f32:
flags 0x2 set → (f32)`speechVolume` × 0.01 (the constant 0x3C23D70A);
else flags 0x4 set → no scaling; else (f32)`effectsVolume` × 0.01.

### Sample record (0x40 bytes) and bank record (0x54 bytes)

`samples` (pointer, `sampleCount` entries) and `banks` (pointer, 16
entries) are created outside this page.

| Offset | Type | Sample field | Meaning |
|--------|------|-------|---------|
| 0x00 | char[0x20] | name | file name without its folder; byte 0x1F is always 0 |
| 0x20 | u8 | inUse | |
| 0x24 | s32 | bank | the bank it belongs to, or −1 |
| 0x28 | s32 | id | the record's index + 0x40 |
| 0x2C | u32 | size | data size (file size − 0x30) |
| 0x30 | s32 | defaultRate | Hz |
| 0x34 | f32 | volume | 1.0 after loading |
| 0x38 | s32 | group | index into `groups`, or −1 |
| 0x3C | ptr | data | the ADPCM data (the file without its 0x30-byte VAG header) |

| Offset | Type | Bank field | Meaning |
|--------|------|-------|---------|
| 0x00 | char[0x40] | name | the name given to `Bank_Load` |
| 0x40 | u32 | — | set to 0 |
| 0x44 | ptr | data | the file data in the heap or in the static bundle, or none |
| 0x48 | ptr | volatileData | copy in volatile memory, or none |
| 0x4C | ptr | archive | the archive it was read from, or none |
| 0x50 | u8 | inUse | |
| 0x51 | u8 | permanent | `Bank_Load`'s third argument |
| 0x52 | u8 | volatile | `Bank_Load`'s fourth argument |
| 0x53 | u8 | resident | 1 after loading; while a volatile bank has 0 here its sounds are not started (cleared outside this page) |

**Sound groups.** `groups` is a pointer to `groupCount` slots, each a
pointer to a group record or none. A group record has its name (text) at
0x00, a volume f32 at 0x20 and its own slot number s32 at 0x30.

### Audio globals

| Name | Type | Meaning |
|------|------|---------|
| musicVolume, effectsVolume, speechVolume | s32 | 0–100 (startup sets 70, 100, 70 through the setters) |
| reverbLevel | s32 | last value given to `Audio_SetReverbLevel` |
| reverbOn | s32 | 1 while the reverb paths are on |
| pitchScale | f32 | multiplies every sound's rate unless flag 0x1000 (set elsewhere, e.g. slow motion) |
| voicesInUse | u32 | bit per hardware voice: in use |
| voicesEnded | u32 | bit per hardware voice: the mixer reports the voice finished (written outside this page) |
| keyOnPending, keyOffPending | u32 | bit per voice: start / stop requests for the mixer thread |
| pitchPending, volumePending | u32 | bit per voice: `pendingPitch[v]` / `pendingVolume[v]` hold new values |
| reverbSend | u32 | bit per voice: send to the reverb path |
| pendingPitch | u32[32] | |
| pendingVolume | u32[32] | (left << 16) OR right |
| soundFrame | u32 | incremented by every `Sound_Update` |
| listenerPosition, listenerDirection, listenerVelocity | f32[4] ×3 | the 3-D listener |
| listenerFlat | f32[2] | x and z of `listenerDirection` |

The mixer thread that consumes the pending masks is outside this page.

### Draw globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| poolBase | ptr | | vertex pool memory |
| poolSize | u32 | | its size in bytes |
| poolUsed | u32 | | bytes handed out this round (the pool wraps to 0 when full; `Gfx_AllocFloatVertices?`) |
| cameraOrigin | f32[3] | 0, 0, 0 | subtracted from 3-D positions (set elsewhere) |
| screenOffsetX, screenOffsetY | s16 | 0, 0 | added to 2-D positions (set elsewhere) |
| absolutePositions | u8 | 0 | non-zero: 3-D helpers leave positions and the world matrix alone |
| frontFaceFlag | u8 | | chooses the front-face word in `Render_BeginFrame` (set elsewhere) |
| presentFlag | u8 | | see `Render_EndFrame` ([states.md](states.md)) |
| lastVcount | u32 | | display frame count at the last `Render_EndFrame` |
| swapResult | u32 | | result of the last `Gu_SwapBuffers` |

`mainView` is the game's main camera/view object ([states.md](states.md));
its field 0xF0 points to a camera whose 4×4 matrix is at offset 0x40.

### Vertex layouts

| Name | Size | Layout | GE vertex type |
|------|------|--------|----------------|
| screen vertex | 12 | colour u32 @0, x s16 @4, y s16 @6, z s16 @8 | 0x80011C (screen coordinates, colour 8:8:8:8, 16-bit position) |
| textured screen vertex | 16 | u s16 @0, v s16 @2, colour u32 @4, x s16 @8, y s16 @0xA, z s16 @0xC | 0x80011E (as above plus 16-bit texture coordinates) |
| colour vertex | 16 | colour u32 @0, x, y, z f32 @4 | 0x19C (transformed, colour, float position) |
| float vertex | 24 | u, v f32 @0, colour u32 @8, x, y, z f32 @0xC | 0x19F (transformed, float texture coordinates, colour, float position) |

Primitive numbers: 1 lines, 2 line strip, 3 triangles, 4 triangle strip,
5 triangle fan, 6 sprites (axis-aligned rectangles given by two opposite
corners).

**Halved colour.** Textured drawing runs with colour doubling on
([platform.md](platform.md), `Texture_EmitState`), so several helpers
replace a colour `c` by `(c AND 0xFF000000) OR ((c AND 0x00FEFEFE) >> 1)`:
the alpha is kept and each colour channel halved (rounding down).

**Matrices.** A matrix is 16 f32 in four 16-byte rows; row 3 (offset 0x30)
is the translation. Transforming a 4-component vector `v` by a matrix `M`
gives `v.x·row0 + v.y·row1 + v.z·row2 + v.w·row3` (`Vec_Transform?`,
outside this page).

### Billboard record (0x30 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32[3] | centre position |
| 0x10, 0x14 | f32 | half width, half height |
| 0x18, 0x1C | f32 | texture u0, v0 |
| 0x20, 0x24 | f32 | texture u1, v1 |
| 0x28 | f32 | rotation angle in radians |
| 0x2C | u32 | colour |

### Node set (hierarchy)

A node set is 8 bytes: `count` (u32) then `nodes` (pointer to `count`
nodes of 0x110 bytes). Node fields used here (the rest belong to the node
functions outside this page): 0x80 local matrix (64 bytes), 0xC0 inverse
matrix, 0x100 parent node pointer or none, 0x104 parent index s32 (−1 =
none), 0x108 a u32 value. A saved node set is the 8-byte header, 8 unused
bytes, then the nodes, so its size is `count` × 0x110 + 0x10.

## Functions

### Stream_Close (index)

Original: func_089A4980

- **Description:** closes an open stream and frees what it holds.
- **Inputs:** `index`, s32, 0 or 1.
- **Output:** none.
- **Reads / changes:** the stream record.
- **Behaviour:**
  1. If `inUse` is not 1, return.
  2. `FileQueue_Cancel(slot, address of the record)`.
  3. If `thread` ≥ 0, delete the thread (`Thread_Delete?`; the result is
     ignored) **[quirk Q-808]**.
  4. If `atracId` ≥ 0, `Atrac_Release?(atracId)` (result ignored).
  5. If `startOffset` is 0, `File_Close(slot)` (a stream inside an archive
     shares the archive's slot and leaves it open).
  6. `Volatile_Free(address of buffer)`; `Event_Delete?(events)`.
  7. Set `inUse` to 0. `thread`, `atracId` and the other fields keep their
     values.

### Stream_Start (index)

Original: func_089A4A30

- **Description:** starts the decoding thread of an opened stream.
- **Inputs:** `index`, s32.
- **Behaviour:**
  1. `Thread_Start?(thread, 0x28, record)`: the thread gets a copy of the
     whole record as it is now (see `Stream_Thread`). The result is
     ignored. `inUse` is not checked.
  2. Set `started` to 1.

### Stream_Stop (index, wait)

Original: func_089A4A84

- **Inputs:** `index`, s32; `wait`, u8.
- **Behaviour:**
  1. If `inUse` is 0, return.
  2. `Event_Set?(events, 0x1)` (stop request: the thread fades out over a
     few blocks and ends).
  3. If `wait` is 1, `Thread_WaitEnd?(thread)` with no time-out.
  4. Set `started` to 0.

### Stream_Pause (index)

Original: func_089A4AF4

- **Behaviour:** if `inUse` is 1: `Event_Set?(events, 0x2)` and set
  `paused` to 1.

### Stream_Resume (index)

Original: func_089A4B4C

- **Behaviour:** if `inUse` is 1: `Event_Set?(events, 0x4)` and set
  `paused` to 0.

### Stream_IsPlaying (index) -> 0 or 1

Original: func_089A4BA0

- **Output:** u8: 1 if `inUse` and `started` are both non-zero, else 0.

### Stream_GetOption5 (index) -> 0 or 1

Original: func_089A4BDC

- **Output:** u8: 1 if `inUse` and `option5` are both non-zero, else 0.

### Stream_HasEnded (index) -> 0 or 1

Original: func_089A4C18

- **Output:** 1 if `inUse` is 0. Otherwise 1 if the thread's exit status
  (`Thread_ExitStatus?(thread)`) is ≥ 0 (the thread has ended), 0 if it
  is negative (still running, or not started). PC: 1 once the thread
  function has returned.

### Stream_IsPaused (index) -> paused

Original: func_089A4C68

- **Output:** `paused` (u8) if `inUse` is non-zero, else 0.

### Group_Register (group) -> slot

Original: func_089A4CA0

- **Description:** puts a sound group into the first free group slot.
- **Inputs:** `group`, a group record.
- **Output:** s32, the slot number, or −1 if every slot is taken.
- **Behaviour:**
  1. Read `groupCount` once. For `i` from 0 while `i` < `groupCount`
     (signed): if `groups[i]` is none, set it to `group`, store `i` in the
     group's field 0x30 and return `i`.
  2. Return −1.

### Group_Unregister (slot)

Original: func_089A4CF8

- **Behaviour:** set `groups[slot]` to none. No range check.

### Group_Find (name) -> slot

Original: func_089A4D10

- **Output:** s32: the first slot `i` (0 upward, `groupCount` re-read on
  every pass, signed comparison) whose group is set and whose name equals
  `name` ignoring case (`Lib_StrCaseCmp` returns 0); −1 if none.

### Audio_SetMusicVolume (volume)

Original: func_089A4DB8

- **Behaviour:** store `volume` (s32) in `musicVolume`. Nothing else: the
  stream thread reads it for every block.

### Audio_SetEffectsVolume (volume)

Original: func_089A4DC4

- **Behaviour:**
  1. Store `volume` in `effectsVolume`.
  2. For each of the 64 sound records in order: if `voice` ≥ 0, flags
     0x800 is set and flags 0x1 is set, set flags 0x40 (refresh). Sounds
     without flag 0x1 are not refreshed **[quirk Q-801]**.

### Audio_SetSpeechVolume (volume)

Original: func_089A4E2C

- **Behaviour:** as `Audio_SetEffectsVolume`, but stores `speechVolume`
  and marks the playing records that have flag 0x2.

### Audio_SetReverbLevel (level)

Original: func_089A4E94

- **Description:** sets the reverb return level, 0–100.
- **Inputs:** `level`, s32.
- **Behaviour:**
  1. If `level` equals `reverbLevel`, return.
  2. **[exact]** `r` = (`level` << 12) / 100 (s32, signed division,
     rounds toward zero). Store `level` in `reverbLevel`.
  3. If `r` > 0 and `reverbOn` is 0: set `reverbOn` to 1 and
     `Sas_SetReverbOn?(1, 1)`. Otherwise, if `r` is 0 and `reverbOn` is
     1: set `reverbOn` to 0 and `Sas_SetReverbOn?(1, 0)`.
  4. `Sas_SetReverbVolume?(r, r)`.

### Sound3D_Compute (source, out)

Original: func_089A4F34

- **Behaviour:** `Sound3D_Volumes?(source, listenerPosition, listenerFlat,
  out)` (outside this page) and nothing else.

### Volume_Scale (out, in, factor)

Original: func_089A4F60

- **Inputs:** `out`, `in`: pairs of u32 (left, right); `factor` f32.
- **Behaviour:** **[exact]** `out[0]` = F2U(`factor` × U2F(`in[0]`)),
  then `out[1]` = F2U(`factor` × U2F(`in[1]`)) (f32 products; `in[1]` is
  read after `out[0]` is written, so `out` may be `in`).

### Volume_Clamp (out, in, low, high)

Original: func_089A500C

- **Inputs:** `out`, `in`: u32 pairs; `low`, `high`: s32.
- **Behaviour:** **[exact]** for `k` = 0 then 1: `v` = U2F(`in[k]`); if
  (f32)`high` < `v`, `v` = (f32)`high`; otherwise, if not
  ((f32)`low` ≤ `v`), `v` = (f32)`low` (also for NaN); `out[k]` =
  F2U(`v`).

### Listener_Set (position, direction, velocity)

Original: func_089A5120

- **Inputs:** three 4-component f32 vectors.
- **Behaviour:** copy the 16 bytes of each into `listenerPosition`,
  `listenerDirection` and `listenerVelocity`; then `listenerFlat` =
  (`listenerDirection`[0], `listenerDirection`[2]).

### Listener_Get (position, direction, velocity)

Original: func_089A51E4

- **Behaviour:** copy `listenerPosition`, `listenerDirection` and
  `listenerVelocity` (16 bytes each) out to the three destinations.

### Sound_DopplerPitch (position, velocity) -> permille

Original: func_089A5290

- **Description:** a Doppler pitch factor for a sound at `position` moving
  with `velocity`, in thousandths (1000 = unchanged).
- **Inputs:** two f32 vectors (x, y, z used).
- **Output:** s32, 900 to 1100.
- **Behaviour:** **[exact]**
  1. `d` = normalised (`position` − `listenerPosition`) (3 components;
     `Vec_Normalize?`: the zero vector stays zero).
  2. `w` = `listenerVelocity` − `velocity` (3 components).
  3. `p` = ((dot(`w`, `d`) + 540.0) / 540.0) × 1000.0 in f32, in this
     order; `i` = trunc(`p`); `f` = (f32)`i`.
  4. If not (`f` ≤ 1100.0) return 1100; if `f` < 900.0 return 900;
     otherwise return `i`.

### Sound_StartVoice (record, sample)

Original: func_089A5380

- **Description:** gives a waiting sound a hardware voice and starts it.
- **Inputs:** `record`, a sound record; `sample`, its sample record. A
  third argument is passed but not used.
- **Reads / changes:** `voicesInUse`, `keyOnPending`, the record;
  `pitchScale`, the volumes, `groups`.
- **Behaviour:**
  1. Set `voice` to −1.
  2. Choose a voice. If flags 0x2 is set: voice 0 if bit 0 of
     `voicesInUse` is clear (otherwise none). Otherwise the lowest `v`
     from 1 to 27 whose bit in `voicesInUse` is clear. Store it in
     `voice`. If there is none, return (the record stays waiting).
  3. If `rate` is −1, set it to the sample's `defaultRate`.
  4. **[exact]** `r` = `rate`; if flags 0x1000 is clear, `r` =
     trunc((f32)`rate` × `pitchScale`). `pitch` = `Sound_RateToPitch?(r)`
     (outside this page: (`r` << 12) / 44100 unsigned, at most 0x1000).
  5. **[exact]** `s` = the sample's `volume`. Scale it: if flags 0x2 is
     set, by `effectsVolume` × 0.01 when flags 0x1 is also set, else by
     `speechVolume` × 0.01 **[quirk Q-800]**; otherwise by the category
     scale. If the sample's `group` ≥ 0, `s` = `s` × (the group's volume
     at 0x20). (Each scale is `s` = (f32)vol × 0.01 first, then `s` ×
     that; f32.)
  6. `Sas_SetVoice?(voice, sample.data, sample.size, 1 if flags 0x10 else
     0)`; `Sas_SetPitch?(voice, pitch)`; `Sas_SetADSR?(voice, 0xF,
     0x40000000, 0, 0, 0x10000000)`.
  7. **[exact]** `l` = trunc(U2F(`targetLeft`) × `s`), `rr` =
     trunc(U2F(`targetRight`) × `s`). If flags 0x8 is set:
     `Sas_SetVolume?(voice, l, rr, l, rr)`; else
     `Sas_SetVolume?(voice, l, rr, 0, 0)`. `currentLeft` /
     `currentRight` are not changed.
  8. Set flags 0x800; set the voice's bit in `keyOnPending` and in
     `voicesInUse`.

### Sound_Refresh (record, sample)

Original: func_089A56FC

- **Description:** recomputes a playing sound's pitch and moves its volume
  one step towards the target, posting both for the mixer thread.
- **Inputs:** as `Sound_StartVoice` (third argument unused).
- **Behaviour:** **[exact]**
  1. Pitch as in step 4 of `Sound_StartVoice` (from `rate`, which is not
     checked for −1 here). `pendingPitch[voice]` = pitch; set the voice's
     bit in `pitchPending`.
  2. `s` = the sample's `volume` × the category scale (here flags 0x2
     always means `speechVolume`), then × the group volume if the
     sample's `group` ≥ 0.
  3. If `currentLeft` ≠ `targetLeft`: if |`currentLeft` − `targetLeft`|
     (the u32 difference taken as s32, then its absolute value) > 0x200:
     `currentLeft` −= 0x200 if `targetLeft` < `currentLeft` (unsigned),
     else `currentLeft` += 0x200; otherwise `currentLeft` =
     `targetLeft`.
  4. The same for `currentRight` and `targetRight`.
  5. `l` = F2U(U2F(`currentLeft`) × `s`), `rr` = F2U(U2F(`currentRight`)
     × `s`).
  6. If flags 0x8 is set, set the voice's bit in `reverbSend`, else clear
     it.
  7. `pendingVolume[voice]` = (`l` << 16) OR `rr` (no masking); set the
     voice's bit in `volumePending`.

### Stream_Thread (argSize, args) -> 0

Original: func_089A5A08

- **Description:** the body of a stream's decoding thread: decodes the
  ATRAC3 data into a ring buffer and plays it in blocks of 0x2000 bytes
  (2048 stereo frames), handling pause, hold, stop and fade-out.
- **Inputs:** `args`, the thread's own copy of the stream record (fields
  used: `atracId`, `events`, `number`, `useSpeechVolume`).
- **Output:** 0 (the thread ends with `Thread_Exit?(0)`).
- **Reads / changes:** `musicVolume`, `speechVolume`; its own locals.
- **Behaviour:**
  1. Locals: `done` = 0, `fade` = 1.0 (f32), `volume` = 0x8000,
     `writePos` = 0, `readPos` = 0, `paused` = 0, `held` = 0,
     `stopping` = 0; a 0x6000-byte `ring` and a decode buffer of at least
     0x2000 bytes. `channel` = `number` + 1.
     `AudioOut_SetBlockLength?(channel, 0x800)`.
  2. Loop:
     1. If `Event_Take?(events, 0x2)` has 0x2, `paused` = 1. If
        `Event_Take?(events, 0x8)` has 0x8, `held` = 1.
     2. If `paused` or `held`: `b` = `Event_WaitTake?(events, 0x1 OR
        0x4 OR 0x10)`. If `b` has 0x1: `fade` = 0.0, `stopping` = 1,
        `paused` = 0. Else if `b` has 0x10: `held` = 0. Else: `paused` =
        0. Go to step 2.7 (nothing is decoded this pass).
     3. If `Event_Take?(events, 0x1)` has 0x1, `stopping` = 1.
     4. **[exact]** `v` = `speechVolume` if `useSpeechVolume` else
        `musicVolume`; `volume` = trunc((`fade` × (f32)(`v` << 15)) /
        100.0) (s32 shift, f32 arithmetic in this order).
     5. `Atrac_Decode?(atracId, decodeBuffer, @frames, @done,
        @remain)`; `n` = `frames` × 4 bytes. If the result is negative:
        `Atrac_GetError?(atracId, …)` and leave the loop (step 3).
     6. Copy the `n` bytes into `ring` at `writePos`, wrapping at
        0x6000: if `writePos` + `n` > 0x6000, the first 0x6000 −
        `writePos` bytes go to `writePos` and the rest to 0, and
        `writePos` becomes the rest's length; otherwise `writePos` += `n`
        and becomes 0 if it reaches 0x6000. Then **[exact]** if
        (`writePos` − `readPos`) as u32 > 0x2000 (or `writePos` <
        `readPos` and `writePos` ≥ 0x2000, which the first test already
        covers): `AudioOut_Output?(channel, volume, volume, ring +
        readPos)`, `readPos` += 0x2000, wrapping to 0 at 0x6000. At most
        one block is played per pass.
     7. If `stopping`: `fade` = `fade` − 0.1 (f32); if `fade` < 0.0:
        `volume` = 0 and `done` = 1.
     8. Repeat while `done` is 0. (`done` is also the decoder's
        end-of-stream flag written in step 2.5.) **[quirk Q-807]**
  3. `AudioOut_Output?(channel, volume, volume, none)` (waits for the
     channel), then `Thread_Exit?(0)`.

### Sound_Update ()

Original: func_089A5D98

- **Description:** once per frame: frees finished sounds, refreshes or
  fades playing ones, and starts waiting ones in priority order.
- **Reads / changes:** all sound records, `voicesInUse`, `voicesEnded`,
  `keyOnPending`, `keyOffPending`, `samples`, `banks`, `soundFrame`.
- **Behaviour:**
  1. Set `voicesInUse` to 0. For each record `i` from 0 to 63: if
     `voice` ≥ 0 and flags 0x800: let `bit` = 1 << `voice`.
     - If `voicesEnded` has `bit` and `keyOnPending` does not: the sound
       has ended. Call `callback(i, user)` if set; then `voice` = −1,
       clear flags 0x800, `sample` = −1.
     - Otherwise set `bit` in `voicesInUse`.
  2. For each record `i` from 0 to 63 with `sample` ≠ −1, with `smp` =
     `samples[sample]`:
     - **Not playing** (`voice` is −1):
       1. If `smp.bank` ≥ 0 and that bank has `volatile` = 1 and
          `resident` = 0, skip the record (it waits).
       2. If flags 0x20: call `callback(i, user)` if set; `sample` = −1,
          `voice` = −1. Next record.
       3. Look through all 64 records `j` in order for one that is not
          this record, has the same `sample` and has flags 0x20. For the
          first found: this record takes its `voice`, its `currentLeft`
          and `currentRight`; this record's flags get 0x840; record `j`
          gets `sample` = −1 and `voice` = −1, and its callback is not
          called **[quirk Q-806]**.
       4. If `voice` is still −1, add the record to a start list.
     - **Playing**, flags 0x20 (stopping): if `currentLeft` or
       `currentRight` is non-zero: `targetLeft` = `targetRight` = 0 and
       `Sound_Refresh(record, smp)`. Otherwise set the voice's bit in
       `keyOffPending` and clear flags 0x20.
     - **Playing**, flags 0x40: `Sound_Refresh(record, smp)`; then if
       `targetLeft` = `currentLeft` and `targetRight` = `currentRight`,
       clear flags 0x40.
  3. Sort the start list with the C library sort (`Lib_QSort?`) using
     this order: records whose `sample` is −1 last; otherwise by
     `priority`, smaller first (s32). Equal priorities keep the order
     that sort produces (see Open questions).
  4. For each record in the sorted list: `Sound_StartVoice(record,
     samples[record.sample])`.
  5. `soundFrame` += 1.

### Sample_Load (name, rate, archive) -> index

Original: func_089A61B4

- **Description:** loads a `.vag` sample (from an archive or a loose file)
  into a free sample record.
- **Inputs:** `name` (text); `rate` (s32, Hz); `archive` or none.
- **Output:** s32, the sample index, or −1.
- **Behaviour:**
  1. `idx` = `Sample_AllocSlot?()` (outside: first record with `inUse`
     0, marked in use). If negative, return −1.
  2. **From an archive:** `Archive_GetEntryInfo?(archive, name, info)`
     gives the entry's first sector and `size`. `sectors` = (`size` +
     2047) / 2048 (s32, signed division). `buf` =
     `Heap_AllocFromEnd(64, sectors × 2048)`.
     `File_ReadSectors(archive's slot (field 0x18), first sector,
     sectors, buf)`.
     **From a file:** `slot` = `File_Open(name)`; if negative, return −1
     **[quirk Q-802]**. `File_GetInfo(slot, info)`; `buf` =
     `Heap_AllocFromEnd(64, info.sectorCount × 2048)`;
     `File_ReadSectors(slot, 0, info.sectorCount, buf)`;
     `File_Close(slot)`; `size` = `info.size`.
  3. Write back the data cache (PC: nothing).
  4. `id` = `idx` + 0x40; `size` field = `size` − 0x30; `data` =
     `Heap_Alloc(64, size field)`; `Lib_MemCopy(data, buf + 0x30, size
     field)`; `Heap_Free(address of buf)`; `defaultRate` = `rate`. With a
     name missing from the archive `size` is 0 **[quirk Q-804]**.
  5. Copy the name: from just after the last `\` in `name` if there is
     one, else all of it, with `Lib_StrNCopy?(record.name, text, 0x20)`;
     then set byte 0x1F to 0.
  6. `volume` = 1.0, `group` = −1, `bank` = −1. Write back the data
     cache. Return `idx`.

### Bank_Load (name, archive, permanent, volatile) -> index

Original: func_089A64A0

- **Description:** loads a sample bank file into a free bank record: from
  the static bundle, an archive or a loose file, into the heap or into
  volatile memory.
- **Inputs:** `name`; `archive` or none; `permanent`, `volatile`: u8.
- **Output:** s32, the bank index; −1 if no record is free; 0 when the
  loose file cannot be opened **[quirk Q-803]**.
- **Behaviour:**
  1. `idx` = `Bank_AllocSlot?()` (outside: first of 16 with `inUse` 0,
     marked in use). If negative, return −1.
  2. Field 0x40 = 0; `inUse` = 1; `permanent`, `volatile` stored;
     `resident` = 1; `archive` = `archive`; `Lib_StrCopy(name field,
     name)`.
  3. If `bundleLoaded` is 1, `volatile` is 0 and `permanent` is 1: `p` =
     `Bundle_FindFile?(name, …)`; `data` = `p`, `volatileData` = none,
     `archive` = none. If `p` is not 0, return `idx`. (If it is 0 the
     load goes on from the `archive` argument, but the record's
     `archive` field stays none.)
  4. Let `bytes` be the data size rounded up to whole sectors and `both`
     = `volatile` and `permanent` both non-zero. Allocation: if `both`,
     `data` = `Heap_AllocFromEnd(64, bytes)` and `volatileData` =
     `Volatile_Alloc(bytes, Bank_OnVolatileLost?, record)`; else if
     `permanent`, `data` = `Heap_Alloc(64, bytes)`; else `data` =
     `Heap_AllocFromEnd(64, bytes)`; in these two cases `volatileData` =
     none.
     - **From an archive:** `Archive_GetEntryInfo?(archive, name, info)`;
       `sectors` = (`size` + 2047) / 2048 (signed); `bytes` = `sectors` ×
       2048; allocate; `File_ReadSectors(archive's slot, first sector,
       sectors, data)`.
     - **From a file:** `slot` = `File_Open(name)`; if negative return 0.
       `File_GetInfo(slot, info)`; `bytes` = `info.sectorCount` × 2048;
       allocate; `File_ReadSectors(slot, 0, info.sectorCount, data)`;
       `File_Close(slot)`.
  5. If `both`: if `volatileData` is set, `Lib_MemCopy(volatileData,
     data, bytes)`; then `Heap_Free(address of data)` (in any case) and
     `data` = none.
  6. Return `idx`.

### Gfx_InitVertexPool (size)

Original: func_089A680C

- **Behaviour:** `poolUsed` = 0; `poolSize` = `size`; `poolBase` =
  `Heap_Alloc(64, size)`; `cameraOrigin` = (0, 0, 0); `screenOffsetX` =
  `screenOffsetY` = 0; `absolutePositions` = 0. Startup calls it with
  0x40000.

### Gfx_FreeVertexPool ()

Original: func_089A6874

- **Behaviour:** `Heap_Free(address of poolBase)`.

### Gfx_Nothing ()

Original: func_089A6894

- **Behaviour:** does nothing.

### Gfx_DrawLines (vertices, count, depth)

Original: func_089A689C

- **Description:** draws `count` 2-D lines (two screen vertices each).
- **Inputs:** `vertices`; `count` s32; `depth` s16.
- **Behaviour:** **[exact]**
  1. For each of the `count` × 2 vertices (none if `count` ≤ 0): `x` =
     low 16 bits of (`x` + `screenOffsetX`), `y` = low 16 bits of (`y` +
     `screenOffsetY`), `z` = `depth`. The caller's vertices are changed
     in place **[quirk Q-805]**.
  2. `Gu_DrawArray(1, 0x80011C, count × 2, none, vertices)`.

### Gfx_DrawTexturedTriangles (vertices, count, depth)

Original: func_089A69B4

- **Behaviour:** as `Gfx_DrawLines` but on `count` × 3 textured screen
  vertices, each also getting its colour halved; then
  `Gu_DrawArray(3, 0x80011E, count × 3, none, vertices)`.

### Gfx_DrawStrip (vertices, count, depth)

Original: func_089A6B78

- **Behaviour:** offset `x`, `y` and set `z` = `depth` on `count` screen
  vertices as in `Gfx_DrawLines`; `Gu_DrawArray(4, 0x80011C, count,
  none, vertices)`.

### Gfx_DrawFan (vertices, count, depth)

Original: func_089A6C3C

- **Behaviour:** as `Gfx_DrawStrip` with primitive 5 (triangle fan).

### Gfx_DrawTexturedStrip (vertices, count)

Original: func_089A6D00

- **Behaviour:** on `count` textured screen vertices: offset `x` and `y`
  and halve the colour; `z` is **not** changed (there is no depth
  argument). `Gu_DrawArray(4, 0x80011E, count, none, vertices)`.

### Gfx_DrawRects (vertices, count, depth)

Original: func_089A6DCC

- **Description:** draws `count` untextured rectangles (two screen
  vertices each: top-left and bottom-right). Other pages call it
  `Gfx_DrawRects?`, `Gfx_DrawRectsA?` and `Gfx_DrawRectsB?`.
- **Behaviour:** as `Gfx_DrawLines` with primitive 6 (sprites):
  `Gu_DrawArray(6, 0x80011C, count × 2, none, vertices)`.

### Gfx_DrawSprites (vertices, count, depth)

Original: func_089A6EE4

- **Description:** draws `count` textured rectangles (two textured screen
  vertices each). Also called `Gfx_DrawTexturedRects?` elsewhere.
- **Behaviour:** on `count` × 2 textured screen vertices: offset `x`, `y`,
  set `z` = `depth`, halve the colour; `Gu_DrawArray(6, 0x80011E, count
  × 2, none, vertices)`.

### Gfx_DrawQuads3D (quads, count)

Original: func_089A7038

- **Description:** draws `count` quads of four float vertices (0x60
  bytes each), each as its own triangle strip.
- **Inputs:** `quads`; `count` u32.
- **Behaviour:**
  1. If `absolutePositions` is 0: for every quad and each of its 4
     vertices, `x` −= `cameraOrigin`[0], `y` −= `cameraOrigin`[1], `z` −=
     `cameraOrigin`[2] (f32, in place, Q-805). The world matrix is not
     touched here (unlike the next three helpers).
  2. For each quad in order: `Gu_DrawArray(4, 0x19F, 4, none, quad)`.

### Gfx_DrawStrip3D (vertices, count)

Original: func_089A7138

- **Behaviour:**
  1. If `absolutePositions` is 0: set the world matrix to the identity
     (`Matrix_Identity` into a local, `Gfx_SetWorldMatrix?(local, 0,
     1.0)`) and subtract `cameraOrigin` from the `count` (u32) float
     vertices in place.
  2. `Gu_DrawArray(4, 0x19F, count, none, vertices)`.

### Gfx_DrawLineStrip3D (vertices, count)

Original: func_089A720C

- **Behaviour:** as `Gfx_DrawStrip3D` but on colour vertices (16 bytes,
  position at offset 4), then `Gu_DrawArray(2, 0x19C, count, none,
  vertices)`.

### Gfx_DrawBezier3D (vertices, uCount, vCount)

Original: func_089A72E0

- **Behaviour:** as `Gfx_DrawStrip3D` over `uCount` × `vCount` float
  vertices (s32 product, compared unsigned), then
  `Gu_DrawBezier(0x19F, uCount, vCount, none, vertices)`.

### Gfx_DrawBillboards (billboards, count)

Original: func_089A73C8

- **Description:** draws camera-facing textured quads, each optionally
  rotated about the view direction.
- **Inputs:** `billboards`, `count` (u32) billboard records.
- **Reads / changes:** `absolutePositions`, `cameraOrigin`, `mainView`;
  the vertex pool. The records are not changed.
- **Behaviour:** **[exact]**
  1. If `absolutePositions` is 0, set the identity world matrix as in
     `Gfx_DrawStrip3D`.
  2. `M` = a copy of the 16 floats of the camera matrix (`mainView`
     field 0xF0, then offset 0x40), with `M` row 3's x, y, z set to 0.0
     (row 3's w kept).
  3. For each billboard `b`:
     1. `vtx` = `Gfx_AllocFloatVertices?(4)` (room for 4 float
        vertices from the vertex pool).
     2. Corner offsets (x, y, 0, 0), with `hx` = half width, `hy` = half
        height. If `b.angle` = 0.0 (exact compare): c0 = (−`hx`,
        −`hy`), c1 = (`hx`, −`hy`), c2 = (−`hx`, `hy`), c3 = (`hx`,
        `hy`). Otherwise `co` = `Math_Cos?(angle)`, `si` =
        `Math_Sin?(angle)` (outside this page; vector-unit sine and
        cosine of the angle in radians) and, each product rounded to f32
        and combined in this order:
        c0 = (`si`·`hy` − `co`·`hx`, (−(`co`·`hy`)) − `si`·`hx`);
        c1 = (`co`·`hx` + `si`·`hy`, `si`·`hx` + (−(`co`·`hy`)));
        c2 = ((−(`si`·`hy`)) − `co`·`hx`, `co`·`hy` − `si`·`hx`);
        c3 = (`co`·`hx` + (−(`si`·`hy`)), `si`·`hx` + `co`·`hy`).
     3. Transform each corner by `M` (`Vec_Transform?`), all four
        first, then add `b`'s position to each (x, y, z), then, if
        `absolutePositions` is 0, subtract `cameraOrigin` from each.
     4. Colour `c` = the halved `b.colour`. Vertices: 0 = (u0, v1, c,
        c0); 1 = (u1, v1, c, c1); 2 = (u0, v0, c, c2); 3 = (u1, v0, c,
        c3).
     5. `Gu_DrawArray(4, 0x19F, 4, none, vtx)`.

### Nodes_Free (set)

Original: func_089A7940

- **Behaviour:** if `nodes` is set, `Heap_Free(address of nodes)`. Set
  `count` to 0.

### Nodes_Load (set, source)

Original: func_089A7974

- **Description:** builds a node set from loaded node data.
- **Inputs:** `set`; `source`, the node data (read through a reader:
  `NodeReader_Init?`, `NodeReader_Matrix?(i)`, `NodeReader_Parent?(i)`,
  `NodeReader_Value?(i)`, `NodeReader_Done?`, outside this page).
- **Behaviour:**
  1. `NodeReader_Init?(reader, source)`. `count` = the source's node
     count (its first word).
  2. `nodes` = `Heap_Alloc(16, count × 0x110)`.
  3. For `i` from 0 while `i` < `count` (u32): `m` = a copy of the 64
     bytes of `NodeReader_Matrix?(reader, i)`; `p` =
     `NodeReader_Parent?(reader, i)`; `Node_Init?(node i, m, p = −1 ?
     none : node p, p)`; node i's 0x108 = `NodeReader_Value?(reader,
     i)`.
  4. For each node in order: `Node_Update?(node)`, then
     `Matrix_InvertRigid?(node, node + 0xC0)`.
  5. `NodeReader_Done?(reader, 0)`.

### Nodes_Update (set)

Original: func_089A7B98

- **Behaviour:** `Node_Update?(node)` for each node in order (`count`
  re-read every pass).

### Nodes_SavedSize (set) -> bytes

Original: func_089A7BFC

- **Output:** u32: `count` × 0x110 + 0x10.

### Nodes_Save (set, destination) -> end

Original: func_089A7C14

- **Description:** writes a copy of a node set into a save image.
- **Behaviour:**
  1. `destination.count` = `set.count`; `destination.nodes` =
     `destination` + 0x10.
  2. For `i` from 0 while `i` < `destination.count`: with `p` = node i's
     parent index, `Node_Init?(destination node i, address of source node
     i's 0x80, p = −1 ? none : destination node p, p)`; destination node
     i's 0x108 = source node i's 0x108.
  3. For each destination node: `Node_Update?`, then
     `Matrix_InvertRigid?(node, node + 0xC0)`.
  4. Return `destination` + 0x10 + `set.count` × 0x110. The pointers
     written are absolute addresses (see `Nodes_Relocate`).

### Nodes_ApplyPose (set, target)

Original: func_089A7D50

- **Behaviour:** for each node `i`: `Pose_SetBone?(target, i, address of
  node i's 0x80)` (outside this page).

### Nodes_Relocate (set, delta)

Original: func_089A7DCC

- **Behaviour:** if `nodes` is 0, return. Otherwise `nodes` += `delta`,
  and for each node whose 0x100 is non-zero, add `delta` to it.

### Nodes_Nothing ()

Original: func_089A7E2C

- **Behaviour:** does nothing.

### Render_Shutdown ()

Original: func_089A7E34

- **Description:** the counterpart of `Render_Init` ([system.md](system.md));
  other pages call it `Gfx_Shutdown?`.
- **Behaviour:** `Gu_Term()`; for each of `immediateLists[0]`,
  `immediateLists[1]`, `frameLists[0]`, `frameLists[1]` in that order, if
  set, `Heap_Free` it; `renderReady` = 0.

### Render_BeginFrame (clear, setCamera)

Original: func_089A7ECC

- **Description:** resets per-frame render state. Other pages call it
  `Render_BeginFrame`.
- **Inputs:** `clear`, `setCamera`: u8.
- **Behaviour:**
  1. If `setCamera`: `Render_SetCamera(mainView, clear)`.
  2. `Materials_ForgetCurrent()`.
  3. At `Gu_ListPosition(none)` write 0x17000000 (lighting off),
     0x1C000000 (clip planes off), 0x1D000000 (back-face culling off),
     0x26000000 (patch culling off), 0x25000000 (antialiasing off),
     0x38000000 (patch facing 0), and `Gu_SetListPosition` after them.
  4. If `fogOn`: `Gu_Fog(fogNear, fogFar, fogColour)` and `Gu_Enable(7)`;
     else `Gu_Disable(7)`.
  5. `Gu_FrontFace(1 if frontFaceFlag is 0, else 0)`.

### Render_Flush (unused)

Original: func_089A7FC0

- **Behaviour:** does nothing. Other pages call it `Gfx_Flush?` and
  `Render_Flush`.

### Render_EndFrame (waitVblank)

Original: func_089A7FC8

- **Description:** ends the frame: waits for the GPU, paces to the
  display, shows the frame and starts recording the next one. Other pages
  call it `Render_EndFrame` and `Render_EndFrame?`.
- **Inputs:** `waitVblank`, u8.
- **Behaviour:** **[exact]** (PSP list handling; the PC engine submits and
  presents the frame but keeps the pacing)
  1. `Gu_Finish()`; `Gu_Sync(0, 0)`.
  2. If `waitVblank`:
     1. If `presentFlag` is set and the display frame count equals
        `lastVcount`, wait for the next vertical blank.
     2. If (display frame count − `lastVcount`) as u32 < 2, wait for the
        next vertical blank; otherwise sleep 1000 µs.
     3. `lastVcount` = the display frame count.
     So without `presentFlag` a frame lasts at least one display refresh
     (60 Hz), with it at least two (30 Hz); a frame already late by two
     or more refreshes does not wait.
  3. `swapResult` = `Gu_SwapBuffers()`; write back the data cache.
  4. If `Gu_Start(0, immediateLists[frameListIndex], immediateListSize)`
     returns 0: `Gu_DepthMask(0)` (depth writes on), `Gu_ClearDepth(0)`,
     `Gu_ClearStencil(0)`, `Gu_CallList(frameLists[frameListIndex])`.
  5. `Gu_FinishId(100)` (in every case).
  6. `frameListIndex` = (`frameListIndex` + 1) AND 1; write back the data
     cache; `Gu_Start(1, frameLists[frameListIndex], frameListSize)`.

### Material_EmitTexEffect (material, position) -> position

Original: func_089AC188

- **Description:** writes the two texture-offset words of a material's
  texture animation (called by `Material_Emit`).
- **Inputs:** a material; `position`, where the words go.
- **Output:** `position` + 8.
- **Behaviour:** **[exact]**
  1. `speed` = 1.0 if byte 0x26 is 0, else (f32)byte 0x26 / 255.0. `t` =
     `materialClock` × `speed`.
  2. If `effectMode` is 1 and byte 0x2E (frame count) > 0: `frame` =
     F2U(`t` × 30.0) modulo byte 0x2E (unsigned); store it in byte 0x32.
     `col` = byte 0x32 modulo byte 0x2D, `row` = byte 0x32 / byte 0x2D
     (signed). `u` = (f32)`col` × float 0x34, `v` = (f32)`row` × float
     0x38. Write 0x4A000000 OR (bits of `u` >> 8), then 0x4B000000 OR
     (bits of `v` >> 8).
  3. Otherwise: `s` = (`t` × 4.0) / 3.0; `u` = `s` − (f32)trunc(`s`).
     Write 0x4A000000 OR (bits of `u` >> 8), then 0x4B000000.
  4. Set `texOffsetDirty` to 1.

### Material_ListSize (material) -> bytes

Original: func_089AC304

- **Output:** u32: 13 × 4 if the material has no texture; 25 × 4 if its
  texture has no palette; 29 × 4 otherwise.

### Material_FreeList (material)

Original: func_089AC328

- **Behaviour:** if `list` is set, `Heap_Free(address of list)`; set
  `list` to none.

### Material_Compile (material)

Original: func_089AC35C

- **Description:** builds the material's compiled command list (called
  by `Material_Emit` through the list).
- **Behaviour:** **[exact]**
  1. If `list` is none, `list` = `Heap_Alloc(16,
     Material_ListSize(material))`. An existing list is reused whatever
     its size.
  2. If the material has a texture `T`, write: 0xCB000000; 0xC2000001;
     0xC3000000 OR `T.format`; 0xA0000000 OR (`T.pixels` AND 0xFFFFFF);
     0xA8000000 OR ((`T.pixels` >> 24) AND 0xFF) << 16 OR `T.width`
     (the width, not `bufferWidth`); 0xB8000000 OR
     (`Math_FloorLog2(T.height)` AND 0xFFFF) << 8 OR
     (`Math_FloorLog2(T.width)` AND 0xFFFF) (width computed first). If
     `T.palette` is set: 0xC500FF00 OR `T.paletteFormat`; 0xB0000000 OR
     (`T.palette` AND 0xFFFFFF); 0xB1000000 OR ((`T.palette` >> 24) AND
     0xFF) << 16; 0xC4000020 if `T.format` is 5, else 0xC4000002. Then
     0xC9010000 OR (texture byte 0x15) << 8 OR `T.function`;
     0xC7000000 OR `T.wrapV` << 8 OR `T.wrapU`; 0xC0000000 OR
     `T.mapMode`; 0xC1000100; 0xC6000000 OR `T.magFilter` << 8 OR
     `T.minFilter`; 0xC8000000 OR `T.levelBias` << 16 OR
     `T.levelMode`; 0x1E000001. Otherwise write 0x1E000000.
  3. Write 0x55000000 OR (`colour` AND 0xFFFFFF); 0x58000000 OR
     (`colour` >> 24); 0x56000000 OR (`colour` AND 0xFFFFFF);
     0x53000007; 0xDF000000 OR `blendSrc` OR `blendDst` << 4 OR
     `blendOp` << 8.
  4. If byte 0x27 is non-zero: if `specularStrength` is non-zero,
     0xDCF00001 OR (byte 0x27) << 8 and 0xDD020000; else 0xDCF00001 and
     0xDD010000 (stencil: always pass, mask 0xF0; on depth pass replace
     with byte 0x27, or zero). If byte 0x27 is 0: two 0 words.
  5. Write 0xE0000000 OR (`blendFixA` AND 0xFFFFFF); 0xE1000000 OR
     (`blendFixB` AND 0xFFFFFF); 0x21000001; 0x5F000000; 0x0B000000
     (return).

### Math_CosLookup (position) -> value

Original: func_089AC758

- **Description:** linear interpolation in the cosine table (8193 f32
  values of cos(2π·k/8192), filled by `Math_InitTables` at startup).
- **Inputs:** `position`, f32 in 0 to 8191 (callers scale the angle).
- **Output:** f32.
- **Behaviour:** **[exact]** `i` = trunc(`position`); `a` = table[`i`],
  `b` = table[`i` + 1]; return `a` + (`b` − `a`) × (`position` −
  (f32)`i`).

### Matrix_Identity (out)

Original: func_089AC794

- **Behaviour:** write the 4×4 identity matrix (16 f32) to `out`.

### Matrix_Multiply (out, a, b)

Original: func_089AC7B0

- **Description:** `out` = `a` × `b` in the row-vector convention above:
  transforming by `out` is transforming by `a`, then by `b`. Row `i` of
  `out` = `a[i][0]`·`b`.row0 + `a[i][1]`·`b`.row1 + `a[i][2]`·`b`.row2 +
  `a[i][3]`·`b`.row3. Both inputs are read before anything is written,
  so `out` may be `a` or `b`. (Vector-unit arithmetic; see Open
  questions.)

## Quirks

- **Q-800 (`Sound_StartVoice`, `Sound_Refresh`).** A sound with both
  flags 0x2 (speech) and 0x1 starts at the effects volume but every later
  refresh uses the speech volume, so its volume jumps on the first
  refresh if the two settings differ.
- **Q-801 (`Audio_SetEffectsVolume`).** Only sounds with flag 0x1 are
  marked for refresh. A playing sound with none of the flags 0x1, 0x2,
  0x4 also uses the effects volume but keeps its old level until
  something else marks it (flag 0x40) or it is restarted. Likewise
  `Audio_SetSpeechVolume` refreshes only flag 0x2.
- **Q-802 (`Sample_Load`).** When the loose file cannot be opened the
  sample record has already been taken and is never released; −1 is
  returned.
- **Q-803 (`Bank_Load`).** When the loose file cannot be opened it
  returns 0, a valid bank index, and the bank record it took stays in
  use with no data.
- **Q-804 (`Sample_Load`).** A name missing from the archive gives size 0,
  so the data size is 0xFFFFFFD0: the allocation fails and the copy of
  that many bytes would crash the original. The engine stops with a fatal
  error.
- **Q-805 (2-D and 3-D draw helpers).** The screen offset, halved colour
  and camera-origin subtraction are applied to the caller's vertices in
  place. Drawing the same array twice applies them twice (offset added
  twice, colour quartered, origin subtracted twice). `Gfx_DrawBillboards`
  does not change its input.
- **Q-806 (`Sound_Update`).** Starting a sound whose sample is still
  fading out on another record takes over that record's voice: the
  sample is **not** restarted (it continues from where the fading sound
  is), its volume ramps from the fading sound's current level, and the
  fading record's callback is never called. If the fading record had no
  voice, the new record is marked playing (0x800) with no voice and then
  started normally.
- **Q-807 (`Stream_Thread`).** The loop ends as soon as the decoder
  reports the end of a non-looping stream; the decoded data still in the
  ring buffer (up to 0x6000 bytes, about 0.1 s) is never played, so the
  end of win/lose jingles is cut.
- **Q-808 (`Stream_Close`).** The thread is deleted without being
  stopped; if it is still running the deletion fails silently and the
  record is marked free while the thread goes on playing. The game always
  calls `Stream_Stop(index, 1)` first.

## Open questions

- Outside functions named here provisionally: `Stream_Open?`,
  `Sample_AllocSlot?`, `Bank_AllocSlot?`, `Bank_OnVolatileLost?`,
  `Sound_RateToPitch?`, `Sound3D_Volumes?`, `Archive_GetEntryInfo?`,
  `Bundle_FindFile?`, `Lib_StrNCopy?`, `Lib_QSort?`, `Vec_Normalize?`,
  `Vec_Transform?`, `Math_Sin?`, `Math_Cos?`, `Gfx_SetWorldMatrix?`,
  `Gfx_AllocFloatVertices?`, `Node_Init?`, `Node_Update?`,
  `Matrix_InvertRigid?`, `NodeReader_…?`, `Pose_SetBone?`, the mixer
  thread that consumes the pending masks, and who sets event bits 0x8 /
  0x10 of a stream and `option5`.
- `Lib_QSort?` is not stable: the start order of sounds with equal
  priority depends on its algorithm. It must be specified with the C
  library page.
- `Matrix_Multiply` and `Vec_Transform?` are written with the vector
  unit; the row-vector reading above follows the usual PSP library
  convention and should be confirmed on the running game (a billboard
  must face the camera). The vector unit's sine, cosine, square root and
  reciprocal are not IEEE-exact; the precision the engine needs is to be
  decided in [fidelity.md](fidelity.md).
- The sound-record field 0x08 is used only as the start priority here;
  check what the start functions put there.
- `frontFaceFlag`, `cameraOrigin`, `screenOffsetX/Y`,
  `absolutePositions` and `pitchScale` are written outside this page;
  their writers should be named.

## Derived from

The functions named on each entry, plus the callers that name them
(`Sys_Startup`, `Sys_Shutdown`, the level-load states on
[states.md](states.md)), the libraries' own entry points (the hardware
mixer, ATRAC, audio output, kernel and display calls listed in
`config/psp_nids.txt`) and the cosine table set-up in `Math_InitTables`.
Constants were read from the code (540.0, 1000.0, 900.0, 1100.0, 0.01,
0.1, 30.0, 4.0 / 3.0). Nothing here has been checked on the running game
yet; worth checking: the 30 Hz lock with `presentFlag`, the cut end of
the win/lose music (Q-807), billboard orientation, and re-triggered
fading sounds (Q-806).
