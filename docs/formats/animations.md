# Animation packs (`.anp`)

Keyframed skeletal (and object) animations. One file holds many animations;
each animation has one track per bone; each key stores a full local
rotation + translation plus its time, packed as eight 16-bit custom floats.

- Location: `PSP_GAME/USRDIR/Data/Characters/*.anp` (27 files) and
  `PSP_GAME/USRDIR/Data/Vehicles/Animation/*.anp` (10 files, 1 track each;
  same container, not exported by the tools).
- Reader: `tools/char2gltf.py` (`read_anp`, `f16`, `export`, `export_all`).
- Output: `out/characters/<Name>.glb` (character + own packs),
  `out/animations/Male1_*.glb` (shared sets on the Police_Trooper body).

Endianness: little-endian. Offsets are absolute file offsets.

## Layout

```
0x00   header (16 bytes)
0x10   animation table: A x 32 bytes
...    per animation: track table (ntracks x 16 bytes)
...    key data (16 bytes per key)
```

In every file checked the first track table starts right after the
animation table (`0x10 + 32*A`).

### Header

| Off  | Size | Type | Meaning |
|------|------|------|---------|
| 0x00 | 4    | u8[4] | magic `F0 F0 F0 F0` |
| 0x04 | 4    | u32  | animation count A |
| 0x08 | 8    |      | usually 0; `CD`-filled in Male1_Extra/Helicopter/Platform; `01000000 CCCCCCCC` in Vehicles/Jeep.anp (unknown) |

### Animation entry (32 bytes, at 0x10 + 32*i)

| Off  | Type | Meaning |
|------|------|---------|
| 0x00 | u32  | file offset of the track table |
| 0x04 | u32  | track count |
| 0x08 | u32  | an offset; equal to +0x00 in most entries, but 0..192 bytes (multiples of 16) lower in some (mostly Male1_*). Unused by the tool, meaning unknown |
| 0x0C | u32  | 0 in most entries; 1 or 2 in some (unknown) |
| 0x10 | f32  | length in frames (0.0 for single-key poses) |
| 0x14 | u32  | `0xCCCCCCCC`, or a value like `0x0012D5A8`, or 0 (see notes) |
| 0x18 | u32  | 0 (or `0xCDCDCDCD`) |
| 0x1C | u32  | 0 (or `0xCDCDCDCD`) |

The tool reads only +0x00, +0x04 and +0x10.

### Track entry (16 bytes, at track_table + 16*t)

| Off | Type | Meaning |
|-----|------|---------|
| 0   | u32  | file offset of the first key |
| 4   | u32  | key count |
| 8   | 8    | padding, usually 0 (see unknowns) |

### Key (16 bytes, at key_offset + 16*k)

Eight u16 values in the custom float format below:

| Index | Byte off | Meaning |
|-------|----------|---------|
| 0-3   | 0..7     | rotation quaternion x, y, z, w (local, bone relative to parent; same convention as glTF) |
| 4-6   | 8..13    | translation x, y, z (local, skeleton units) |
| 7     | 14..15   | key time in frames |

Keys of a track are in time order. In character packs the first key has time
0 and the last key time equals the animation length in almost all tracks
(e.g. 702/702 tracks of Killer66_Boss, 2121/2646 of Male1_OnFoot). Quaternions
decode to unit length (|q| within 0.02) for nearly all keys: across the
character packs only Killer66_Boss (52 of 1727 keys) and a few single keys in
Male1_* sets deviate, apart from the two files listed under unknowns.

## 16-bit float format

```
bit 15      sign
bits 14..9  exponent e (6 bits, bias 31)
bits 8..0   mantissa m (9 bits)

value = 0                                   if the whole 16-bit value is 0x0000
value = (-1)^sign * (1 + m/512) * 2^(e-31)  otherwise (also when e == 0)
```

The game itself treats only 0x0000 as zero: any other value with e == 0
(for example 0x8000) decodes to ±(1 + m/512) × 2^−31, a tiny non-zero
number (spec: [anim-audio.md](../specs/anim-audio.md), quirk Q-700).
`char2gltf.f16` below returns 0 for every e == 0, which only differs by
such tiny values.

Python (from `char2gltf.f16`):

```python
def f16(u):
    e = (u >> 9) & 0x3F
    if e == 0:
        return 0.0
    return (-1.0 if u & 0x8000 else 1.0) * (1 + (u & 0x1FF) / 512.0) * 2.0 ** (e - 31)
```

No denormals, infinities or NaNs. Range ±2^-30 .. ±(2 - 2^-9)·2^32.
Examples: `0x3E00` = 1.0; `0x4F84` = 450.0 (e = 39, m = 0x184).
Precision: 10 significant bits, so frame times >= 512 can only be stored in
steps of 2 frames (>= 1024: steps of 4).

## Tracks -> bones

