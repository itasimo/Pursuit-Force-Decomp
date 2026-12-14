# Sound libraries, wave players and the C/C++ runtime

This page covers a block of library code linked into the game from the PSP
SDK and from the compiler's C++ runtime. It holds four groups:

1. **Voice hardware wrappers** (`Sas_*`): thin wrappers around the PSP's
   voice-synthesis library, used by the sound system
   ([anim-audio.md](anim-audio.md), [audio-draw.md](audio-draw.md)). Each
   refuses with a fixed error code until the library has been initialised.
2. **The wave library** (`Wave_*`, `WavePlayer_*`, `AudioOut_*`): the SDK's
   small software mixer. It reserves the game's output channels and runs
   **8 wave players**, which the game uses only while it is paused, when the
   voice hardware is stopped. A thread named `SceWaveMain` decodes the
   players' sounds (VAG ADPCM or 16-bit PCM), mixes them in software and
   sends the result to its own output channel.
3. **The vertical-blank handler hook** (`VBlank_SetHandler`).
4. **The C++ runtime**: `operator new` and `delete`, the start-up runner of
   static constructors, array construction (`Rt_ArrayNew`), the abort
   messages, and the exception-handling machinery (throw, catch matching,
   cleanup while unwinding, and the small arena that exception objects are
   allocated from).

One entry per original function. Call order and the arithmetic of the
mixer and decoder are exact; they decide what is heard while the game is
paused.

### Platform notes (what the PC engine replaces)

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| voice-synthesis library calls (set voice, envelope, reverb, end flags) | the engine's own voice mixer as specified in [anim-audio.md](anim-audio.md); these wrappers only add the "not initialised" check |
| reserve / release an output channel (any free channel, N samples per block, stereo) | open / close a 44 100 Hz 16-bit stereo output stream that takes blocks of N frames |
| set a channel's block length, change its format | change the block length / mono-stereo format of that stream |
| blocking output with left/right volumes 0–0x8000 | queue one block at those volumes, waiting until the device can take it; a null buffer only waits until the queued data has drained |
| "rest length" of a channel | how many frames are still queued |
| create / start / wait for / delete a thread; delay N µs; exit thread | ordinary host threads and sleeps |
| sub-interrupt 30 (vertical blank) handler register / enable / release | a callback called once per displayed frame (about 59.94 Hz) |
| `longjmp` into a try block | the engine's own non-local return (or native C++ exceptions, see below) |

