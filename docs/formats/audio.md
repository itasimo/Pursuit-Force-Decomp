# Audio formats

Reader: `tools/audio2wav.py` (all formats below -> WAV with RIFF `smpl` loop
chunk, plus `manifest.json`). Output: `out/audio/USRDIR/...`.

| Format | Location (under `PSP_GAME/USRDIR`) | Content |
|--------|------------------------------------|---------|
| `.VIB` + `.VDB` | `Data/Sounds/gameaudio.*`, `Data/Sounds/Speech/*_US.*` (35 pairs) | sound banks: SFX, speech |
| `.eva` + `.vbf` | `Data/Sounds/Vehicles/*` (11 pairs) | vehicle engine loops |
| `.VAG` | `Data/Sounds/FrontEnd/`, `Data/Sounds/Menu/` (11) | single menu sounds |
| `.at3` | `Music/*.at3` (44), `PSP_GAME/SND0.AT3` | music, mission briefings |
| `.pmf` audio | `MOVIES/*.pmf` | cutscene soundtrack, see [movies.md](movies.md) |

Custom formats (`.VIB`, `.eva`) are little-endian; `.VAG` headers are
big-endian (Sony standard).

## PS-ADPCM (standard, summary)

All sample data in `.VDB`, `.vbf` and `.VAG` is Sony PS-ADPCM (SPU ADPCM, as
in PS1/PS2 VAG). Mono, 16-byte frames of 28 samples:

| Byte | Meaning |
|------|---------|
| 0    | low nibble: shift, high nibble: predictor (0-4) |
| 1    | flags |
| 2-15 | 28 signed 4-bit samples, low nibble first |

Predictor coefficients (/64): (0,0), (60,0), (115,-52), (98,-55), (122,-60).
The tool uses truncating division to match ffmpeg's `adpcm_psx` bit-exactly.
References: ffmpeg `libavcodec/adpcm.c` (`adpcm_psx`), vgmstream.

Flag values seen in this game (per tool docstring):
0 normal, 1 end (one more tail frame follows), 7 silent end frame,
6 loop start, 2 inside loop, 3 loop end (jump back to loop start).

Tool conventions (verified by the tool author against the uncompressed
`Data/Sounds/*/*.wav` files the game ships next to its `.VAG` files: same
length, 37-62 dB SNR):

