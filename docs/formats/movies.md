# Movies (`.pmf`)

Cutscenes in Sony's standard PSMF container: a PSMF header followed by an
MPEG-2 program stream carrying H.264 video and ATRAC3plus audio. Nothing
here is game-specific; this page documents only what the tools rely on.

- Location: `PSP_GAME/USRDIR/MOVIES/*.pmf` (12 files: `<Gang>_Intro_US`,
  `<Gang>_Win_SCEA`, `PursuitForce_SCEA`, `SceneSetter_US`, ...).
  `PSP_GAME/ICON1.PMF` is the standard XMB icon movie (not processed).
- Readers: `tools/pmf2mp4.py` (video -> MP4), `tools/audio2wav.py`
  (`pmf_audio_frames`, `handle_pmf`: audio -> WAV).
- Outputs: `out/movies/<name>.mp4`, `out/audio/USRDIR/MOVIES/<name>.wav`.
- References: PSMF as handled by PPSSPP / JPCSP and ffmpeg's MPEG-PS demuxer.

## PSMF header (big-endian)

| Off  | Size | Type | Meaning | Used by tools |
|------|------|------|---------|---------------|
| 0x00 | 4    | char[4] | `"PSMF"` | yes (check) |
| 0x04 | 4    | char[4] | version, `"0012"` in this game | no |
| 0x08 | 4    | u32 BE | offset of the MPEG-PS stream | yes |
| 0x0C | 4    | u32 BE | stream size | no |
| 0x10..  |   |        | standard PSMF stream/EP tables | no |

Verified on `Capelli_Intro_US.pmf`: offset 0x800, size 0x3FD800 = file size −
0x800.

## Program stream

Standard MPEG-2 PS from the offset at 0x08 to the end code `00 00 01 B9`.
Start codes seen in `Capelli_Intro_US.pmf` (verified):

| Code | Content | Count |
|------|---------|------:|
| `BA` | pack header | (not counted) |
| `BB` | system header | 34 |
| `BF` | private stream 2 | 34 |
| `E0` | H.264 video PES | 1851 |
| `BD` | private stream 1: ATRAC3plus audio | 192 |
| `BE` | padding | 35 |

### Video

`pmf2mp4.py` passes the file to ffmpeg with `-skip_initial_bytes <offset>`
`-f mpeg`, maps the first video stream and copies it unchanged into MP4.
Verified on the output: H.264, 480x272, 30000/1001 fps.

### Audio (private stream 1, `0xBD`)

ffmpeg does not decode this track, so `audio2wav.pmf_audio_frames` parses
it itself:

1. Walk the PS from the offset at 0x08, resynchronising on `00 00 01`.
   - `BA` pack header: skip `14 + (byte[13] & 7)` bytes.
   - `B9`: stop.
   - any other code: u16 BE packet length L at +4; packet payload = next L bytes.
2. For `BD` packets: skip the PES header (`3 + payload[2]` bytes: two flag
   bytes, header-length byte, header data), then skip a 4-byte private
   header; append the rest to an audio byte stream.
3. Scan that byte stream for frames. Each frame:

| Off | Size | Meaning |
|-----|------|---------|
| 0   | 2    | sync `0F D0` |
| 2   | 2    | u16 BE config word `cfg` |
| 4   | 4    | `00 00 00 00` |
| 8   | n    | ATRAC3plus frame data, n = `(cfg & 0x3FF) * 8 + 8` |

   Config: channels = `(cfg >> 10) & 7`; sample-rate index = `cfg >> 13`
   (0 = 32000, 1 = 44100, 2 = 48000).

4. Concatenate the frame data (without the 8-byte headers), wrap it in a
   RIFF/WAVE with a `WAVE_FORMAT_EXTENSIBLE` `fmt ` chunk (ATRAC3plus GUID,
   block align = n, the config word stored big-endian after the GUID; the
   same layout as the game's `.at3` files) and decode with ffmpeg to s16le.

Verified on `Capelli_Intro_US.pmf`: `cfg = 0x2845` -> 2 channels, 44100 Hz,
560-byte frames; first `BD` packet at 0x100E; the 4-byte private header is
`00 00 00 00` there. The resulting WAV has 1,390,592 samples (about 31.5 s)
per `out/audio/manifest.json`.

### Muxing

`pmf2mp4.py` then muxes the copied video with
`out/audio/USRDIR/MOVIES/<name>.wav` (or `--audio DIR`) encoded to AAC
128 kbit/s. Without that WAV the MP4 is silent. Run `audio2wav.py` first.

## Unknown / not understood

Not investigated (standard PSMF, not needed by the tools): the PSMF header
tables after 0x10, private stream 2 (`BF`) contents, the meaning of the
4-byte audio private header, whether other movies carry additional streams
(only `Capelli_Intro_US.pmf` was inspected at byte level).