**C++ exceptions.** The only exception the shipped game can raise is
`std::bad_alloc`, from `Rt_OperatorNew` when the C library's `malloc` fails
(the game's own heap is separate, see [files.md](files.md)). A native
engine may implement the runtime entries with the host compiler's own
`new`, `delete` and exceptions, provided the observable results stay the
same: an exception that nothing catches ends the program, and the order of
destructor calls is the language's. The entries below describe the
original exactly for completeness and for verification.

## Data

### Voice hardware wrapper globals

| Name | Type | Meaning |
|------|------|---------|
| sasReady | s32 | non-zero once `Sas_Init` has succeeded |
| sasContext | record | the voice library's working area, passed to every call |

Error code **0x80420100** means "voice library not initialised".

### Wave library globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| waveState | s32 | 0 | 0: not initialised; 1: initialised, mixer thread not running; 3: mixer thread running |
| waveStopRequest | s32 | 0 | set to 1 to make the mixer thread end |
| threadArgs | 3 × s32 | | copied to the mixer thread when it starts: thread id, wave channel, thread priority |
| outChannels | 3 × s32 | | hardware ids of the game's output channels 0, 1 and 2 |
| players | 8 × player (0x4C bytes) | 0 | the wave players, numbered 0–7 |
| pending | 8 × player (0x4C bytes) | 0 | for each player, the values it takes when its current fade ends |
| blockBuffer | 16 bytes | | one ADPCM block being decoded |
| scratch | 0x70 bytes | | one decoded segment of one player (28 frames) |
| blockBufferPtr, scratchPtr | pointers | none | point at the two buffers above while the library is initialised |
| outputBuffers | 2 × 0x700 bytes | | two output buffers, each 448 stereo frames (16 segments of 28 frames) |

The word right after `outChannels` belongs to the C++ runtime (the "previous
block" field of the exception arena's first block, see below); it is 0 in
practice. `AudioOut_*` functions accept channel number 3 and read it (see
**Q-2500**).

#### Wave player (0x4C bytes)

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | data | the sound data (none for a callback player) |
| 0x04 | s32 | size | data size in bytes |
| 0x08 | s32 | volumeLeft | 0–4096 (4096 = full) |
| 0x0C | s32 | volumeRight | 0–4096 |
| 0x10 | s32 | loopStart | ADPCM: byte offset to jump back to |
| 0x14 | s32 | loopEndSeen | ADPCM: offset of the last loop-end block met (written, never read here) |
| 0x18 | u32 | flags | see below |
| 0x1C | s32 | playing | 0: silent; non-zero: mixed |
| 0x20 | s32 | offset | byte offset of the next data to read |
| 0x24, 0x28, 0x2C | s32 | — | cleared and copied, never used |
| 0x30 | s32 | history1 | ADPCM decoder: last output sample |
| 0x34 | s32 | history2 | ADPCM decoder: the sample before it |
| 0x38 | s32 | fade | current fade factor 0–127 (127 = no fade) |
| 0x3C | s32 | fadeLength | frames a fade lasts; set to 112 |
| 0x40 | s32 | fadeCounter | frames of the current fade done |
| 0x44 | function | callback | callback players: produces the data |
| 0x48 | value | callbackArg | passed to the callback |

Player flags:

| Bits | Meaning |
|------|---------|
| 0x000000FF (low byte) | ADPCM players: the play mode, 0, 1 (loop) or 2 (once; the game uses 1 and 2). PCM players: bit 0 = loop |
| 0x00000100 | the data is 16-bit PCM, not VAG ADPCM |
| 0x00000200 | PCM data is stereo (interleaved left, right); otherwise mono |
| 0x00000400 | callback player: no data block, the callback supplies the data |
| 0x00010000 | when the fade ends, take every pending field (playing, offset, both volumes, both histories, the fields at 0x28 and 0x2C) |
| 0x00020000 | when the fade ends, take the pending playing, offset, histories and 0x28 / 0x2C (not the volumes) |
| 0x00040000 | when the fade ends, take the pending `playing` only |
| 0x00100000 | a fade is running |

#### Wave library error codes (returned as s32)

| Code | Meaning |
|------|---------|
| 0x80440001 | initialisation failed, or already initialised |
| 0x80440002 | shutdown refused (not in state 1) |
| 0x80440003 | start refused (not in state 1), or the thread could not be created or started |
| 0x80440004 | stop refused (thread not running) |
| 0x80440005 | player number not below 8 |
| 0x80440006 | bad data pointer |
| 0x80440007 | bad size |
| 0x80440009 | the player is playing |
| 0x8044000A | volume out of range |
| 0x80440010 | channel number not below 4 |
| 0x80440011 | bad block length |
| 0x80440012 | thread priority out of range |

#### VAG ADPCM block and coefficient table

A block is 16 bytes: byte 0 = predictor (high 4 bits) and shift (low 4
bits); byte 1 = block flags; bytes 2–15 = 28 four-bit samples, each byte
holding the earlier sample in its low half. Flag values with a meaning
here: 3 = loop end (jump to `loopStart`), 6 = loop start, 7 = end block
(not decoded).

The predictor coefficients are read as signed bytes from a 21-byte table:
`f0 = table[p]`, `f1 = table[p + 5]` for predictor `p` (0–15):

| Index | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 |
|-------|---|---|---|---|---|---|---|---|---|---|----|----|----|----|----|----|----|----|----|----|----|
| Value | 0 | 60 | 115 | 98 | 122 | 0 | 0 | −52 | −55 | −60 | 0 | 0 | 83 | 99 | 101 | 87 | 97 | 118 | 101 | 77 | 97 |

Indices 0–9 are the standard VAG coefficients; 10–20 are padding and the
first letters of the thread name `SceWaveMain` that follow in memory
(**Q-2503**).

### C++ runtime: exception-handling stack

The runtime keeps a stack of **entries**, linked through their first word,
each living in the stack frame of the code that pushed it. `ehTop` points
at the innermost one.

| Offset | Type | Meaning (all kinds) |
|--------|------|---------------------|
| 0x00 | ptr | next (outer) entry |
| 0x04 | u8 | kind |

| Kind | Meaning | Fields |
|------|---------|--------|
| 0 | try block | 0x08: jump buffer to resume at the handler; 0x64: catch list (or none); 0x68: the exception record this try block is currently handling (0 when none); 0x6C (u16): the cleanup state at the try |
| 1 | function with local objects | 0x08: cleanup table (12-byte records); 0x0C: table of variable addresses; 0x10: array descriptor table (12-byte records); 0x14 (u16): the caller's cleanup state |
| 2 | exception specification | 0x08: list of allowed types (catch-list format), none = "throws nothing" |
| 3 | an exception record's own entry (pushed while it is being thrown) | — |
| 4 | array being constructed or destroyed | 0x08: array record |

**Catch list** (also used for exception specifications): 8-byte items, `type
descriptor` (pointer) at 0 and a flags byte at 4: 0x01 = pointer type,
0x02 / 0x04 = qualifier bits, 0x10 = catch-all (`...`), 0x20 = last item.
A **type descriptor** has, at 0x0C, an identity value (two descriptors
with the same non-zero value are the same type) and at 0x10 its list of base
classes (none if it has no bases).

**Cleanup record** (12 bytes, numbered from 0 in the cleanup table): 0x00
destructor (or other cleanup function); 0x04 (u16) variable number (or
array descriptor number with flag 0x08); 0x06 (u16) number of the next
record to run; 0x08 (u8) flags: 0x01 the variable holds a pointer to the
object; 0x02 the object exists only if the flag variable whose number is
in the u16 at offset 0x10 of the record (that is, offset 4 of the next
record) is non-zero; 0x04 call the function with the object and nothing
else; 0x08 the object is an array described by an array descriptor; 0x40
pass 0 instead of 2 as the destructor's second argument; 0x80 store 0 into
the variable instead of calling anything. **Array descriptor** (12 bytes):
0x00 (u16) variable number, 0x04 element count, 0x08 element size.

#### Runtime globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| ehTop | ptr | none | innermost exception-handling entry |
| cleanupState | u16 | 0 | number of the next cleanup record to run in the innermost function (0xFFFF = none) |
| exceptions | ptr | none | list of live exception records, newest first |
| newHandler | function | none | the `new` handler; none means "throw `std::bad_alloc`" |
| caughtClause | s32 | | 1-based number of the catch clause chosen by the last throw |
| voidPointerId | value | | its **address** is the identity value of the type `void` |
| caughtObject | ptr | | address of the caught object (or of the stored pointer) |
| arrayHeaderSize | u32 | 16 | bytes in front of an array created by `Rt_ArrayNew` |
| staticConstructors | table | | 8-byte items {function, priority}, ended by a null function; six items, all priority 0: `States_Construct`, `States_ConstructLight`, `StaticCtor_3?` (a static constructor in the gameplay code, not yet specified), `SceneLights_Construct`, `UnusedLight_Construct`, `Sys_ClearUnusedFlagA` |

#### Exception record (0xA4 bytes, from the exception arena)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | next (older) record |
| 0x04 | ptr | type descriptor of the thrown object |
| 0x08 | function | the object's destructor, or none |
| 0x0C | u8 | type flags (catch-list flag format; bit 0 = pointer) |
| 0x10 | value | extra type information passed to the matcher |
| 0x14 | value | extra type information passed to the matcher |
| 0x18 | ptr | the thrown object |
| 0x1C | ptr | for pointer types: the pointer value, stored when caught |
| 0x20 | ptr | the innermost idle try block at the time it was created |
| 0x24 | ptr | for a rethrow copy: the original record |
| 0x28 | s32 | reference count |
| 0x2C | u8 | 1: this is a rethrow copy |
| 0x2D | u8 | 1: this record's reference has been released |
| 0x2E | u8 | 1: the object has been destroyed |
| 0x2F | u8 | 1: a handler has been chosen (or terminate is being called) |
| 0x30 | u8 | 1: the record's own entry has been pushed |
| 0x31 | u8 | 1: the throw has started |
| 0x32 | u8 | extra type information passed to the matcher |
| 0x34 | entry | the record's own stack entry (kind 3) |

#### Array record (0x24 bytes, kind-4 entries)

| Offset | Type | Meaning |
|--------|------|---------|
| 0x00 | ptr | the array |
| 0x04 | s32 | element count |
| 0x08 | s32 | element size |
| 0x0C | s32 | elements done (constructed, or destroyed) |
| 0x10 | s32 | 1 while constructing, 0 while destroying |
| 0x14 | s32 | 1 if the runtime allocated the array itself |
| 0x18 | function | destructor |
| 0x1C | function | deallocation function, or none |
| 0x20 | s32 | non-zero: the deallocation function takes the size as well |

#### Exception arena

Exception records and objects come from a stack-like arena of blocks.

| Name | Type | Meaning |
|------|------|---------|
| arenaBlock | ptr | the current block (none until first use) |
| arenaAllocations | ptr | the most recent allocation's header (a list through the headers) |
| firstBlock | block record | the static first block |
| firstBuffer | 0x2000 bytes | its memory |

Block record (0x14 bytes): 0x00 previous block; 0x04 base address; 0x08
capacity in bytes; 0x0C bytes used; 0x10 (u8) 1 if the base was obtained
with `malloc`. Allocation header (16 bytes, just before each allocation):
0x00 previous allocation; 0x04 size; 0x08 address of the allocation; 0x0C
(u8) 1 if the allocation holds a block record.

## Functions

### Sas_SetVoice (voice, data, size, loop) -> result

Original: func_089BD638

- **Description:** gives a hardware voice its sample data.
- **Inputs:** `voice` s32; `data` pointer; `size` s32 bytes; `loop` s32.
- **Output:** s32: 0x80420100 if the voice library is not initialised,
  otherwise the library's result.
- **Reads / changes:** `sasReady`, `sasContext`.
- **Behaviour:**
  1. If `sasReady` is 0, return 0x80420100.
  2. Otherwise set the voice's data in `sasContext` (voice, data, size,
     loop) and return the result.

### Sas_SetADSR (voice, mask, attack, decay, sustain, release) -> result

Original: func_089BD694

- **Description:** sets a voice's envelope.
- **Inputs:** `voice` s32; `mask` s32 (which of the four values to set);
  the four envelope values, s32.
- **Output:** s32: 0x80420100 if not initialised, otherwise the library's
  result.
- **Behaviour:** as `Sas_SetVoice`, with the envelope call.

### Sas_GetEndFlags () -> flags

Original: func_089BD700

- **Output:** u32: 0 if the voice library is not initialised; otherwise
  the library's end-flag mask (bit `v` set when voice `v` is not playing).
- **Behaviour:** if `sasReady` is 0 return 0; else return the end flags.

### Sas_SetReverbOn (dry, wet) -> result

Original: func_089BD73C

- **Inputs:** `dry`, `wet`: s32, 1 = on, 0 = off.
- **Output:** 0x80420100 if not initialised, else the library's result.
- **Behaviour:** as `Sas_SetVoice`, with the "dry / wet paths on" call.

### Sas_SetReverbVolume (left, right) -> result

Original: func_089BD788

- **Inputs:** `left`, `right`: s32, 0x1000 = full.
- **Output:** 0x80420100 if not initialised, else the library's result.
- **Behaviour:** as `Sas_SetVoice`, with the reverb return volume call.

### Sas_SetReverbType (type) -> result

Original: func_089BD7D4

- **Inputs:** `type`: s32 reverb type (the game uses 4).
- **Output:** 0x80420100 if not initialised, else the library's result.
- **Behaviour:** as `Sas_SetVoice`, with the reverb type call.

### Sas_InitDefault () -> result

Original: func_089BD810

- **Description:** initialises the voice library for 256-sample blocks.
- **Output:** what `Sas_Init(256)` returns (0 on success).
- **Behaviour:** call `Sas_Init(256)` and return its result.

### Wave_Init () -> result

Original: func_089BD82C

- **Description:** sets up the wave library and reserves the four output
  channels: the wave mixer's own and the game's channels 0–2.
- **Output:** s32: 0 on success, 0x80440001 on failure or if already
  initialised.
- **Reads / changes:** `waveState`, `blockBufferPtr`, `scratchPtr`,
  `players`, `pending`, `threadArgs` (wave channel), `outChannels`.
- **Behaviour:** **[exact]** order:
  1. If `waveState` is not 0, return 0x80440001 (nothing changes).
  2. Point `scratchPtr` at `scratch` and `blockBufferPtr` at
     `blockBuffer`. Clear all 0x260 bytes of `players`, then all 0x260
     bytes of `pending`.
  3. Reserve an output channel of 0x1C0 (448) samples, stereo; store its id
     as the wave channel. If the result is negative, return 0x80440001.
  4. Reserve a channel of 256 samples, stereo, as `outChannels[0]`. If
     negative: release the wave channel, return 0x80440001.
  5. The same for `outChannels[1]`; if negative, release the wave channel
     and channel 0, return 0x80440001.
  6. The same for `outChannels[2]`; if negative, release the wave
     channel, channel 0 and channel 1 (in that order), return 0x80440001.
  7. Set `waveState` to 1 and return 0.

### WavePlayer_Load (player, data, size, flags) -> result

Original: func_089BD99C

- **Description:** prepares a wave player with a sound, stopped, at full
  volume. Playback starts with `WavePlayer_Play`.
- **Inputs:** `player` u32; `data` pointer; `size` u32 bytes; `flags` u32
  (player flags; the game passes 1 = loop or 2 = once, ADPCM).
- **Output:** s32: 0, or an error code.
- **Reads / changes:** the player.
- **Behaviour:** **[exact]** checks in this order:
  1. `player` not below 8 (unsigned): return 0x80440005.
  2. `size` above 0x1800000 (unsigned): return 0x80440007.
  3. `WavePlayer_Status(player)` non-zero: return 0x80440009.
  4. If `flags` has 0x400 (callback player): `data` not none → return
     0x80440006; `size` not 0 → return 0x80440007. Otherwise: `data` none →
     0x80440006; `size` 0 → 0x80440007.
  5. Set `data` and `size` (both 0 for a callback player), `flags`,
     `volumeRight` = 4096, `fadeLength` = 112, `fadeCounter` = 0, `offset`
     = 0, `playing` = 0, `volumeLeft` = 4096, both histories 0, the fields
     at 0x24, 0x28, 0x2C = 0, `loopStart` = 0, `loopEndSeen` = 0. The
     callback fields are not touched. Return 0.

### WavePlayer_Status (player) -> playing

Original: func_089BDAF4

- **Output:** s32: 0x80440005 if `player` is not below 8 (unsigned);
  otherwise the player's `playing` field (0 or 1).

### WavePlayer_Play (player, left, right) -> result

Original: func_089BDB28

- **Description:** starts a loaded player from the beginning at the given
  volumes. If it is already playing, it fades out first and then restarts
  from the beginning with the new volumes.
- **Inputs:** `player` u32; `left`, `right` u32 volumes 0–127.
- **Output:** s32: 0 or an error code.
- **Reads / changes:** the player and its pending copy.
- **Behaviour:** **[exact]**:
  1. `player` not below 8 (unsigned): return 0x80440005. `left` not below
     128 (unsigned): return 0x8044000A. `right` not below 128: return
     0x8044000A.
  2. If the player's `data` is none and its flags lack 0x400, return
     0x80440006.
  3. Convert each volume: `v' = (v × 4096) / 127`, truncated (so 127 gives
     4096, 64 gives 2064).
  4. If the player is playing: in its **pending** copy set `playing` = 1,
     the field at 0x2C = 0, `offset` = 0, both histories 0, the field at
     0x28 = 0, `volumeLeft` and `volumeRight` = the converted values; then
     set bits 0x110000 in the player's flags (fade out, then take every
     pending field) **[quirk Q-2502]**.
  5. Otherwise set the same fields directly in the player (`playing` = 1,
     0x2C, `offset`, histories, 0x28 = 0, the volumes).
  6. Return 0.