- A leading all-zero 16-byte frame (added by Sony's encoder) is dropped.
- All frames within the stated size are decoded, including the frame after
  the end-flag frame.
- Loop = first frame with flag 6 (start sample) to the end of the first
  subsequent frame with flag 3 (end sample inclusive). Flag 6 without a flag 3
  loops to the end. Flag 7 alone is not a loop.

Loop points therefore live **in the ADPCM data**, not in the bank headers.

## `.VIB` (bank index) + `.VDB` (bank data)

`X.VIB` indexes `X.VDB` (same base name, same folder). Some VIBs may have
their VDB only inside `ALL.PAK` (tool warning text); all 35 VIBs in the
extracted folder have their VDB.

### `.VIB`

| Off  | Size | Type | Meaning |
|------|------|------|---------|
| 0x00 | 4    | char[4] | magic `"VIB\0"` |
| 0x04 | 4    | u32  | 1 in all files |
| 0x08 | 4    | u32  | 1 in all files; docstring calls it "category count" (see notes) |
| 0x0C | 4    | u32  | sound count N |
| 0x10 | N*52 |      | sound entries |
| 0x10+52N | 4 | u32 | category count C |
| ...  | C*40 |      | category entries |
| ...  | 40   |      | one more 40-byte record of the category layout (not read by the tool, see notes) |

Sound entry (52 bytes):

| Off | Size | Type | Meaning |
|-----|------|------|---------|
| 0   | 4    | u32  | unknown. gameaudio: 11..17; speech banks: 0 or 1 |
| 4   | 32   | char[32] | name, NUL-terminated, Latin-1 |
| 36  | 4    | u32  | offset of the ADPCM data in the `.VDB` (from VDB start) |
| 40  | 4    | u32  | size in bytes |
| 44  | 4    | u32  | sample rate in Hz (seen: 16000, 22050, 26000, 32000, 44100) |
| 48  | 4    | f32  | volume (seen 0.1 .. 1.0; all 1.0 in speech banks) |

Names are the original source paths with backslashes, e.g. `Menu\UpDown.vag`,
`US\M10\M10_Chief_02_US.VAG`. They are cut to at most 31 characters, so
long names lose (part of) their extension, e.g.
`Weapons\Hand_cannon_Fire_22k.VA`. The tool turns the path into the output
sub-path (`\` -> `/`, extension removed).

Category entry (40 bytes):

| Off | Size | Type | Meaning |
|-----|------|------|---------|
| 0   | 32   | char[32] | name (e.g. `Saloon_Car`, `Sports_Car`, `Helicopter`) |
| 32  | 4    | u32  | unknown ("value"; 0 in gameaudio categories) |
| 36  | 4    | f32  | volume (e.g. 0.55) |

gameaudio.VIB has 16 categories; speech banks have 0.

### `.VDB`

No header. Raw concatenation of PS-ADPCM bodies, addressed only through
the VIB entries. Verified on all 35 banks: entries are contiguous with no
gaps, offsets and sizes are multiples of 16, and the last entry ends exactly
at the end of the VDB. Each body starts with the zero frame described above.

### Worked example (gameaudio.VIB, verified)

```
0x00 56494200 01000000 01000000 6E000000   "VIB\0", 1, 1, 110 sounds
0x10 11000000 "Menu\UpDown.vag"\0...       unknown = 17, name (32 bytes)
     00000000 20200000 44AC0000 0000803F   VDB offset 0, size 8224, 44100 Hz, vol 1.0
```

The category table follows at 0x10 + 110*52 = 0x1668 (count 16), and the
file ends with a 40-byte record `"Environment"`, u32 4, f32 1.0.

## `.eva` (engine index) + `.vbf` (engine data)

One pair per vehicle type (`Boat_Large`, `DirtBike`, `Helicopter`, `Jeep`,
`PoliceBike`, `Pursuit`, `SUV`, `Truck`, `Yakuza`, ...). Each layer is one
looping engine sample.

### `.eva`

| Off  | Size | Type | Meaning |
|------|------|------|---------|
| 0x00 | 4    | u32  | layer count N |
| 0x04 | 4    | u32  | 8 (header size) |
| 0x08 | N*200 |     | layer records |
| ...  |      | f32 pairs | curve data |

Layer record (200 bytes). The tool reads +0x00..+0x10 only; fields from
+0x14 on were checked on real files but are not used by the tool:

| Off  | Type | Meaning |
|------|------|---------|
| 0x00 | i32  | -1 |
| 0x04 | u32  | offset of the ADPCM data in the `.vbf` |
| 0x08 | u32  | size in bytes |
| 0x0C | u32  | sample rate (16000 or 22050 seen) |
| 0x10 | u8   | "loop flag" per docstring; values seen 0, 1 and also 0x2E, 0x61, 0x6B, 0x76, 0x77 |
| 0x11 | u8   | 1 in all records seen |
| 0x12 | u16  | junk (per docstring) |
| 0x14 | u32  | 0 or 1 (unknown) |
| 0x18 | u32  | offset of curve A, relative to file offset 8 |
| 0x1C | u32  | offset of curve B, relative to file offset 8 |
| 0x20 | u32  | number of points in curve A |
| 0x24 | u32  | number of points in curve B |
| 0x28..0xC7 | | unknown (mostly 100 = 0x64 values and zeros) |

Verified on all 49 layers of all 11 files: curve A immediately follows the
records (`8 + offA == 8 + 200*N` for the first layer), B follows A
(`offB = offA + 8*countA`), the next layer's A follows the previous B, and
the last B ends exactly at the end of the file. Each point is 8 bytes, read
as two f32 (x, y); e.g. Boat_Large layer 0, curve A:
(1060, 93), (9880, 138); curve B: (1030, 100), (1830, 100), (4580, 0).
x looks like engine speed (up to ~10000) and y like a percentage, so the
curves are probably pitch and volume over engine speed (docstring:
"pitch/volume curve parameters, not decoded yet"). Which curve is which is
unknown.

### `.vbf`

No header; raw PS-ADPCM bodies addressed by the `.eva` records (layers are
stored back to back from offset 0, verified on Boat_Large).

Loop note: all 49 engine layers contain ADPCM loop flags (6/3), including
layers whose byte +0x10 is 0. So +0x10 is not a reliable loop flag; the
tool takes loops from the ADPCM data and only copies +0x10 into the manifest
as `eva_byte_0x10`.

## `.VAG` (standard Sony, single sound)

| Off  | Size | Type | Meaning |
|------|------|------|---------|
| 0x00 | 4    | char[4] | `"VAGp"` |
| 0x0C | 4    | u32 BE | data size in bytes |
| 0x10 | 4    | u32 BE | sample rate |
| 0x20 | 16   | char[16] | name |
| 0x30 | size | | PS-ADPCM data |

Other header fields (version at 0x04 etc.) are standard and ignored.
Example (verified): `FrontEnd/Choose.VAG`, size 0xCA0 (= file size 3280 -
0x30), 32000 Hz, name `Choose`.

## `.at3` (standard Sony ATRAC3plus in RIFF WAVE)

RIFF/WAVE with a `WAVE_FORMAT_EXTENSIBLE` (`0xFFFE`) `fmt ` chunk whose
SubFormat GUID is the ATRAC3plus GUID
`BFAA23E9-58CB-7144-A119-FFFA01E4CE62`. Decoded by ffmpeg; the tool only
reads:

- `fmt ` +2: u16 channels, +4: u32 sample rate.
- `fact` (8 bytes in these files): u32 total sample count, u32 encoder delay
  (samples to skip at the start).
- optional `smpl`: u32 loop count at +28; the first loop's start/end at
  +44/+48. Positions include the encoder delay; the tool subtracts it.

Example (verified): `Music/Capelli.at3` is 2 ch, 44100 Hz, fact = (8283130
samples, delay 2710), has a `smpl` chunk; the ATRAC3plus config word after
the GUID is `0x2845` (same as in the movies).

## Audio inside `.pmf`

ATRAC3plus frames in MPEG-PS private stream 1 packets; extracted and
rewrapped as an `.at3`-style RIFF, then decoded by ffmpeg. Details in
[movies.md](movies.md).

## Unknown / not understood

- VIB header u32 at 0x08: always 1. An earlier tool comment called it the
  category count, but the inline category table has its own count (16 in gameaudio, 0
  in speech). Every VIB ends with exactly one extra 40-byte record after the
  table (`"Environment"` in gameaudio, `"Speech"`/`"Common"` + small integer +
  f32 1.0 in speech banks), so 0x08 may be the count of this trailing group
  table. Unconfirmed, and the tool ignores the trailer.
- VIB sound entry +0: 11..17 in gameaudio, 0/1 in speech (category index?
  unconfirmed).
- Category +32 "value" field.
- `.eva` +0x10..+0x13 and +0x28..+0xC7; meaning of the two curves.
- How volume fields (sound, category) combine at runtime.
