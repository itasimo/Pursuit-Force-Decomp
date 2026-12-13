# Animation sampling and the sound system

This page covers two neighbouring subsystems of the original:

- **Animation sampling**: reading keyframed animations (the in-memory form
  of the `.anp` packs, [../formats/animations.md](../formats/animations.md),
  and animations built from model data) at a given time, and writing the
  result into the shared **pose buffer** that the character code turns
  into bone matrices. Also: animation events, scalar curves, building and
  relocating animations.
- **The sound system**: sound banks, sounds, sound groups, the 64 playing
  **channels**, the mixer thread that drives the PSP's hardware voices,
  3D panning and distance attenuation, and opening music streams
  ([../formats/audio.md](../formats/audio.md)). `Audio_Init` and
  `Audio_Shutdown` are called by `Sys_Startup` / `Sys_Shutdown`
  ([startup.md](startup.md)); `Sound_Flush`, `Audio_PauseAll`,
  `Audio_ResumeAll` and `Stream_Open` by the states
  ([states.md](states.md)). The rest of the sound system (stream control,
  the per-frame `Audio_Update?`, voice allocation) follows on the next
  page.

One entry per original function; *when* the game calls them belongs to
the pages of their callers.

## Data

All integers are little-endian. "f32" is IEEE single precision; every
float operation on this page is single precision
([fidelity.md](fidelity.md)).

### Animation

#### 16-bit packed float