### WavePlayer_Stop (player) -> result

Original: func_089BDC94

- **Output:** s32: 0x80440005 if `player` is not below 8, else 0.
- **Behaviour:**
  1. If the player is playing: in its pending copy set 0x2C, `playing`,
     `offset`, both histories and 0x28 to 0; set bits 0x120000 in the
     player's flags (fade out, then stop and rewind).
  2. Otherwise set the player's 0x2C, `offset`, histories and 0x28 to 0.
  3. Return 0.

### AudioOut_SetBlockLength (channel, samples) -> result

Original: func_089BDD20

- **Inputs:** `channel` u32 (0–2 meaningful); `samples` u32.
- **Output:** s32: 0x80440010 if `channel` is not below 4; 0x80440011 if
  `samples − 64` is above 0xFF80 (unsigned, so `samples` must be 64 to
  0xFFC0) or `samples` is not a multiple of 64; otherwise the result of
  setting the block length of `outChannels[channel]`.
- **Quirks:** channel 3 passes the check **[quirk Q-2500]**.

### AudioOut_Output (channel, left, right, buffer) -> result

Original: func_089BDD90

- **Inputs:** `channel` u32; `left`, `right` u32 volumes 0–0x8000;
  `buffer` pointer to one block of 16-bit stereo, or none.
- **Output:** s32: 0x80440010 if `channel` is not below 4; 0x8044000A if
  `left` or `right` is above 0x8000 (unsigned); otherwise the result of
  the blocking output on `outChannels[channel]`.
- **Quirks:** Q-2500.

### Wave_Start (priority) -> result

Original: func_089BDDF8

- **Description:** starts the mixer thread so the wave players are heard.
  The sound system calls it with 0x10 when the game is paused.
- **Inputs:** `priority` u32 thread priority.
- **Output:** s32: 0x80440003 if `waveState` is not 1; 0x80440012 if
  `priority − 8` is not below 0x70 (unsigned, so 8–0x77 is accepted);
  otherwise what `Wave_CreateThread(priority)` returns.