- Track `t` drives bone `t` (bone order of the `.chpsp` skeleton).
- Track count == bone count: plain skeletal animation (21 for humans, 26 for
  Killer66_Boss/Yakuza_Boss).
- Track count > bone count (Male1_Jump: 22, Male1_Platform: 23,
  Male1_SportsCar: 24 and 27): extra tracks animate additional objects (props);
  char2gltf creates nodes `track21`, `track22`, ... for them. What they attach
  to is unknown.
- Track count < bone count (Male1_SUV: some with 9 tracks, Male1_Extra and
  Convicts_Boss_Ball: 1 track): treated as object animation, nodes
  `object_track0`, ... not bound to the body.

Each key gives the full local transform of the bone (rotation + translation);
there is no scale channel. The tool exports both rotation and translation per
track with LINEAR interpolation, dropping keys whose time is not strictly
greater than the previous key's (glTF requirement).

## Timing

Key times and lengths are in frames. The playback rate is not stored in the
file; char2gltf assumes 30 frames per second (`FPS = 30.0`). Unverified
against the game code.

## Which pack belongs to which character

Rule used by `export_all`: `<Name>.anp` belongs to `<Name>.chpsp` if that file
exists; otherwise this mapping is applied:

| .anp | .chpsp | Note |
|------|--------|------|
| Vixens_Boss | Vixen_Boss | |
| Vixens_Lieutenant | Vixen_Lieutenant | |
| Killer66_Boss | Yakuza_Boss | Killer66 = Yakuza gang; 26 tracks = 26 bones (verified) |
| Killer66_Lieutenant | Yakuza_Lieutenant | |
| Convicts_Boss_Ball | Convicts_Boss | 1-track object animation |

Packs with a direct match: Convicts_Boss, Convicts_Lieutenant, Mafia_Boss,
Mafia_Lieutenant, Military_Boss, Military_Lieutenant.

### Shared `Male1_*` sets

All other packs are shared human sets for the 21-bone skeleton. The tool
previews them on `Police_Trooper.chpsp`; which characters use which set in
game is not determined by the tools.

| File | Animations | Track counts |
|------|-----------:|--------------|
| Male1_Bike | 70 | 21 |
| Male1_Bus | 52 | 21 |
| Male1_ConvictsBossBus | 8 | 21 |
| Male1_Extra | 2 | 1 |
| Male1_Freeway05 | 6 | 21 |
| Male1_Helicopter | 11 | 21 |
| Male1_Jeep | 155 | 21 |
| Male1_Jump | 40 | 21, 22 |
| Male1_Limo | 127 | 21 |
| Male1_OnFoot | 126 | 21 |
| Male1_Platform | 36 | 21, 23 |
| Male1_SaloonCar | 247 | 21 |
| Male1_SportsCar | 210 | 21, 24, 27 |
| Male1_SUV | 211 | 9, 21 |
| Male1_Truck | 146 | 21 |
| Male1_Weapons | 15 | 21 |

Animation names are not stored; the tool names them `<pack>_<index:03d>`.

## Worked example (Killer66_Boss.anp, verified)

```
0x00  F0F0F0F0 1B000000 00000000 00000000      27 animations
0x10  70030000 1A000000 70030000 00000000      anim 0: tracks at 0x370, 26 tracks
      00000343 CCCCCCCC 00000000 00000000      length 131.0
0x370 10050000 02000000 00000000 00000000      track 0: keys at 0x510, 2 keys
0x510 0000 0000 0000 003E 0000 0000 0000 0000  q=(0,0,0,1) t=(0,0,0) time 0
```

The second key of track 0 decodes to the identity rotation at time 131.0
(= the length).

## Unknown / not understood

- Header bytes 0x08..0x0F.
- Animation entry +0x08 (second offset, sometimes lower than +0x00), +0x0C
  (0/1/2), +0x14 (`0xCCCCCCCC` or values like `0x0012D5A8`, which look like
  stale pointers; not always `0xCCCCCCCC`).
  The `CC`/`CD` fills look like uninitialised exporter memory (speculation).
- (Solved) Track entry +0x08 is the key format: 1 in Convicts_Boss_Ball.anp
  and Vehicles/YakuzaBossTruck.anp, 0 everywhere else. Format 1 keys are 32
  bytes: the same 8 values (quaternion x, y, z, w, translation x, y, z, time)
  as plain f32. Verified on all 23 such tracks: unit quaternions, increasing
  times, last key time = animation length. char2gltf reads both formats.
- Frame rate (30 fps is an assumption), interpolation mode (LINEAR is an
  assumption), looping flags, events/sounds, blending.
- How extra tracks (props) and the attachment bone 20 are bound at runtime.
- Which characters use which `Male1_*` set, and how female characters are
  animated.
- Vehicle `.anp` files (1 track): what object/node they drive.