Packed keys store each value in 16 bits: bit 15 sign, bits 14–9 exponent
`e`, bits 8–0 mantissa `m` (format in
[../formats/animations.md](../formats/animations.md#16-bit-float-format)).
The game decodes a raw value `r` (u16) like this **[quirk Q-700]**:

- if `r` is 0, the result is +0.0;
- otherwise the result is the f32 whose sign bit is bit 15 of `r`, whose
  biased exponent is `e − 31 + 127`, and whose 23-bit mantissa is `m`
  shifted left by 14. That is ±(1 + m/512) × 2^(e−31), **also when `e` is
  0** (then it is ±(1 + m/512) × 2^−31, not zero).

Below, "decode" always means this rule.

#### Animation (in memory)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | tracks | the track table, 0x10 bytes per track |
| 0x04 | u32 | trackCount | number of tracks (one per bone, see the format page) |
| 0x08 | ptr | events | the event table, 0x10 bytes per event, or 0 |
| 0x0C | u32 | eventCount | number of events |
| 0x10 | f32 | length | length in frames |
| 0x14 | u32 | — | copied from the source by `Anim_Build`; not used on this page |

In a loaded `.anp` file the same record holds file offsets, which
`Anim_Relocate` turns into addresses.

#### Track (0x10 bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | keys | first key |
| 0x04 | u32 | keyCount | number of keys (also the number of curve points) |
| 0x08 | u32 | format | 0: packed keys (0x10 bytes); any other value: float keys (0x20 bytes) |
| 0x0C | ptr | curve | the track's scalar curve, or 0 for none |

Keys are in increasing time order.

#### Packed key (0x10 bytes) and float key (0x20 bytes)

| Packed offset | Float offset | Meaning |
|---------------|--------------|---------|
| 0x00, 0x02, 0x04, 0x06 | 0x00, 0x04, 0x08, 0x0C | rotation quaternion x, y, z, w |
| 0x08, 0x0A, 0x0C | 0x10, 0x14, 0x18 | translation x, y, z |
| 0x0E | 0x1C | time in frames |

Packed values are u16 in the format above; float values are f32.

#### Curve point (8 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32 | time |
| 0x04 | f32 | value |

#### Event (0x10 bytes)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32 | time in frames |
| 0x04 | u32 | event type |
| 0x08 | u32 | parameter |
| 0x0C | u16 | parameter |
| 0x0E | u16 | parameter |

The meaning of the type and parameters belongs to the callers.

#### Bone pose (0x20 bytes) and pose buffer

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | f32[4] | rotation quaternion x, y, z, w |
| 0x10 | f32[3] | translation x, y, z |
| 0x1C | f32 | fourth translation component; carried along by `Pose_Blend?`, otherwise unused |

The **pose buffer** is a global array of 4 **pose slots**, each of 28 bone
poses (0x380 bytes per slot, 0xE00 bytes in all). Bone `b` of slot `s`
is at byte `s × 0x380 + b × 0x20`. No function on this page checks slot
or bone numbers.

A **bone matrix** is 4 × 4 f32 (0x40 bytes) as written by
`Quat_ToMatrix?`: the rotation in the first three rows, the fourth row
(offset 0x30) holding the translation x, y, z and 1.0.

#### Animation source (for `Anim_Build`)

`Anim_Build` builds an animation from three records prepared by the
model loader (outside this page):

- **key source**: u32 track count at 0x00, s32 length in frames at 0x04,
  u32 at 0x0C (copied to animation 0x14). From 0x10, for each track in
  turn: a u32 key count, then that many 0x44-byte source keys.
  `AnimSource_KeyCount?(source, track)` and
  `AnimSource_Keys?(source, track, 0)` find a track's count and first key.
- **curve source** (optional): from 0x10, for each track: a u32 count, then
  that many 8-byte points; `AnimSource_Curve?(source, track, 0)` finds a
  track's first point.
- **event source** (optional): u32 count at 0x00, events (layout as above)
  from 0x10.

### Sound system

#### Platform notes (what the PC engine replaces)

The original plays sound through the PSP's sound hardware library ("SAS":
32 hardware ADPCM voices mixed in blocks of 256 stereo samples at
44 100 Hz), the PSP audio output channels, and the ATRAC3plus decoder for
music. The engine replaces them with a software mixer that keeps every
observable decision listed here:

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| set voice (data, size, loop) | point a voice at PS-ADPCM sample data of `size` bytes, looping or not |
| set pitch `p` | play the voice at rate `p / 4096` of 44 100 Hz (4096 = 44 100 Hz) |
| set volume (left, right, effect left, effect right) | voice volumes, 0x1000 = full; the effect pair is the reverb send |
| set envelope (ADSR) with the fixed values used here | no audible envelope: full volume from key on to the end of the data |
| key on / key off | start / stop a voice |
| "end flags" | a 32-bit mask with bit `v` set when voice `v` is not playing |
| mix one block | mix all voices into 256 stereo s16 samples (0x400 bytes) |
| output channel, blocking | queue a block for the sound card and wait until the device can take it |
| reverb type 4, wet 0, dry on, return volume 0x1000 | no reverb is heard (the wet signal is off) |
| ATRAC3plus "set data and get id" / "set loop count" | open a decoder on an in-memory `.at3` file; loop for ever (−1) or play once (0) |
| threads, event flags, delay, vblank wait | ordinary threads and events; "wait one vblank" = about 1/59.94 s |
| loading PSP modules | nothing on PC |

The **wave players** (8 simple players used while the game is paused,
`WavePlayer_*?`) and the audio-channel helpers (`AudioLib_*?`) are outside
this page.

#### Sound volumes and settings (globals)

| Name | Type | Initial (by `Audio_Init`) | Meaning |
|------|------|---------------------------|---------|
| musicVolume | s32 | 100 | 0–100 (set by `Audio_SetMusicVolume`) |
| effectsVolume | s32 | 100 | 0–100 (`Audio_SetEffectsVolume?`) |
| speechVolume | s32 | 100 | 0–100 (`Audio_SetSpeechVolume?`) |
| pitchScale | f32 | 1.0 | multiplies channel rates (unless the channel's flag 0x1000 is set) |
| audioEnabledA | s32 | 1 | set to 1 by `Audio_Init`; read outside this page |
| reverbVolume | s32 | 0x1000 | the reverb return volume given to the hardware |
| reverbWet | s32 | 0 | the reverb "wet" switch given to the hardware |
| unknownE4 | s32 | 0 | cleared by `Audio_Init`; used outside this page |

#### Sound (0x40 bytes, table of `soundCapacity`)

`sounds` (pointer) and `soundCapacity` (s32) are globals; startup uses
256.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | char[32] | name | set to the empty string by `Sound_Create` |
| 0x20 | u8 | inUse | 0: free |
| 0x24 | s32 | bank | index of the bank the data lives in, or −1 when the sound owns a heap copy |
| 0x28 | s32 | id | the sound's index + 0x40 |
| 0x2C | u32 | size | data size in bytes |
| 0x30 | s32 | rate | default sample rate in Hz |
| 0x34 | f32 | volume | 1.0 after creation |
| 0x38 | s32 | group | group index, or −1 |
| 0x3C | ptr | data | PS-ADPCM sample data |

#### Bank (0x54 bytes, table of 16)

`banks` (pointer) is a global.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | char[] | name | file name of the bank data (`.VDB`) |
| 0x40 | s32 | refCount | number of sounds using the bank |
| 0x44 | ptr | heapData | the data when held in the heap |
| 0x48 | ptr | volatileData | the data when held in volatile memory |
| 0x4C | ptr | archive | the archive the file is read from, or 0 for a loose file |
| 0x50 | u8 | inUse | 0: free |
| 0x51 | u8 | shared | non-zero: sounds point into the bank's data; 0: each sound gets its own copy |
| 0x52 | u8 | storage | 1: the data is in volatile memory (`volatileData`); otherwise in the heap |
| 0x53 | u8 | loaded | set to 1 when the last chunk of a background load arrived |

#### Sound group (0x34 bytes)

`groups` (pointer to `groupCount` pointers, each a group or 0) and
`groupCount` (s32; startup uses 32) are globals.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | char[32] | name | |
| 0x20 | f32 | volume | multiplies the volume of its sounds |
| 0x24 | s32 | count | sounds added |
| 0x28 | s32 | capacity | entries in `table` |
| 0x2C | ptr | table | s32 per entry: a sound index or −1 for free |
| 0x30 | s32 | id | the group's index, written into each added sound |

#### Channel (0x2C bytes, table of 64)

A channel is one playing (or queued) sound. The table is a global array.

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | sound | sound index, or −1 when the channel is free |
| 0x04 | s32 | voice | hardware voice number, or −1 when it has none |
| 0x08 | s32 | priority | compared signed by `Channel_ComparePriority` |
| 0x0C | s32 | rate | sample rate in Hz (or a raw rate, flag 0x1000) |
| 0x10 | u32 | flags | see below |
| 0x14 | u32 | left | volume, 0x1000 = full |
| 0x18 | u32 | right | volume |
| 0x1C | u32 | startLeft | copy of `left` when started |
| 0x20 | u32 | startRight | copy of `right` when started |
| 0x24 | function | onFinish | called with (a number, `finishArg`) when the channel ends; or 0 |
| 0x28 | u32 | finishArg | |

| Flag | Meaning on this page |
|------|----------------------|
| 0x0001 | effects category: volume scaled by `effectsVolume` |
| 0x0002 | speech category: volume scaled by `speechVolume` |
| 0x0004 | volume not scaled by a setting |
| 0x0008 | set for ordinary sounds (meaning outside this page) |
| 0x0010 | loop |
| 0x0020 | stop requested |
| 0x0040 | parameters changed (rate or volume) |
| 0x0080 | set for sounds started with a priority (meaning outside this page) |
| 0x0800 | tested by the volume setters (outside this page) |
| 0x1000 | `rate` is used as is, without `pitchScale` |

#### Mixer state (globals)

| Name | Type | Meaning |
|------|------|---------|
| pitchMask | u32 | voices whose pitch must be sent (bit `v` = voice `v`) |
| volumeMask | u32 | voices whose volume must be sent |
| keyOffMask | u32 | voices to stop |
| keyOnMask | u32 | voices to start |
| effectSendMask | u32 | voices whose reverb send equals their volume (read only by the mixer) |
| voicePitch | u32[28] | pitch to send, by voice |
| voiceVolume | u32[28] | volume to send, by voice: left in the high 16 bits, right in the low 16 bits |
| endFlags | u32 | the hardware end flags, refreshed after every mixed block |
| mixerRunning | u8 | 1 while the mixer thread should run |
| paused | u8 | 1 between `Audio_PauseAll` and `Audio_ResumeAll` |
| mixerThread | s32 | the mixer thread |
| mixBuffer | 2 × 0x1000 bytes | two halves of 4 blocks of 256 stereo s16 samples |
| bounceBuffer | ptr | 0x40000-byte heap buffer that background reads go through |

The pitch and volume tables are 0x70 bytes each, so only voices 0–27 have
their own entries (see the open questions).

#### Stream (0x28 bytes, table of 2)

A stream is a music (`.at3`) file read completely into volatile memory and
played by a decoder thread (outside this page).

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | u8 | inUse | |
| 0x01 | u8 | — | set to 0 when opened; used outside this page |
| 0x02 | u8 | loop | non-zero: loop for ever |
| 0x03 | u8 | — | the 4th argument of `Stream_Open`; used outside this page |
| 0x04 | u8 | — | set to 0 when opened; used outside this page |
| 0x05 | u8 | loadPending | 1 while the first (background) load is running |
| 0x08 | s32 | slot | file slot the data is read from |
| 0x0C | u32 | start | byte offset of the file in that slot |
| 0x10 | u32 | size | file size in bytes |
| 0x14 | s32 | thread | the decoder thread, or −1 |
| 0x18 | s32 | decoder | the decoder id, or −1 |
| 0x1C | s32 | events | event flag used to signal the decoder thread |
| 0x20 | s32 | index | the stream's own index |
| 0x24 | ptr | data | the whole file in volatile memory |

Event bits sent to the decoder thread: 0x2 pause, 0x4 resume, 0x8 memory
taken away, 0x10 data reloaded.

#### Background loading

Banks and streams are read in **chunks** of at most 0x40000 bytes (128
sectors) through the file queue (`FileQueue_AddReadFull`,
[system.md](system.md)) into `bounceBuffer`, then copied to their final
place by a completion callback. The callback's `userA` is the chunk number
with bit 31 set on the last chunk. Data copied into volatile memory is
copied only while the volatile block is locked (`volatileBase` non-zero,
[platform.md](platform.md)); on PC it always is. Volatile memory users
register a callback that is called with (address, user, 1) before the
memory is taken away and (address, user, 0) after it is given back
(`Volatile_Release` / `Volatile_Restore`).

## Functions

### Anim_Free (anim)

Original: func_089A0070

- **Description:** frees the track block and the event table of an
  animation built by `Anim_Build`.
- **Inputs:** `anim`, an animation.
- **Output:** none.
- **Reads / changes:** `anim.tracks`, `anim.events`; heap.
- **Behaviour:**
  1. `Heap_Free(address of anim.tracks)`.
  2. If `anim.events` is not 0, `Heap_Free(address of anim.events)`.

### Anim_SampleTrackMatrix (anim, matrixOut, track, time)

Original: func_089A00A8

- **Description:** samples one track at a time and writes the bone matrix.
- **Inputs:** `anim`; `matrixOut`, a 0x40-byte matrix; `track`, u32
  index; `time`, f32 frames.
- **Output:** none.
- **Reads / changes:** the track; writes `matrixOut`.
- **Behaviour:**
  1. If the track's `format` is 0, call
     `AnimTrack_SamplePackedMatrix(anim, matrixOut, track, time)`;
     otherwise `AnimTrack_SampleFloatMatrix?(anim, matrixOut, track,
     time)`.

### AnimTrack_SampleFloatPose (anim, poseOut, keys, keyCount, time)

Original: func_089A0104

- **Description:** samples a track of float keys into a bone pose.
- **Inputs:** `anim` (not used); `poseOut`, a bone pose; `keys`, the first
  float key; `keyCount`, u32; `time`, f32.
- **Output:** none.
- **Reads / changes:** the keys; writes rotation and translation x, y, z
  of `poseOut` (not its 0x1C field).
- **Behaviour:**
  1. Walk the keys from the first, remembering the previous key (none at
     the start). For each key while the index is below `keyCount`
     (unsigned): if **not** (key time ≤ `time`) stop the walk (this also
     stops on a NaN `time`); if key time = `time`, copy that key's
     rotation (4 values) and translation (3 values) to `poseOut` and
     return; otherwise it becomes the previous key.
  2. Let `cur` be the key the walk stopped at, or the last key if it ran
     to the end; `prev` is the key before it (after a full walk, `prev`
     and `cur` are both the last key).
  3. If `prev` is the same key as `cur`, copy that key to `poseOut` as in
     step 1 and return.
  4. **[exact]** Otherwise `f = (time − prev.time) / (cur.time −
     prev.time)`. Set the rotation with `Quat_Slerp?(poseOut, prev
     rotation, cur rotation, f)`. Then for each axis, translation =
     prev + ((cur − prev) × f), in that order.
  5. If `time` is before the first key's time (or NaN), there is no
     previous key and the original reads its "previous key" from address
     0 **[quirk Q-701]**. A `keyCount` of 0 compares against an
     undefined key (never happens with game data).

### Anim_SampleToPose (anim, slot, time)

Original: func_089A02F4

- **Description:** samples every track of an animation into a pose slot,
  track `i` into bone `i`.
- **Inputs:** `anim`; `slot`, u32 pose slot; `time`, f32.
- **Reads / changes:** writes the pose buffer.
- **Behaviour:**
  1. For each track `i` from 0 while `i` < `anim.trackCount` (unsigned,
     re-read each pass): if the track's `format` is 0, call
     `AnimTrack_SamplePackedPose(anim, bone i of slot, keys, keyCount,
     time)`, otherwise `AnimTrack_SampleFloatPose` with the same
     arguments.

### Anim_SampleRangeToPose (anim, slot, first, last, boneOffset, time)

Original: func_089A03C8

- **Description:** samples tracks `first` to `last` (inclusive) into bones
  `boneOffset + first` onwards.
- **Inputs:** `anim`; `slot`, `first`, `last`, `boneOffset`: u32; `time`,
  f32.
- **Reads / changes:** writes the pose buffer.
- **Behaviour:**
  1. **[exact]** Compute `end = last + 1` once (u32, so `last` =
     0xFFFFFFFF gives no passes). For each `i` from `first` while `i` <
     `end` (unsigned): sample track `i` (packed or float as in
     `Anim_SampleToPose`) into bone `boneOffset + i` of `slot`. The track
     count is not checked.

### Anim_BlendIntoPose (anim, slot, time, weight)

Original: func_089A04BC

- **Description:** samples every track and blends the result into the pose
  slot with a weight.
- **Inputs:** `anim`; `slot`, u32; `time`, `weight`, f32.
- **Reads / changes:** the pose buffer.
- **Behaviour:**
  1. For each track `i` (count re-read each pass, unsigned): sample it into
     a local bone pose (packed or float as above), then
     `Pose_Blend?(bone i of slot, bone i of slot, local, weight, 1)`
     (result = the bone's pose blended toward the sample by `weight`).

### Anim_BlendRangeIntoPose (anim, slot, first, last, boneOffset, time, weight)

Original: func_089A05C0

- **Description:** the range version of `Anim_BlendIntoPose`.
- **Inputs:** as `Anim_SampleRangeToPose`, plus `weight`, f32.
- **Behaviour:**
  1. For `i` from `first` while `i` < `last + 1` (computed once, unsigned):
     sample track `i` into a local pose, then `Pose_Blend?(bone,
     bone, local, weight, 1)` with bone = `boneOffset + i` of `slot`.

### Anim_AddRotationToPose (anim, slot, time)

Original: func_089A06E0

- **Description:** applies an animation on top of a pose: each sampled
  rotation is multiplied into the bone's rotation; translations are left
  alone.
- **Inputs:** `anim`; `slot`, u32; `time`, f32.
- **Reads / changes:** rotation of the bones of `slot`.
- **Behaviour:**
  1. Set a local pose `acc` to the identity (`Pose_SetIdentity?`).
  2. For each track `i` (count re-read each pass, unsigned): sample it into
     a local pose `s`; `Quat_Multiply?(acc, s rotation, bone i rotation)`;
     copy the 4 values of `acc` into bone `i`'s rotation.

### Anim_AddWeightedRotationRange (anim, slot, first, last, boneOffset, time, weight)

Original: func_089A0818

- **Description:** range version of `Anim_AddRotationToPose` with a weight.
- **Inputs:** as `Anim_BlendRangeIntoPose`.
- **Reads / changes:** rotation of the bones of `slot`.
- **Behaviour:**
  1. Set a local pose `acc` to the identity.
  2. For `i` from `first` while `i` < `last + 1` (computed once, unsigned):
     1. Sample track `i` into a local pose `s`.
     2. `Quat_Slerp?(s rotation, identity rotation (0, 0, 0, 1), s
        rotation, weight)`.
     3. `Quat_Multiply?(acc, s rotation, bone rotation)` with bone =
        `boneOffset + i`; copy the 4 values of `acc` into the bone's
        rotation.

### Anim_SampleCurve (anim, track, valueOut, time) -> found

Original: func_089A09C8

- **Description:** samples a track's scalar curve.
- **Inputs:** `anim`; `track`, u32; `valueOut`, address of an f32;
  `time`, f32.
- **Output:** u32: 0 if the track has no curve, else 1.
- **Reads / changes:** writes `*valueOut`.
- **Behaviour:**
  1. If the track's `curve` is 0: store 1.0 and return 0.
  2. Walk the points as in `AnimTrack_SampleFloatPose` step 1 with the
     track's `keyCount` (stop when **not** (point time ≤ `time`); on an
     equal time store that point's value and return 1).
  3. If `prev` is the same point as `cur` (full walk), store `cur.value`.
  4. **[exact]** Otherwise store `prev.value + ((cur.value − prev.value) ×
     ((time − prev.time) / (cur.time − prev.time)))`; the division is
     done first. Return 1.
  5. A time before the first point (or NaN), or a curve with no points,
     reads from address 0 **[quirk Q-701]**.

### Anim_FindEvent (anim, time, window) -> index

Original: func_089A0AAC

- **Behaviour:**
  1. Return `Anim_FindEventFrom(anim, 0, time, window)`.

### Anim_FindEventFrom (anim, start, time, window) -> index

Original: func_089A0AC8

- **Description:** finds the first event in the time window
  [`time`, `time + window`).
- **Inputs:** `anim`; `start`, u32 first index to look at; `time`,
  `window`, f32.
- **Output:** u32 index of the event, or −1 (0xFFFFFFFF).
- **Behaviour:**
  1. **[exact]** `end = window + time` (f32), computed once. Read
     `eventCount` once.
  2. For each index from `start` while below `eventCount` (unsigned): the
     event matches when **not** (event time < `time`) and event time <
     `end`. Return the first match.
  3. Return −1.

### Anim_FindEventOfType (anim, type, time, window) -> index

Original: func_089A0B34

- **Behaviour:**
  1. Return `Anim_FindEventOfTypeFrom(anim, 0, type, time, window)`.

### Anim_FindEventOfTypeFrom (anim, start, type, time, window) -> index

Original: func_089A0B54

- **Description:** as `Anim_FindEventFrom`, but only events whose type
  (u32 at 0x04) equals `type` can match.
- **Behaviour:** as `Anim_FindEventFrom`; the type is tested first, then
  the two time tests.

### Pose_GetBoneMatrix (slot, bone, matrixOut)

Original: func_089A0BD0

- **Behaviour:**
  1. `Pose_ToMatrix?(bone `bone` of `slot`, matrixOut)` (rotation matrix
     from the quaternion, fourth row = translation x, y, z and 1.0).

### Pose_BlendSlots (dest, a, b, t, count)

Original: func_089A0C10

- **Inputs:** `dest`, `a`, `b`: u32 slot numbers; `t`, f32; `count`,
  u32 bones.
- **Behaviour:**
  1. `Pose_Blend?(slot dest, slot a, slot b, t, count)`: for each of the
     first `count` bones, rotation = slerp of `a` toward `b` by `t`,
     translation = `a` × (1 − t) + `b` × t.

### Pose_Load (slot, source, count)

Original: func_089A0C6C

- **Behaviour:**
  1. `Lib_MemCopy(slot's first bone, source, count × 0x20)` (u32).

### Pose_Store (slot, dest, count)

Original: func_089A0CA4

- **Behaviour:**
  1. `Lib_MemCopy(dest, slot's first bone, count × 0x20)`.

### Anim_Relocate (anim, base)

Original: func_089A0CE4

- **Description:** turns the file offsets of an animation loaded from a
  `.anp` file into addresses.
- **Inputs:** `anim`; `base`, u32 address of the file in memory.
- **Reads / changes:** `anim.events`, `anim.tracks`, every track's `keys`
  and `curve`.
- **Behaviour:**
  1. If `events` is not 0, add `base` to it.
  2. If `tracks` is 0, stop. Otherwise add `base` to it.
  3. For each track from 0 while below `trackCount` (re-read each pass,
     unsigned): if `keys` is not 0 add `base`; if `curve` is not 0 add
     `base` (u32 wrap-around). An offset of 0 is left as 0.

### AnimTrack_SamplePackedMatrix (anim, matrixOut, track, time)

Original: func_089A0D60

- **Description:** samples a track of packed keys straight into a bone
  matrix.
- **Inputs:** `anim`; `matrixOut`, 0x40 bytes; `track`, u32; `time`, f32.
- **Reads / changes:** writes `matrixOut`.
- **Behaviour:**
  1. Walk the keys of track `track` (count `keyCount`, unsigned) with the
     decoded key time: stop the walk if `time` < key time; if `time` =
     key time, build the matrix from that key (step 3) and return;
     otherwise the key becomes the previous one. With this test a NaN
     `time` walks to the end (unlike `AnimTrack_SampleFloatPose`).
  2. As there: `cur` = the key the walk stopped at (the last key after a
     full walk), `prev` = the one before it.
  3. If `prev` is the same key as `cur`: decode its rotation into a
     quaternion, `Quat_ToMatrix?(quaternion, matrixOut)`, then decode the
     translation x, y, z into matrix offsets 0x30, 0x34, 0x38. Return.
  4. **[exact]** Otherwise decode both keys, `f = (time − prev.time) /
     (cur.time − prev.time)`, `Quat_Slerp?(q, prev rotation, cur
     rotation, f)`, translation per axis = prev + ((cur − prev) × f),
     `Quat_ToMatrix?(q, matrixOut)`, and store the translation at 0x30,
     0x34, 0x38.
  5. A time before the first key, or a track with no keys, reads from
     address 0 **[quirk Q-701]**.

### Anim_Build (anim, keySource, curveSource, eventSource, format)

Original: func_089A1838

- **Description:** builds an animation from model data: one heap block
  for the tracks, keys and curves, and a separate event table.
- **Inputs:** `anim`, the animation record to fill; `keySource`,
  `curveSource` (or 0), `eventSource` (or 0): see "Animation source";
  `format`, u32 (0: packed keys; otherwise float keys).
- **Output:** none.
- **Reads / changes:** writes the whole animation record; allocates heap
  memory.
- **Behaviour:** **[exact]** order:
  1. Set `events` and `eventCount` to 0.
  2. `trackCount` = the source's track count; `length` = the source's s32
     length converted to f32; field 0x14 = the source's word at 0x0C.
  3. `total` = the sum of `AnimSource_KeyCount?(keySource, i)` for each
     `i` below `trackCount` (re-read each pass).
  4. If `format` is 0, the key size is 0x10 and
     `size = trackCount × 0x10 + total × 0x10`; otherwise the key size is
     0x20 and `size = trackCount × 0x10 + total × 0x20` (u32).
  5. `curveOffset = size`. If `curveSource` is not 0, add `total × 8` to
     `size`.
  6. `tracks = Heap_Alloc(0x10, size)` (not checked). Key storage starts
     at `tracks + trackCount × 0x10`; curve storage at
     `tracks + curveOffset` if `curveSource` is not 0, else 0.
  7. For each track `i` (count re-read): `n` =
     `AnimSource_KeyCount?(keySource, i)`, `src` =
     `AnimSource_Keys?(keySource, i, 0)`, `curve` =
     `AnimSource_Curve?(curveSource, i, 0)` if there is a curve source,
     else 0; `AnimTrack_Build?(track i, key storage, src, n, format,
     curve storage, curve)`. Advance key storage by key size × `n`; if
     there is a curve source, advance curve storage by `n × 8`.
  8. If `eventSource` is not 0: `n` = its count (u32). If `n` is not 0,
     `events = Mem_Alloc(n × 16)` (not checked), else `events` = 0.
     `eventCount = n`. Copy each event field by field (f32, u32, u32,
     u16, u16) from `eventSource + 0x10 + i × 16`.

### AnimTrack_SamplePackedPose (anim, poseOut, keys, keyCount, time)

Original: func_089A1AD8

- **Description:** samples a track of packed keys into a bone pose.
- **Inputs:** as `AnimTrack_SampleFloatPose`, with packed keys.
- **Behaviour:**
  1. Walk as in `AnimTrack_SamplePackedMatrix` step 1 (stop when `time` <
     key time, so NaN walks to the end). On an equal time, decode the
     key's 4 rotation values and 3 translation values into `poseOut` and
     return.
  2. If `prev` is the same key as `cur`, decode `cur` into `poseOut` the
     same way.
  3. **[exact]** Otherwise decode both keys; `f = (time − prev.time) /
     (cur.time − prev.time)`; `Quat_Slerp?(poseOut rotation, prev
     rotation, cur rotation, f)`; then translation per axis = prev +
     ((cur − prev) × f) into `poseOut`.
  4. Time before the first key, or no keys: address 0 is read
     **[quirk Q-701]**.

### SoundGroup_Init (group, capacity)

Original: func_089A25A0

- **Inputs:** `group`; `capacity`, s32.
- **Behaviour:**
  1. If `capacity` > 0 (signed): `table = Mem_Alloc(capacity × 4)` (not
     checked) and each of the `capacity` entries is set to −1. Otherwise
     `table` = 0.
  2. `capacity` field = `capacity`; `count` = 0; `volume` = 1.0.

### SoundGroup_Free (group)

Original: func_089A2628

- **Behaviour:**
  1. If `table` is not 0, `Heap_Free(address of table)`.

### SoundGroup_Add (group, sound) -> entry

Original: func_089A2650

- **Inputs:** `group`; `sound`, s32 sound index.
- **Output:** s32: the table entry used, or −1 if the table is full.
- **Behaviour:**
  1. Read `capacity` and `table` once. Find the first entry, from 0 while
     below `capacity` (signed), that is −1. If none, return −1.
  2. Store `sound` in it; set the `group` field of `Sound_Get(sound)` to
     the group's `id` (the result is not checked for 0); add 1 to
     `count`; return the entry number.

### SoundGroup_InitKeepVolume (group, capacity)

Original: func_089A26E4

- **Behaviour:** as `SoundGroup_Init`, but `volume` is not written.

### Bank_AddRef (bank)

Original: func_089A2760

- **Behaviour:**
  1. Add 1 to `refCount`.

### Bank_Release (bank)

Original: func_089A2770

- **Behaviour:**
  1. Subtract 1 from `refCount` and store it.
  2. If it is now ≤ 0 (signed): if `storage` is 1,
     `Volatile_Free(address of volatileData)`; otherwise
     `Heap_Free(address of heapData)`. Then set `inUse` to 0.

### Channel_Stop (channel)

Original: func_089A27CC

- **Description:** asks for a channel to stop and runs its finish
  callback.
- **Behaviour:**
  1. Set flag 0x20 in `flags`.
  2. If `onFinish` is not 0: call `onFinish(channel.voice, finishArg)`
     **[quirk Q-702]**, then set `onFinish` to 0.
  The channel stays allocated (`sound` unchanged).

### Channel_Start (channel, sound, extra)

Original: func_089A2814

- **Description:** starts a channel's sound on its voice, or (re)programs
  the voice it already has and restarts it.
- **Inputs:** `channel`; `sound`, the sound record; `extra`, passed on.
- **Reads / changes:** the hardware voice; `keyOffMask`, `keyOnMask`.
- **Behaviour:**
  1. If `channel.voice` is −1: call `Channel_AllocVoice?(channel, sound,
     extra)` and return.
  2. Rate: if flag 0x1000 is set, `r = channel.rate`; otherwise
     **[exact]** `r` = truncation toward zero of (f32 of the s32
     `channel.rate` × `pitchScale`). `pitch = Sound_RateToPitch(r)`.
  3. **[exact]** Volume factor `v = sound.volume`. If flag 0x2:
     `v = (f32(speechVolume) × 0.01) × v`; else if flag 0x4: unchanged;
     else `v = (f32(effectsVolume) × 0.01) × v`. Then, if `sound.group` ≥
     0, `v = v × groups[sound.group].volume`. (0.01 is the f32
     0x3C23D70A.)
  4. Program the voice: set voice (`sound.data`, `sound.size`, loop =
     flag 0x10 set); set pitch `pitch`; set the envelope (fixed values:
     no audible envelope).
  5. **[exact]** `L` = truncation of (u32 `left` converted to f32 × `v`),
     `R` likewise from `right` (the u32 is converted as unsigned: values
     with bit 31 set become value + 2^32). Set the voice volume to
     (`L`, `R`, effect `L`, `R`).
  6. Set bit `voice` in `keyOffMask` and in `keyOnMask` (the mixer stops,
     then restarts the voice).

### Channel_SetVolumePair (channel, volumes)

Original: func_089A2A74

- **Behaviour:**
  1. `left` = `volumes[0]`, `right` = `volumes[1]` (two u32); set flag
     0x40.

### Channel_SetRate (channel, rate)

Original: func_089A2A98

- **Behaviour:**
  1. `rate` field = `rate`; set flag 0x40.

### Channel_SetVolume (channel, left, right)

Original: func_089A2AAC

- **Behaviour:**
  1. `left` = `left`, `right` = `right`; set flag 0x40.

### Sound_AllocSlot () -> index

Original: func_089A2AC4

- **Output:** s32: the first sound (from 0 while below `soundCapacity`,
  signed) whose `inUse` is 0, now marked in use (1); or −1.

### Bank_AllocSlot () -> index

Original: func_089A2B1C

- **Output:** s32: the first of the 16 banks whose `inUse` is 0, now set
  to 1; or −1.

### Stream_AllocSlot () -> index

Original: func_089A2B64

- **Output:** s32: the first of the 2 streams whose `inUse` is 0, now set
  to 1; or −1.

### Channel_FindFree () -> index

Original: func_089A2BAC

- **Output:** s32: the first of the 64 channels whose `sound` is −1, or
  −1. The channel is not marked.

### Channel_ComparePriority (a, b) -> order

Original: func_089A2BF0

- **Description:** comparison function for sorting channels (used through
  the C library sort by `Audio_Update?`).
- **Inputs:** `a`, `b`: addresses of channel pointers.
- **Output:** s32 −1, 0 or 1.
- **Behaviour:**
  1. Both channels free (`sound` −1): 0. Only `a` free: 1. Only `b`
     free: −1.
  2. Otherwise compare `priority` (signed): `a` < `b` gives −1, `a` > `b`
     gives 1, equal gives 0.

### Sound_RateToPitch (rate) -> pitch

Original: func_089A2C84

- **Inputs:** `rate`, a sample rate in Hz (used as u32).
- **Output:** u32 pitch, at most 0x1000.
- **Behaviour:**
  1. **[exact]** `p = (rate << 12) / 44100`, all u32 (the shift wraps for
     rates of 2^20 and up, and a negative rate is a huge u32).
  2. If `p` > 0x1000, return 0x1000 **[quirk Q-703]**; else return `p`.

### Audio_MixerThread () -> 0

Original: func_089A2CB4

- **Description:** the mixer: applies the queued voice changes, mixes
  blocks and sends them to the output, with a fade used for pausing.
  Runs on its own thread from `Audio_Init` until `Audio_Shutdown`.
- **Reads / changes:** the mixer state; the hardware voices; the output.
- **Behaviour:** **[exact]**:
  1. `fade` = 1.0, `half` = 0, `outVolume` = 0x8000.
  2. While `mixerRunning` is non-zero (tested before each pass):
     1. If `paused` is non-zero, `fade = fade − 0.05`, else
        `fade = fade + 0.05` (0.05 is the f32 0x3D4CCCCD). Then if
        `fade` < 0.0 set it to 0.0; else if **not** (`fade` ≤ 1.0) set it
        to 1.0.
     2. Four times, for `block` = 0 to 3:
        1. Take `pitchMask`, `volumeMask`, `keyOffMask` and `keyOnMask`
           (each read, then set to 0) and read `effectSendMask` (not
           cleared).
        2. For each bit set in the pitch mask, from voice 0 up: set the
           voice's pitch to `voicePitch[voice]`.
        3. For each bit set in the volume mask, from voice 0 up: `left` =
           the high 16 bits of `voiceVolume[voice]`, `right` = the low 16
           bits; if the same bit of `effectSendMask` is set, set the
           volume to (`left`, `right`, `left`, `right`), else to
           (`left`, `right`, 0, 0).
        4. Key off each voice in the key-off mask, from voice 0 up; then
           key on each voice in the key-on mask.
        5. Mix one block of 256 stereo samples into
           `mixBuffer + half × 0x1000 + block × 0x400`.
        6. `endFlags` = the hardware end flags.
     3. `outVolume` = truncation of (`fade` × 32768.0). Send the half
        (`mixBuffer + half × 0x1000`, 1024 stereo samples) to output
        channel 0 with left and right volume `outVolume`, waiting until
        the output accepts it.
     4. `half` = `half` XOR 1.
  3. When stopped: a last output call on channel 0 with `outVolume` and
     no data (PSP: waits for the output to drain; PC: nothing). Exit the
     thread with result 0.

The fade takes 20 blocks (about 0.46 s) to go from full to silent; since
the output volume, not the voices, is faded, every voice keeps playing
while paused.

### Stream_StartDecoder (stream) -> decoder

Original: func_089A2FD0

- **Description:** opens the music decoder on a stream's data.
- **Output:** s32: the decoder id, or −1.
- **Behaviour:**
  1. Open a decoder on (`data`, `size`). If that fails (negative), return
     −1.
  2. Set its loop count to −1 (for ever) if `loop` is non-zero, else 0
     (the result is ignored). Return the decoder id.

### Sound_DistanceAttenuation (params, distance) -> gain

Original: func_089A3048

- **Inputs:** `params`, three f32: `min` (0x00), `max` (0x04), `half`
  (0x08); `distance`, f32.
- **Output:** f32 gain.
- **Behaviour:** **[exact]**:
  1. `k = −0.6931472 / half` (the f32 0xBF317218, −ln 2), computed first.
  2. If **not** (`distance` ≤ `max`), `d = max` (also for NaN); else if
     `distance` < `min`, `d = min`; else `d = distance`.
  3. Return `Lib_ExpF?((d − min) × k)`: 1.0 at `min`, halving every
     `half` units.

### Sound_Pan3D (emitter, listener, direction, out)

Original: func_089A30B0

- **Description:** left/right volumes of a positioned sound for a
  listener.
- **Inputs:** `emitter`: position x (0x00), z (0x08), attenuation params
  at 0x10 (see `Sound_DistanceAttenuation`); `listener`: position x
  (0x00), z (0x08); `direction`: two f32 at 0x00 and 0x04; `out`: two
  u32.
- **Reads / changes:** writes `out[0]`, `out[1]`.
- **Behaviour:** **[exact]**:
  1. `side` = (`direction[1]`, −`direction[0]`), normalised with
     `Vec2_Normalize?` (a zero vector stays zero).
  2. `offset` = (emitter.x − listener.x, emitter.z − listener.z);
     `dist = Vec2_NormalizeLength?(offset)` (normalises in place, returns
     the length).
  3. `gain = Sound_DistanceAttenuation(emitter + 0x10, dist)`;
     `vol` = to-u32(`gain` × 4096.0), where to-u32 truncates toward zero
     values below 2^31 (as s32) and for values from 2^31 subtracts 2^31
     before truncating, then adds 0x80000000.
  4. `dot = (offset.x × side.x) + (offset.y × side.y)`, clamped: if **not**
     (`dot` ≤ 1.0) use 1.0; else if `dot` < −1.0 use −1.0.
  5. The angle:
     - if **not** (`dist` < 1.5): `angle = Math_ACosVfpu?(dot) × 0.5`;
     - else if `dist` < 0.25: `angle` = 0.7853982 (the f32 0x3F490FDB);
     - else `w = (dist − 0.25) / 1.25` and `angle = ((w × acos) + ((1.0 −
       w) × 1.5707964)) × 0.5` with `acos = Math_ACosVfpu?(dot)` (the
       dot product is computed after `w`).
  6. `out[0]` = to-u32(f32 of `vol` (as unsigned) × `Math_SinVfpu?(angle)`),
     then `out[1]` = to-u32(f32 of `vol` × `Math_CosVfpu?(angle)`).

So a sound straight along `side` has `out[0]` = 0 and `out[1]` = `vol`;
one on the opposite side the reverse; one closer than 0.25 gets about
0.707 × `vol` on both.

### Stream_VolatileCallback (address, stream, release)

Original: func_089A3394

- **Description:** the volatile-memory callback of a stream.
- **Inputs:** `address` (not used); `stream`; `release`, u8.
- **Behaviour:**
  1. If `release` is 1: if the stream's `inUse` is 1, clear its event
     flag, set bit 0x8, and `FileQueue_Cancel(stream.slot, stream)`.
  2. Otherwise: `Stream_Load(stream, 1)` (read the file again in the
     background), whether or not the stream is in use.

### Stream_ChunkLoaded (userA, stream, buffer, sectorCount)

Original: func_089A3404

- **Description:** completion callback of one chunk of a stream.
- **Behaviour:**
  1. `chunk` = `userA` without bit 31; `last` = bit 31 set.
  2. If `volatileBase` is non-zero: `Lib_MemCopy(stream.data + chunk ×
     0x40000, buffer, sectorCount × 2048)` (whole sectors).
  3. If `last`: if `loadPending` is 1, `decoder =
     Stream_StartDecoder(stream)`, then create (not start) the decoder
     thread (`Stream_Thread?`, priority 0x10, 64 KB stack, name
     `Thread 2`) and store its id (negative on failure) in `thread`;
     then set `loadPending` to 0 whether or not the thread was created.
     If `loadPending` was not 1: clear the event flag and set bit 0x10
     (data reloaded).

### Stream_Load (stream, background)

Original: func_089A34F8

- **Description:** reads a stream's whole file into its `data`.
- **Inputs:** `stream`; `background`, u8.
- **Behaviour:** **[exact]**:
  1. `pos` = 0, `chunk` = 0, `offset` = 0. While `pos` < `size`
     (unsigned, `size` re-read each pass):
     1. `bytes` = `size − pos` if that is below 0x40000, else 0x40000.
        `sectors` = `bytes` / 2048, plus 1 if `bytes` mod 2048 is not 0.
        `pos = pos + bytes`. `first = (start + offset) >> 11`.
     2. If `background`: `FileQueue_AddReadFull(slot, first, sectors,
        bounceBuffer, Stream_ChunkLoaded, chunk | (0x80000000 if pos ≥
        the size read at the start of this pass), stream)`, then
        `FileQueue_Service()`.
     3. Otherwise `File_ReadSectors(slot, first, sectors, bounceBuffer)`,
        then, if `volatileBase` is non-zero, `Lib_MemCopy(data + offset,
        bounceBuffer, bytes)` (exact bytes).
     4. `chunk` + 1, `offset` + 0x40000.

### Bank_VolatileCallback (address, bank, release)

Original: func_089A3668

- **Description:** the volatile-memory callback of a bank: stops its
  voices before the memory goes, reloads it after.
- **Inputs:** `address` (not used); `bank`; `release`, u8.
- **Behaviour:**
  1. If `release` is 0: `Bank_Load(bank)` and return.
  2. Set `loaded` to 0. Read `endFlags` once (`e`). `mask` = 0.
  3. For each of the 64 channels: if `sound` is not −1, the sound's
     `bank` ≥ 0, that bank is `bank`, and `voice` is not −1: let `bit` =
     1 << `voice`; if `keyOnMask` has `bit`, clear it there; add `bit` to
     `mask` and to `keyOffMask`.
  4. If `e` AND `mask` is not `mask`: repeat { sleep 1 ms; re-read
     `endFlags` } until `endFlags` AND `mask` = `mask`.

### Bank_ChunkLoaded (userA, bank, buffer, sectorCount)

Original: func_089A3798

- **Behaviour:**
  1. If `volatileBase` is non-zero: `Lib_MemCopy(bank.volatileData +
     chunk × 0x40000, buffer, sectorCount × 2048)` (whole sectors
     **[quirk Q-704]**).
  2. If bit 31 of `userA` is set, set `loaded` to 1.

### Bank_Load (bank)

Original: func_089A3828

- **Description:** starts reading a bank's file in the background.
- **Behaviour:** **[exact]**:
  1. If `archive` is not 0: `Archive_GetEntryLocation?(archive, bank
     name, info)`; the file slot is the archive's slot, `start` = the
     entry's sector × 2048, `size` = its size (a name not found gives 0
     and 0, so nothing is read).
  2. Otherwise: `slot = File_Open(bank name)`, `start` = 0, and `size`
     from `File_GetInfo(slot, …)` (the file is not closed here
     **[quirk Q-705]**).
  3. As `Stream_Load` in background mode, with chunks of at most 0x40000
     bytes, but `first = start >> 11` with `start` advanced by 0x40000
     per chunk, callback `Bank_ChunkLoaded`, `userB` = the bank. Before
     queueing each chunk: if `resumedFlag` is non-zero, first queue a
     1-sector read of `first` into `bounceBuffer` with no callback and
     clear `resumedFlag`.
  4. Call `FileQueue_Service()` after queueing each chunk.

### Audio_Init (soundCapacity, groupCount)

Original: func_089A39D4

- **Description:** starts the sound system (startup calls it with 256
  and 32).
- **Inputs:** `soundCapacity`, `groupCount`: s32.
- **Behaviour:** **[exact]** order:
  1. Load the PSP modules (sascore, audiocodec, libatrac3plus,
     videocodec, mpegbase, mpeg; results ignored). Nothing on PC.
  2. `soundCapacity` = the argument; `sounds = Mem_Alloc(soundCapacity
     × 0x40)`; `banks = Mem_Alloc(0x540)`.
  3. Every sound's `inUse` = 0 (count re-read, signed); every bank's
     `inUse` = 0; both streams' `inUse` = 0; every channel's `sound` and
     `voice` = −1.
  4. `audioEnabledA` = 1, `effectsVolume` = 100, `musicVolume` = 100,
     `pitchScale` = 1.0, `speechVolume` = 100.
  5. If `groupCount` > 0: `groups = Mem_Alloc(groupCount × 4)`, each entry
     0; else `groups` = 0. `groupCount` = the argument.
  6. `pitchMask`, `volumeMask`, `keyOnMask`, `keyOffMask`, `unknownE4`,
     `endFlags` = 0.
  7. Reserve the output channels (`AudioLib_Init?`); channel 0: 1024
     samples per block, channels 1 and 2: 256; all stereo.
  8. Initialise the voice hardware for 256-sample blocks. If that fails,
     return (no mixer, no bounce buffer).
  9. `reverbVolume` = 0x1000, `reverbWet` = 0; reverb type 4, dry on /
     wet `reverbWet`, return volume `reverbVolume` on both sides.
  10. `mixerRunning` = 1; create the mixer thread (`Audio_MixerThread`,
      priority 0x10, 64 KB stack, name `Thread 1`) into `mixerThread`. If
      that fails, return. Start it; only if starting succeeds,
      `bounceBuffer = Heap_Alloc(0x10, 0x40000)`.

### Audio_Shutdown ()

Original: func_089A3D54

- **Behaviour:**
  1. `mixerRunning` = 0; wait for the mixer thread to end, delete it.
  2. `Heap_Free(address of bounceBuffer)`.
  3. If `groups` is not 0: for each entry below `groupCount` (re-read)
     that is not 0, `SoundGroup_Free(entry)` then `Heap_Free(address of
     the entry)`; then `Heap_Free(address of groups)`.
  4. `Heap_Free(address of sounds)`, `Heap_Free(address of banks)`;
     release the output channels (`AudioLib_Shutdown?`).

### Sound_Flush ()

Original: func_089A3E44

- **Description:** ends every channel: used between levels.
- **Behaviour:** **[exact]**:
  1. For each channel `i` from 0 to 63: if `sound` ≥ 0 and `voice` < 0:
     if `onFinish` is not 0 call `onFinish(i, finishArg)`; set `sound`
     to −1.
  2. `Audio_Update?()`. Wait two vblanks. Read the end flags (result not
     used).
  3. For each channel with `voice` ≥ 0: set bit `voice` in `keyOffMask`;
     clear flag 0x20.
  4. Wait two vblanks; `Audio_Update?()`. (A last pass over the channels
     changes nothing.)

### Audio_PauseAll ()

Original: func_089A3FA8

- **Behaviour:**
  1. If `paused` is non-zero, return. Set `paused` to 1 (the mixer fades
     out).
  2. For each stream in use (`inUse` = 1): clear its event flag, set bit
     0x2.
  3. `AudioLib_Pause?(0x10)`.

### Audio_ResumeAll ()

Original: func_089A404C

- **Behaviour:**
  1. If `paused` is 0, return. Set it to 0.
  2. For each stream in use: set bit 0x4 of its event flag (not cleared
     first).
  3. `AudioLib_Resume?()`.

### Sound_Destroy (sound)

Original: func_089A40D8

- **Inputs:** `sound`, s32 index.
- **Behaviour:**
  1. `Channel_Stop` every channel (0 to 63) whose `sound` is `sound`.
  2. If the sound's `bank` ≥ 0, `Bank_Release(that bank)`; otherwise
     `Heap_Free(address of the sound's data)`.
  3. `inUse` = 0.

### Sound_Create (bank, offset, size, rate) -> sound

Original: func_089A41A0

- **Description:** creates a sound from a piece of a loaded bank.
- **Inputs:** `bank`, s32 index; `offset`, `size`: u32 within the bank's
  data; `rate`, s32 Hz.
- **Output:** s32 sound index, or −1 if no slot is free.
- **Behaviour:**
  1. `index = Sound_AllocSlot()`; if negative return −1. `id` = index +
     0x40.
  2. If the bank's `shared` is non-zero: `size` field = `size`, `rate`
     field = `rate`, `bank` field = `bank`, `Bank_AddRef(bank)`, and
     `data` = (`volatileData` if `storage` is non-zero, else `heapData`)
     + `offset`.
  3. Otherwise: `size` field = `size − 0x30`, `rate` field = `rate`,
     `bank` field = −1, `data = Heap_Alloc(0x40, size − 0x30)`, and
     `Lib_MemCopy(data, heapData + offset + 0x30, size − 0x30)` (a
     0x30-byte header is skipped; `heapData` is used whatever `storage`
     says).
  4. `volume` = 1.0, `group` = −1, `name` = empty string. Return `index`.

### Sound_Play (sound, left, right, loop, rawRate) -> channel

Original: func_089A436C

- **Description:** plays a sound (the game's usual call, with volumes
  0x1000). While paused, the sound goes to a wave player instead.
- **Inputs:** `sound`, s32; `left`, `right`, s32 volumes; `loop`,
  `rawRate`: u8.
- **Output:** s32 channel, or −1 (always −1 while paused).
- **Behaviour:**
  1. If `paused` is non-zero:
     1. Find the first of the 8 wave players whose status is not 1
        (`WavePlayer_Status?`). If none, return −1.
     2. **[exact]** `v = sound.volume`; if `sound.group` ≥ 0, `v = v ×
        group volume`. `a = v × 127.0`. `l` = truncation of (`a` ×
        (f32(`left`) × 2^−12)); `r` likewise with `right`. The category
        volume settings are not applied **[quirk Q-706]**.
     3. `WavePlayer_Start?(player, sound.data, sound.size, 1 if loop else
        2)`, `WavePlayer_SetVolume?(player, l, r)`. Return −1.
  2. Otherwise `c = Channel_FindFree()`; if −1, return −1.
  3. Fill channel `c`: `sound`; `voice` = −1; `priority` = 0; `rate` =
     the sound's `rate`; `flags` = 0x10 if `loop` else 0; `left`,
     `right`; `startLeft`/`startRight` = the same; `onFinish` = 0,
     `finishArg` = 0. Then add 0x1002 to `flags` if `rawRate` is
     non-zero, else 0x9. Return `c`.

### Sound_PlayWithPriority (sound, priority, volumes, unused, rate, loop) -> channel

Original: func_089A45FC

- **Inputs:** `sound`, `priority`: s32; `volumes`, two u32; `unused`;
  `rate`, s32 (−1: the sound's rate); `loop`, u8.
- **Output:** s32 channel, or −1.
- **Behaviour:**
  1. `c = Channel_FindFree()`; if −1 return −1.
  2. Fill channel `c`: `sound`, `voice` −1, `priority`, `rate` (the
     sound's `rate` if `rate` is −1), `flags` = 0x89, `left`/`right` from
     `volumes`, `startLeft`/`startRight` the same, `onFinish` and
     `finishArg` 0; add flag 0x10 if `loop`. Return `c`.

### Channel_Get (index) -> channel

Original: func_089A46F0

- **Output:** the channel record for 0 ≤ `index` < 64 (signed), else 0.

### Sound_Get (index) -> sound

Original: func_089A472C

- **Output:** the sound record for 0 ≤ `index` < `soundCapacity`
  (signed), else 0.

### Stream_Open (name, archive, loop, flagB, background) -> stream

Original: func_089A4764

- **Description:** opens a music file as a stream: reads it whole into
  volatile memory and starts its decoder.
- **Inputs:** `name`; `archive` or 0; `loop`, `flagB`, `background`: u8.
- **Output:** s32 stream index, or −1.
- **Behaviour:** **[exact]**:
  1. `s = Stream_AllocSlot()`; if negative, return −1.
  2. `decoder` = −1; byte 0x01 = 0; byte 0x03 = `flagB`; `loop`; `index`
     = `s`; `loadPending` = `background`; byte 0x04 = 0.
  3. With an archive: `Archive_GetEntryLocation?(archive, name, info)`;
     `slot` = the archive's slot; `start` = sector × 2048; `size`. If
     `start` and `size` are both 0, free the stream (`inUse` 0) and
     return −1.
  4. Without: `slot = File_Open(name)`; if negative, free the stream and
     return −1. `start` = 0; `size` from `File_GetInfo`.
  5. Create the event flag (name `StreamStream`, all bits clear) into
     `events`, and clear it.
  6. `data = Volatile_Alloc(((size + 0x7FF) with the low 11 bits cleared)
     + 2, Stream_VolatileCallback, stream)`. `decoder` = −1,
     `thread` = −1.
  7. If `data` is not 0: `Stream_Load(stream, loadPending)`. Then, if
     `loadPending` is 0 (re-read): `decoder =
     Stream_StartDecoder(stream)` and create (not start) the decoder
     thread as in `Stream_ChunkLoaded` into `thread`.
     (In background mode `Stream_ChunkLoaded` does this when the last
     chunk arrives.)
  8. Return `s`, also when `data` was 0 **[quirk Q-707]**.

## Quirks

- **Q-700, packed float zero.** The 16-bit decoder treats only the raw
  value 0x0000 as zero. Values with exponent bits 0 but another bit set
  (for example 0x8000, "negative zero") decode to ±(1 + m/512) × 2^−31,
  not 0 as [../formats/animations.md](../formats/animations.md) says.
  The difference is tiny but changes bits; the engine decodes exactly as
  described in "16-bit packed float".
- **Q-701, sampling before the first key.** All key and curve samplers
  keep a "previous key" that starts as none (address 0). A time before
  the first key's time (for the float-pose and curve samplers also a NaN
  time), or a track with no keys, makes them read key data from address
  0, which faults on the PSP. Game data always starts at time 0 and the
  callers pass times ≥ 0, so this is not expected to happen; the engine
  treats it as a fatal error.
- **Q-702, finish callback argument.** `Channel_Stop` calls the finish
  callback with the channel's voice number, while `Sound_Flush` calls it
  with the channel's index. Callbacks that use their first argument see
  different values for the same channel.
- **Q-703, rates above 44 100 Hz are clamped.** `Sound_RateToPitch`
  never returns more than 0x1000, so a sound (or `pitchScale`) cannot
  play faster than 44 100 Hz; and the u32 shift wraps for rates ≥ 2^20.
- **Q-704, whole sectors copied for banks.** `Bank_ChunkLoaded` copies
  every chunk as whole sectors, so the last chunk writes up to 2047 bytes
  past the end of the file's data in the bank's memory (streams allocate
  room for this; the bank allocation is outside this page, to verify).
  The direct stream path (`Stream_Load` without background) copies the
  exact byte count.
- **Q-705, loose bank files are not closed.** `Bank_Load` opens a loose
  bank file with `File_Open` and never closes it, so every such load
  (including reloads after the memory comes back) uses up a file slot
  (to verify whether anything outside this page closes it).
- **Q-706, paused sounds ignore the volume settings.** While paused,
  `Sound_Play` plays through a wave player with the sound and group volume
  only; `effectsVolume` and `speechVolume` are not applied, and the
  caller gets −1 although the sound plays.
- **Q-707, stream without memory.** If `Volatile_Alloc` fails,
  `Stream_Open` still returns the stream's index with the stream in use,
  but with no data, no decoder and no thread.

## Open questions

- Outside this page and named provisionally: `AnimTrack_SampleFloatMatrix?`,
  `AnimTrack_Build?`, `AnimSource_KeyCount?`, `AnimSource_Keys?`,
  `AnimSource_Curve?`, `Quat_Slerp?`, `Quat_Multiply?`, `Quat_ToMatrix?`,
  `Pose_ToMatrix?`, `Pose_Blend?`, `Pose_SetIdentity?` (VFPU code: their
  exact approximations belong to their own entries), `Vec2_Normalize?`,
  `Vec2_NormalizeLength?`, `Math_SinVfpu?`, `Math_CosVfpu?`,
  `Math_ACosVfpu?`, `Lib_ExpF?`, `Archive_GetEntryLocation?`,
  `Channel_AllocVoice?`, `Audio_Update?`, `Stream_Thread?`,
  `WavePlayer_Status?`, `WavePlayer_Start?`, `WavePlayer_SetVolume?`,
  `AudioLib_Init?`, `AudioLib_Shutdown?`, `AudioLib_Pause?`,
  `AudioLib_Resume?`, `Audio_SetMusicVolume`, `Audio_SetEffectsVolume?`,
  `Audio_SetSpeechVolume?`.
- The per-voice pitch and volume tables hold 28 entries while the masks
  have 32 bits: either the game never uses voices 28–31, or their entries
  overlap the next table. Depends on `Channel_AllocVoice?`.
- The pose buffer has 4 slots of 28 bones; which slot is used for what is
  up to the character code.
- Which channel flags (0x8, 0x80, 0x800) mean what, and how `Audio_Update?`
  uses `startLeft`/`startRight`, priorities and flag 0x40: next page.
- `Stream_Open`'s 4th argument (byte 0x03) and bytes 0x01/0x04: used by
  the stream thread.
- The `direction` given to `Sound_Pan3D` is read as two consecutive
  floats while positions use x and z: check the callers' layout.

## Derived from

The functions named on each entry, plus: the strings in the executable
(module paths, thread names `Thread 1`/`Thread 2`, `StreamStream`); the
callers' arguments seen in `Sys_Startup` (256 sounds, 32 groups), the
volume setters and the sound-bank loader (read only to name fields); the
format pages for `.anp` and the audio files. Not yet checked on the
running game.