### Wave_Stop () -> result

Original: func_089BDE48

- **Description:** stops every player and ends the mixer thread.
- **Output:** s32: 0x80440004 if `waveState` is not 3, else 0.
- **Behaviour:** **[exact]**:
  1. If `waveState` is not 3, return 0x80440004.
  2. `WavePlayer_Stop` on players 0 to 7.
  3. Set `waveStopRequest` to 1; wait until the mixer thread has ended;
     delete it; set `waveStopRequest` to 0; set `waveState` to 1. Return 0.

### Wave_Shutdown () -> result

Original: func_089BDEE4

- **Output:** s32: 0x80440002 if `waveState` is not 1, else 0.
- **Behaviour:**
  1. If `waveState` is not 1, return 0x80440002 **[quirk Q-2501]**.
  2. Release the wave channel, then `outChannels[0]`, `[1]`, `[2]`.
  3. Set `scratchPtr` to none, `waveState` to 0, `blockBufferPtr` to
     none. Return 0.

### AudioOut_SetFormat (channel, format) -> result

Original: func_089BDF68

- **Output:** s32: 0x80440010 if `channel` is not below 4, otherwise the
  result of changing `outChannels[channel]`'s format (0 = stereo, as the
  game passes). Q-2500 applies.

### AudioOut_GetRestLength (channel) -> frames

Original: func_089BDFA4

- **Output:** s32: 0x80440010 if `channel` is not below 4, otherwise the
  number of frames still queued on `outChannels[channel]`. Q-2500 applies.

### Wave_CreateThread (priority) -> result

Original: func_089BDFE0

- **Output:** s32: 0 or 0x80440003.
- **Behaviour:** **[exact]**:
  1. Set `waveStopRequest` to 0.
  2. Create a thread named `SceWaveMain` running `Wave_Thread`, with the
     given priority, a 4 KB stack and no options; store its id (even if
     negative) in `threadArgs`. If the id is negative, return 0x80440003.
  3. Store `priority` in `threadArgs`. Start the thread, handing it a copy
     of the 12 bytes of `threadArgs`. If starting does not return 0, return
     0x80440003.
  4. Sleep 10 000 µs. Set `waveState` to 3. Return 0.

### Wave_Thread (argumentSize, arguments) -> 0

Original: func_089BE084

- **Description:** the mixer thread: fills the two output buffers in turn
  and plays them on the wave channel.
- **Inputs:** `arguments`: the copy of `threadArgs` (the wave channel at
  offset 4).
- **Behaviour:** **[exact]**:
  1. Start with buffer index `b` = 0.
  2. While `waveStopRequest` is 0 (checked before every pass):
     1. `Wave_MixSegment(outputBuffers[b] + 0)`. If it returns 0 (no player
        playing), sleep 10 000 µs and start the next pass (same `b`,
        nothing output).
     2. Otherwise `Wave_MixSegment` on the 15 following segments of buffer
        `b` (byte offsets 0x70, 0xE0, … 0x690), whatever they return.
     3. Output buffer `b` on the wave channel at volume 0x8000 left and
        right (blocking). Set `b` to `(b + 1) mod 2`.
  3. Output nothing (volume 0, no buffer) on the wave channel, which
     waits for the queued audio to drain, then end the thread with status
     0.

### Wave_MixSegment (segment) -> activeCount

Original: func_089BE1A0

- **Description:** produces one segment (28 stereo frames, 0x70 bytes) by
  mixing every playing wave player.
- **Inputs:** `segment`: pointer to 0x70 bytes.
- **Output:** s32, the number of players that were playing.
- **Behaviour:** **[exact]**:
  1. Fill the segment with zero bytes. `count` = 0.
  2. For each player `i` from 0 to 7 whose `playing` is non-zero: add 1 to
     `count`, then, with `f` = its flags:
     1. If `f` has 0x400 (callback player): if `callback` is none, go to
        step 2.4. Otherwise fill `scratch` with zero bytes, then:
        - with flag 0x100 (PCM): `r = callback(i, scratch, 0x70,
          callbackArg)`; if `r` is non-zero set `playing` to 0;
        - without: `r = callback(i, blockBuffer, 16, callbackArg)`; if `r`
          is non-zero set `playing` to 0; then `Vag_DecodeBlock(scratch,
          blockBuffer, history1, history2)` (result ignored).
     2. Else if `f` has 0x100 (PCM): if `data` is not none,
        `WavePlayer_CopyPcm(i, scratch)`.
     3. Else (ADPCM): if `data` is not none, `WavePlayer_DecodeNext(i,
        scratch)`.
     4. `WavePlayer_MixInto(i, segment, scratch)`.
  3. Return `count`.
- **Quirks:** a player whose data is none mixes whatever is left in
  `scratch` from the previous player **[quirk Q-2504]**.

### Vag_DecodeBlock (output, block, history1, history2) -> blockFlags

Original: func_089BE388

- **Description:** decodes one 16-byte VAG ADPCM block into 28 mono
  16-bit samples.
- **Inputs:** `output`: room for 28 s16; `block`: 16 bytes; `history1`,
  `history2`: pointers to s32 (last and second-to-last sample).
- **Output:** s32, the block's flag byte (byte 1).
- **Behaviour:** **[exact]**:
  1. `p` = byte 0 shifted right by 4 (0–15), `s` = byte 0 and 15. `f0` =
     table[`p`], `f1` = table[`p` + 5] (signed bytes, see the table in
     Data). `flag` = byte 1.
  2. If `flag` is 7, return 7: nothing is written and the histories are
     unchanged.
  3. `h1` = `*history1`, `h2` = `*history2`. For each byte `k` from 2 to
     15, first its low half then its high half, as signed 4-bit values `n`:
     1. The scaled nibble: for the low half `n × 2^(18 − s)`; for the high
        half `n × 2^(18 − s)` when `s` ≤ 14, and **0 when `s` is 15**
        (the shift count wraps) **[quirk Q-2503]**.
     2. `x = (scaled + (h1 × f0 + h2 × f1)) >> 6` (32-bit wrap-around
        products and sums, arithmetic shift right, so rounding down).
     3. Clamp `x` to −32768…32767, write it as the next output sample;
        `h2` = `h1`, `h1` = `x`.
  4. Store `h1` (the last sample) into `*history1` and `h2` into
     `*history2`. Return `flag`.
- **Quirks:** predictors 5–15 use the bytes after the coefficient table,
  and shifts 13–15 are used as they are (no clamping) **[quirk Q-2503]**.

### WavePlayer_DecodeNext (player, output) -> nothing

Original: func_089BE4CC

- **Description:** decodes the next ADPCM block of a player into
  `output` (the scratch buffer), handling the end of data and loop marks.
- **Inputs:** `player` s32; `output`: 0x70 bytes.
- **Reads / changes:** the player's `offset`, `loopStart`, `loopEndSeen`,
  `playing`, histories; `blockBuffer`.
- **Behaviour:** **[exact]**: first fill all 0x70 bytes of `output` with
  zero. Let `mode` be the low byte of the flags. All comparisons are
  signed.
  1. **Mode 1 (loop):** if `size` < 16, return. If `size` < `offset` + 16,
     set `offset` to `loopStart` and copy the 16 bytes at `data +
     loopStart` into `blockBuffer`; otherwise copy the 16 bytes at `data +
     offset`. Then go to step 4.
  2. **Mode 2 (once):** if `size` < 16, return. If `size` < `offset` + 16:
     set `playing` to 0 and `offset` to 0, return. Otherwise copy the 16
     bytes at `data + offset` and go to step 4.
  3. **Mode 0:** if `size` < `offset` + 16: `playing` = 0, `offset` = 0,
     return. Otherwise copy the 16 bytes at `data + offset`, add 16 to
     `offset`, call `Vag_DecodeBlock(output, blockBuffer, history1,
     history2)`, ignore its result and return. **Other modes:** return.
  4. `r = Vag_DecodeBlock(output, blockBuffer, history1, history2)`:
     - `r` = 3 (loop end): `loopEndSeen` = `offset`, then `offset` =
       `loopStart`.
     - `r` = 6 (loop start): `loopStart` = `offset`, then `offset` +=
       16.
     - anything else (including 7, which leaves the output silent):
       `offset` += 16.
- **Quirks:** "once" players still obey loop-end blocks (flag 3) and loop
  for ever on data that has them **[quirk Q-2505]**.

### WavePlayer_CopyPcm (player, output) -> nothing

Original: func_089BE778

- **Description:** copies the next 28 frames of a PCM player into
  `output`, wrapping or stopping at the end of the data.
- **Inputs:** `player` s32; `output`: 0x70 bytes.
- **Behaviour:** **[exact]**: `N` = 0x70 if the flags have 0x200
  (stereo) else 0x38. Comparisons of sizes and offsets are signed; copy
  counts are unsigned (a count of 0 copies nothing).
  1. **Not looping (flags bit 0 clear):**
     - If `size` < `offset` + `N`: fill all 0x70 bytes of `output` with
       zero, copy `size − offset` bytes from `data + offset` to the start
       of `output`, set `playing` = 0 and `offset` = 0.
     - Otherwise copy `N` bytes from `data + offset`; `offset` += `N`.
  2. **Looping, `size` < `N`:** copy `size − offset` bytes from `data +
     offset` to the start of `output`; set `offset` = 0; `filled` = that
     count; `left` = `N − filled`. While `size` < `left`: copy `size` bytes
     from `data` to `output + filled`, `left` −= `size`, `filled` +=
     `size`. Then copy `left` bytes from `data` to `output + filled` and
     set `offset` = `left` **[quirk Q-2506]**.
  3. **Looping, `size` ≥ `N`:** if `offset + N` < `size`: copy `N` bytes
     from `data + offset`, `offset` += `N`. Otherwise `first` = `size −
     offset`: copy `first` bytes from `data + offset`, set `offset` = 0,
     copy `N − first` bytes from `data` to `output + first`, and set
     `offset` = `N − first`.
  The looping cases do not clear `output` first; with `N` = 0x38 its
  second half keeps older content (unused by the mixer).

### WavePlayer_MixInto (player, segment, source) -> nothing

Original: func_089BECE8

- **Description:** adds a player's 28 decoded frames to the segment at its
  volumes, running its fade.
- **Inputs:** `player` s32; `segment`: 28 stereo s16 frames; `source`:
  the scratch buffer.
- **Reads / changes:** the player's fade fields and flags, and, when a
  fade ends, the fields taken from its pending copy.
- **Behaviour:** **[exact]**, for each frame `k` from 0 to 27:
  1. **Fade.** If the flags (read now) have 0x100000:
     1. `fade = ((fadeLength − fadeCounter) × 127) / fadeLength`, signed
        division truncating toward zero (`fadeLength` 0 is a division by
        zero trap in the original; it is always 112). If negative, 0. Store
        it in `fade`.
     2. Add 1 to `fadeCounter`. If the new value is not below `fadeLength`:
        clear flag 0x100000, set `fadeCounter` to 0, and if the flags have
        0x10000, clear it and copy from the pending copy `playing`,
        `offset`, `volumeLeft`, `volumeRight`, both histories, 0x28 and
        0x2C; else if 0x20000, clear it and copy `playing`, `offset`, the
        histories, 0x28, 0x2C; else if 0x40000, clear it and copy `playing`.
     Without 0x100000, set `fade` to 127. (A fade over 112 frames goes
     127, 125, … 1, and the new values apply from the next frame.)
  2. **Gains.** `gainLeft = (volumeLeft × fade) / 127` and `gainRight =
     (volumeRight × fade) / 127`, both truncating toward zero, using the
     fields as they are now.
  3. **Source.** If the flags (read again) have both 0x100 and 0x200,
     `srcLeft` and `srcRight` are the s16 pair of frame `k` of `source`
     (bytes 4k and 4k + 2). Otherwise both are the s16 sample `k` of
     `source` (byte 2k).
  4. `addLeft = (gainLeft × srcLeft) / 4096` and `addRight = (gainRight ×
     srcRight) / 4096`, truncating toward zero.
  5. Frame `k` of the segment: left = clamp(left + `addLeft`), right =
     clamp(right + `addRight`), to −32768…32767.

### VBlank_SetHandler (slot, handler, argument) -> result

Original: func_089BF010

- **Description:** installs or removes a function called at every
  vertical blank.
- **Inputs:** `slot` s32 (the game uses 0); `handler` function or none;
  `argument` value passed to it.
- **Output:** s32: the platform's result (negative on failure).
- **Behaviour:**
  1. If `handler` is not none: register it with `argument` for the
     vertical-blank interrupt in `slot`. If that result is negative, return
     it; otherwise enable the vertical-blank interrupt for `slot` and
     return that result.
  2. If `handler` is none: release the handler in `slot` and return the
     result.
  On PC: keep a per-slot callback that the frame presenter calls once per
  displayed frame; return 0.

### Rt_OperatorDelete (pointer) -> nothing

Original: func_089BF078

- **Description:** C++ `operator delete`.
- **Behaviour:** push a kind-2 entry with no allowed types ("throws
  nothing") on the exception-handling stack; if `pointer` is not none,
  `Lib_Free?(pointer)`; pop the entry (restore `ehTop`).

### Rt_AbortMessage (code) -> text

Original: func_089BF0C8

- **Output:** pointer to text, by `code` (s32):

| Code | Text |
|------|------|
| 1 | newline followed by `C++ runtime abort` |
| 2 | `terminate() called by the exception handling mechanism` |
| 3 | `returned from a user-defined terminate() routine` |
| 4 | `internal error: static object marked for destruction more than once` |
| 5 | `main() called more than once` |
| 6 | `a pure virtual function was called` |
| 7 | `invalid dynamic cast` |
| 8 | `invalid typeid operation` |
| 9 | `freeing array not allocated by an array new operation` |
| other | none (null) **[quirk Q-2507]** |

### Rt_PrintAbort (code) -> nothing

Original: func_089BF160

- **Behaviour:** take the standard-error stream (library state record
  offset 0x0C; [files.md](files.md)), then `Rt_AbortMessage(1)`, then
  `Rt_AbortMessage(code)`, and print with `Lib_FPrintf?(stream, "%s:
  %s\n", first, second)`. Output: a newline, `C++ runtime abort: `, the
  message, a newline.

### Rt_AbortWithMessage (code) -> never returns

Original: func_089BF1CC

- **Behaviour:** `Rt_PrintAbort(code)`, then `Lib_Abort?()` (ends the
  program; see `Platform_Exit` in [states.md](states.md)).

### Rt_PureVirtual () -> never returns

Original: func_089BF1F0

- **Description:** placed in the method tables of classes for methods
  that have no body; calling one ends the program.
- **Behaviour:** `Lib_Abort?()` (no message is printed).

### Lib_BZero (destination, count) -> destination

Original: func_089BF20C

- **Behaviour:** return `Lib_MemSet(destination, 0, count)`
  ([files.md](files.md)).

### Rt_OperatorNew (size) -> pointer

Original: func_089BF22C

- **Description:** C++ `operator new`.
- **Inputs:** `size` u32.
- **Output:** pointer, never none (failure throws).
- **Behaviour:** **[exact]**:
  1. Push a kind-2 entry allowing only `std::bad_alloc`.
  2. If `size` is 0, use 1.
  3. Repeat: `p = Lib_Malloc?(size)`; if `p` is not none, pop the entry
     and return `p`. Otherwise call `newHandler`, or `Rt_ThrowBadAlloc` if
     it is none, and try again.

### Rt_ThrowBadAlloc () -> nothing

Original: func_089BF2D8

- **Description:** the default `new` handler: throws `std::bad_alloc`.
- **Behaviour:** **[exact]**:
  1. `obj = Eh_AllocException(std::bad_alloc's type descriptor, 4, 0)`.
  2. Push a kind-2 entry with no allowed types, then a kind-1 entry whose
     cleanup table has one record (destroy the object in variable 0) and
     whose variable table holds one slot; save `cleanupState` in it and set
     `cleanupState` to 0xFFFF.
  3. `Exception_Construct?(obj)` (the `std::exception` part). Put `obj` in
     the variable slot and set `cleanupState` to 0. Set `obj`'s method
     table (offset 0) to `std::bad_alloc`'s.
  4. Restore `cleanupState` from the kind-1 entry and set `ehTop` back to
     what it was before step 2. Call `Eh_Throw()`.

### Rt_RunStaticConstructors () -> nothing

Original: func_089BF3A8

- **Description:** runs the constructors of static objects at start-up,
  in priority order.
- **Reads / changes:** `staticConstructors` (priorities rewritten).
- **Behaviour:** **[exact]**:
  1. Walk the table up to the null function, counting the items `n`. An
     item with priority 0 gets priority 0x10000 (written into the table);
     note whether any item had a non-zero priority.
  2. If one had: sort the `n` items by priority, ascending, with a bubble
     sort that swaps neighbours only when the later one's priority is
     strictly lower (equal priorities keep their order). Passes cover
     items 0…`n`−1, then 0…`n`−2, and so on.
  3. Call each item's function in table order, up to the null one.
- **Quirks:** Q-2508.

### Sys_EarlyInit () -> nothing

Original: func_089BF4CC

- **Description:** the first call of `Game_Main`
  ([game-loop.md](game-loop.md)).
- **Behaviour:** `Rt_RunStaticConstructors()`.

### Rt_MallocOrTerminate (size) -> pointer

Original: func_089BF4E8

- **Behaviour:** `p = Lib_Malloc?(size)`; if none, `Rt_Terminate?()`.
  Return `p`.

### Rt_Free (pointer) -> nothing

Original: func_089BF524

- **Behaviour:** `Lib_Free?(pointer)`.

### EhArena_ClearBlock (block) -> nothing

Original: func_089BF540

- **Behaviour:** set the block record's four words to 0 and its byte at
  0x10 to 0.

### EhArena_Init () -> nothing

Original: func_089BF558

- **Behaviour:** `EhArena_ClearBlock(firstBlock)`; base = `firstBuffer`,
  capacity = 0x2000, used = 0, malloc flag = 0; `arenaBlock` =
  `firstBlock`.

### EhArena_Carve (size, headerOut) -> address

Original: func_089BF5A8

- **Description:** takes `size` bytes plus a 16-byte header from the
  current block, without checking the room.
- **Behaviour:** **[exact]**: with `b` = `arenaBlock` and `u` = its used
  count: the header is at `base + u`; store its address in `*headerOut`.
  Set used to `u + 16 + size`. Header: previous = `arenaAllocations`,
  address = `base + u + 16`, size = `size`, block-record byte = 0.
  `arenaAllocations` = the header. Return `base + u + 16`.

### EhArena_Grow (size) -> nothing

Original: func_089BF608

- **Behaviour:** **[exact]**:
  1. `capacity` = (`size` with its low 13 bits cleared) + 0x2000; if
     `capacity − size` (unsigned) is below 0x1000, add another 0x2000.
  2. `record = EhArena_Carve(0x20, header)` from the current block; mark
     the header's block-record byte 1.
  3. `memory = Rt_MallocOrTerminate(capacity)`.
  4. Record: previous = `arenaBlock`, base = `memory`, capacity =
     `capacity`, used 0, malloc flag 1. `arenaBlock` = `record`.

### EhArena_Alloc (size) -> address

Original: func_089BF6A0

- **Behaviour:** **[exact]**:
  1. If `arenaBlock` is none, `EhArena_Init()`.
  2. Round `size` up to a multiple of 16.
  3. If `capacity` < `size + used + 0x40` (unsigned) for the current
     block, `EhArena_Grow(size)`.
  4. Return `EhArena_Carve(size, …)`.

### EhArena_PopRaw () -> nothing

Original: func_089BF730

- **Behaviour:** `h` = `arenaAllocations`; `arenaAllocations` = `h`'s
  previous; the current block's used count −= `h.size + 16` (it assumes
  `h` lies in the current block).

### EhArena_Free () -> nothing

Original: func_089BF760

- **Description:** frees the most recent arena allocation, and the block
  it emptied.
- **Behaviour:** `EhArena_PopRaw()`. Then, if the current block's used
  count is 0 and it has a previous block: make the previous block current;
  if the emptied block's malloc flag is set, `Rt_Free(its base)`; and
  `EhArena_PopRaw()` again (the block record itself, which lies in the
  previous block).

### Eh_CleanupRange (functionEntry, from, to) -> nothing

Original: func_089BF7C4

- **Description:** runs a function's cleanup records from state `from`
  until state `to`, destroying the local objects that exist.
- **Inputs:** a kind-1 entry; `from`, `to`: u16 record numbers (0xFFFF =
  none).
- **Behaviour:** **[exact]**: `r` = `from`; while `r` ≠ `to`, with record
  `R` = cleanup table item `r` and `vars` = the entry's variable table:
  1. If `R` has flag 0x02: read the flag variable (`vars` item at the u16
     of `R` + 0x10, then the word it points to); if it is 0, skip to step 6.
     Keep its value as `cond`; otherwise `cond` = 0.
  2. The object: with flag 0x08, `A` = array descriptor `R.var`, `obj` =
     `vars` item `A.variable`; otherwise `obj` = `vars` item `R.var` (and
     `A` = none). With flag 0x01, `obj` = the word at `obj`.
  3. With flag 0x80: store 0 at `obj`; go to step 6.
  4. With flag 0x04: if `obj` is none go to step 6; if `cond` is non-zero
     call `R.function(obj, A.count)`, else `R.function(obj)`.
  5. Otherwise: if `cond` is non-zero, `Rt_ArrayDestroy?(obj, A.size,
     A.count, R.function, 0, 0)`; else `R.function(obj, 0 if flag 0x40
     else 2)`.
  6. `r` = `R.next`.
  (Steps that use `A` with flag 0x08 clear read near address 0 in the
  original; the compiler never produces such records.)

### Eh_MatchCatchList (list, type, typeFlags, extraA, extraB, extraC, adjustedOut, itemOut) -> clause

Original: func_089BF944

- **Description:** finds the first catch-list item that accepts a thrown
  type.
- **Inputs:** `list` catch list; `type` descriptor; `typeFlags` u8;
  `extraA`, `extraB`, `extraC`: the record's extra fields (offsets 0x10,
  0x14, 0x32), passed to the base-class search; `adjustedOut`: where to
  store a converted object address, or none; `itemOut`: where to store the
  matching item.
- **Output:** s32: the 1-based number of the matching item, or 0.
- **Behaviour:** **[exact]**: set `*itemOut` to none. `ptr` = `typeFlags`
  bit 0, `cv` = `typeFlags` and 6. For each item `I` in order (number
  counting from 1):
  1. It matches at once if it has flag 0x10 (catch-all).
  2. Else if its bit 0 equals `ptr` and (its type is `type`, or both
     descriptors' identity values are equal and non-zero): it matches when
     `ptr` is 0, or when every bit of `cv` is in `I`'s flags.
  3. Else, if its bit 0 equals `ptr` and (`ptr` is 0, or `I.flags` and
     `typeFlags` and 6 equals `cv`):
     - it matches if `I`'s type identity is the address of `voidPointerId`
       and `ptr` is 1;
     - otherwise, if `type`'s base list is not none,
       `Rt_DerivedToBase?(adjustedOut, local, type, I.type, extraA,
       extraB)` (where `local` receives a converted address); if that
       returns non-zero it matches, and if `adjustedOut` is not none it
       receives `local`.
  4. On a match: `*itemOut` = `I`, return its number. If `I` has flag 0x20
     (last), return 0.

### Eh_ReleaseException (record) -> nothing

Original: func_089BFB30

- **Behaviour:** **[exact]**: `t` = the record, or its original (0x24)
  if it is a rethrow copy. If the record's released byte is 0: set it to
  1 and subtract 1 from `t`'s reference count. If `t`'s count is then 0
  and its destroyed byte is 0: set destroyed to 1; if `t`'s throw has
  started, it is not a pointer type and it has a destructor, call
  `destructor(t.object, 2)`.

### Eh_PushExceptionEntry () -> nothing

Original: func_089BFBC0

- **Behaviour:** push the newest exception record's own entry (offset
  0x34) on the stack and set its "entry pushed" byte to 1.

### Eh_PopEntry () -> nothing

Original: func_089BFBE8

- **Behaviour:** `ehTop` = `ehTop`'s next.

### Eh_NewExceptionRecord (type, destructor, typeFlags, extraA, extraB, extraC, object, isCopy, original) -> nothing

Original: func_089BFBFC

- **Behaviour:** **[exact]**:
  1. `rec = EhArena_Alloc(0xA4)`; link it at the head of `exceptions`.
  2. Fill: type, destructor, type flags, extras, object, pointer value 0,
     original, reference count 0. If `isCopy`, add 1 to the original's
     reference count, else set the record's own count to 1. Copy byte =
     `isCopy`; released, destroyed, handled, thrown, entry-pushed bytes 0;
     its own entry: next none, kind 3.
  3. Walk the stack from `ehTop`: skip entries of any kind other than 0
     and try blocks that are handling a record; the first idle try block
     (or none) is stored at 0x20.
  4. If `original` is not none and its 0x20 is that same try block,
     `Eh_ReleaseException(rec)`.

### Eh_Rethrow () -> nothing

Original: func_089BFD58

- **Description:** `throw;` inside a handler.
- **Behaviour:** find the first record in `exceptions` whose handled byte
  is 1 and that is not a copy. If none, `Rt_Terminate?()`. Otherwise
  `Eh_NewExceptionRecord` with that record's type, destructor, flags,
  extras and object, `isCopy` 1 and the record as original; then
  `Eh_Throw()`.

### Eh_AllocException (type, size, typeFlags) -> object

Original: func_089BFDE8

- **Behaviour:** `obj = EhArena_Alloc(size)`;
  `Eh_NewExceptionRecord(type, none, typeFlags, 0, 0, 0, obj, 0, none)`;
  return `obj`.

### Eh_EndCatch () -> nothing

Original: func_089BFE58

- **Description:** leaving a catch handler.
- **Behaviour:** `Eh_ReleaseException(newest record)`. Then while the
  newest record exists and its released byte is 1: unlink it, then
  `EhArena_Free()` (the record), and if it was not a copy `EhArena_Free()`
  once more (its object).

### Eh_CurrentExceptionType (typeOut, flagsOut, extraOut) -> nothing

Original: func_089BFED4

- **Behaviour:** from the newest record: `*typeOut` = its type,
  `*flagsOut` (u8) = its type flags, `*extraOut` = its extra at 0x10.

### Eh_ThrowSpecAllows (type, typeFlags, extra) -> allowed

Original: func_089BFF00

- **Output:** s32 1 if the innermost exception specification allows the
  type, else 0.
- **Behaviour:** find the innermost kind-2 entry. Take its list; if the
  list is not none, return 1 if `Eh_MatchCatchList(list, type, typeFlags,
  extra, 0, 0, none, …)` is non-zero, else 0. If the list is none, return
  0.
- **Quirks:** with no kind-2 entry on the stack the original reads the
  word at address 8 as the list **[quirk Q-2509]**.

### Eh_Throw () -> 0

Original: func_089BFF94

- **Description:** throws the newest exception record: finds the handler,
  runs the cleanups on the way, and jumps to the handler.
- **Behaviour:** **[exact]**:
  1. With `rec` the newest record: if its own entry is not pushed,
     `Eh_PushExceptionEntry()`. Set its "thrown" byte. The thrown value
     `v` is the object, or for a pointer type the pointer stored in the
     object; the caught address is `&rec.pointerValue` for a pointer type,
     else the object.
  2. **Search**, from the entry below `ehTop`, `handler` = none:
     - kind 1 and 4: skip.
     - kind 0 handling a record: skip. Kind 0 idle: if its catch list is
       none it counts as a match with clause number 1; otherwise
       `Eh_MatchCatchList(list, type, flags, extras, &v, …)`. On a match,
       if `handler` is none set it to this entry and keep the clause
       number; if the entry has a catch list, stop the search.
     - kind 2 (only while `handler` is none): if the list is none or does
       not match, `handler` = this entry; stop.
     - kind 3 (while `handler` is none): another exception is being
       thrown: set `ehTop` to this entry, mark `rec` handled,
       `Eh_PopEntry()`, `Rt_Terminate?()`.
     - kinds 2 and 3 once `handler` is set: skip.
  3. **Cleanup**, from the entry below `ehTop` down to (not including)
     `handler` (to the end if none): kind 1 →
     `Eh_CleanupRange(entry, cleanupState, 0xFFFF)` then `cleanupState` =
     the entry's saved state; kind 4 → `Eh_ArrayCleanup(entry)`; kind 0
     handling a record → `Eh_ReleaseException(that record)`.
  4. If `handler` is none: mark `rec` handled, `Eh_PopEntry()`,
     `Rt_Terminate?()`.
  5. If `handler` is a try block whose saved state differs from
     `cleanupState`: find the first kind-1 entry below it,
     `Eh_CleanupRange(that, cleanupState, saved state)`, `cleanupState` =
     saved state.
  6. Link `rec`'s own entry directly to `handler`; mark `rec` handled.
  7. Try block: `caughtClause` = the clause number; for a pointer type
     store `v` in `rec.pointerValue` and set `caughtObject` to its address,
     else `caughtObject` = `v` (possibly converted to a base class); set the
     try block's handled record to `rec`; jump to its jump buffer with
     value 1.
  8. Exception specification: `ehTop` = `ehTop`'s next;
     `Rt_Unexpected?()`.
  9. Return 0.

### TypeInfo_Destroy (object, flags) -> nothing

Original: func_089C031C

- **Description:** the destructor of `std::type_info`.
- **Behaviour:** if `object` is not none: store `std::type_info`'s method
  table at offset 4 of the object; if `flags` bit 0 is set,
  `Rt_OperatorDelete(object)`.

### Eh_PushArrayEntry (entry, record, constructing) -> nothing

Original: func_089C0350

- **Behaviour:** push `entry` as kind 4 pointing at `record`; set every
  field of the record to 0 except the phase flag (0x10) = `constructing`.

### Rt_ArrayFreeBlock (array, bytes, deallocate, takesSize) -> nothing

Original: func_089C0394

- **Behaviour:** `block` = `array − arrayHeaderSize`. If `deallocate` is
  none, `Rt_OperatorDeleteArray?(block)`. Else if `takesSize` is non-zero,
  `deallocate(block, arrayHeaderSize + bytes)`; else `deallocate(block)`.

### Rt_ArrayConstruct (array, count, size, source, constructor, destructor, allocate, deallocate, takesSize, writeHeader) -> array

Original: func_089C0400

- **Description:** the runtime's general array construction (`new T[n]`
  and in-place array construction).
- **Output:** pointer: the array, or none if the allocation failed.
- **Behaviour:** **[exact]**:
  1. `ownArray` = (`array` is none). `guard` = `destructor` is not none or
     `ownArray`.
  2. If `array` is none or `writeHeader` is non-zero: `bytes` = `count ×
     size` (32-bit). If `array` is none: `total = arrayHeaderSize + bytes`;
     `p = allocate(total)` or `Rt_OperatorNewArray?(total)` when
     `allocate` is none; if `p` is none return none; `array` = `p +
     arrayHeaderSize`. Write the header just before `array`: at −16 the
     byte count `bytes`, at −12 the bitwise complement of `count`.
  3. If `guard`: push a kind-4 entry (constructing) whose record holds the
     array, count, size, `ownArray`, destructor, deallocate and
     `takesSize`.
  4. If `constructor` is not none, for `i` from 0 while `i` < `count`
     (signed): element `array + i × size`; call `constructor(element)` if
     `source` is none, else `constructor(element, source)` and advance
     `source` by `size`. If `destructor` is not none, add 1 to the
     record's done count.
  5. If `guard`, pop the entry. Return `array`.

### Rt_ArrayNew (count, size, constructor, destructor, allocate, deallocate, takesSize) -> array

Original: func_089C05E8

- **Behaviour:** `Rt_ArrayConstruct(none, count, size, none,
  constructor, destructor, allocate, deallocate, takesSize, 0)`.

### Lib_ConstructArray (array, count, size, constructor) -> array

Original: func_089C0630

- **Behaviour:** `Rt_ArrayConstruct(array, count, size, none,
  constructor, none, none, none, 0, 0)`: constructs each element in place,
  no header, no exception entry.

### Eh_ArrayCleanup (entry) -> nothing

Original: func_089C0668

- **Description:** cleanup of a kind-4 entry while unwinding.
- **Behaviour:** **[exact]**, with record `R`:
  1. If constructing: `n` = done count, starting at element `n − 1`.
     Destroying: `n` = `count − done`, starting at element `n − 1` as
     well.
  2. If `R.destructor` is not none: for `j` from 0 while `j` < `n`
     (unsigned), call `destructor(element, 2)` from the start element
     downward.
  3. If `R` says the runtime allocated the array:
     `Rt_ArrayFreeBlock(array, size × n, R.deallocate, R.takesSize)`
     **[quirk Q-2510]**.

## Quirks

- **Q-2500 (`AudioOut_*`).** Channel numbers are checked against 4, but
  only channels 0–2 exist; channel 3 uses the word after the channel
  table, which is the exception arena's first-block "previous" field (0).
  The game only uses 0–2.
- **Q-2501 (`Wave_Shutdown`).** Refused while the mixer thread runs
  (state 3): the channels stay reserved and the error is returned. The game
  never shuts down while paused.
- **Q-2502 (`WavePlayer_Play`).** Calling it on a playing player does not
  just change the volume: after a 112-frame fade-out the player restarts
  from offset 0 at the new volumes. The fade only goes down, then the new
  sound starts at full fade. Volumes of 128 and over are rejected, so the
  player stays loaded but silent.
- **Q-2503 (`Vag_DecodeBlock`).** Predictor values 5–15 read coefficients
  past the 5-entry table (values in Data); shift values 13–15 are used
  unclamped, and with shift 15 every high-half sample contributes 0.
- **Q-2504 (`Wave_MixSegment`).** A playing player with no data (or a
  callback player with no callback) mixes the stale scratch buffer left by
  the previous player in the same segment.
- **Q-2505 (`WavePlayer_DecodeNext`).** Modes 1 and 2 both obey loop-end
  and loop-start blocks; mode 2 only differs at the end of the data
  (stop instead of wrap). An end block (flag 7) is played as 28 frames of
  silence and the player continues.
- **Q-2506 (`WavePlayer_CopyPcm`).** A looping PCM sound shorter than one
  chunk is repeated within the chunk; with size 0 the repeat loop never
  ends (the original hangs the mixer thread).
- **Q-2507 (`Rt_AbortMessage`).** Codes outside 1–9 give a null text.
- **Q-2508 (`Rt_RunStaticConstructors`).** Priority 0 is rewritten to
  0x10000 in the table itself; sorting happens only when some item had a
  non-zero priority. In the shipped table all are 0, so the constructors
  run in table order.
- **Q-2509 (`Eh_ThrowSpecAllows`).** With no exception specification on
  the stack the original reads address 8.
- **Q-2510 (`Eh_ArrayCleanup`).** The byte count passed to a size-taking
  deallocator is `size ×` the number of elements destroyed in this
  cleanup, not the array's full size.

## Open questions

- Outside this page, provisional names: `Sas_Init` (voice library
  start-up with a block length, 32 voices, 44 100 Hz), `Lib_Malloc?`,
  `Lib_Free?` (C library `malloc` / `free` on the library state),
  `Lib_FPrintf?`, `Lib_Abort?` (calls `Platform_Exit(1)` for ever),
  `Rt_Terminate?`, `Rt_Unexpected?`, `Rt_ArrayDestroy?`,
  `Rt_DerivedToBase?`, `Exception_Construct?`, `Rt_OperatorNewArray?`,
  `Rt_OperatorDeleteArray?`, `Lib_LongJmp?`.
- `Sound_Play` ([anim-audio.md](anim-audio.md)) computes wave volumes as
  127 × sound volume × channel volume / 4096; a sound or group volume above
  1.0 gives a value over 127, which `WavePlayer_Play` rejects (the sound is
  then silent while paused). To check on the running game.
- The sound data handed to `WavePlayer_Load` while paused: whether any
  shipped sample contains loop-end blocks (it would loop for ever with mode
  2, Q-2505) was not checked.
- `TypeInfo_Destroy` stores the method table at offset 4 while
  `std::bad_alloc` objects keep theirs at offset 0; the layout of the
  type descriptor objects was not worked out further (never destroyed in
  practice).

## Derived from

The functions named on each entry; the coefficient table and the bytes
after it, the abort message strings and their jump table, the static
constructor table, the `std::bad_alloc` and `std::type_info` method tables
and type descriptors, the exception specification lists used by `operator
new`, and the callers in the sound system and start-up code.
