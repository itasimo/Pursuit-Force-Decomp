# Text tables (`Data/Text/*.dat`)

Tool: `tools/text2txt.py`

## Purpose and location

Localised string tables in `USRDIR/Data/Text/`: 378 files. Each file is an indexed list of strings.

File names are `<group>_<language>.dat`:

- Groups (according to the tool's docstring):
  - `FEC`: front end
  - `G1`, `G2`: general
  - `M1`–`M38`: missions
  - `X`: extra
- Languages: `EN`, `US`, `FR`, `GE`, `IT`, `SP` (8-bit) and `EN_U`, `JP_U`, `KO_U` (UTF-16LE).

## General

- Little-endian.
- No compression.
- The string encoding is chosen by file name, not by any header field:
  - Names ending in `_U` hold UTF-16LE strings.
  - All other files hold 8-bit strings. The tool decodes them as Latin-1. Per its docstring, some codes are glyphs, e.g. 0xA4 is a button icon.

## Layout

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | u32 | Version, 2. The tool rejects anything else. |
| 0x04 | 4 | u32 | 0x29. Not used by the tool. Checked: 0x29 in all 378 files. |
| 0x08 | 4 | u32 | N, the number of strings. The tool rejects 0. |
| 0x0C | 4 | u32 | 0. Not used by the tool. Checked: 0 in all files. |
| 0x10 | 4*(N-1) | u32[N-1] | Byte offsets of strings 1..N-1, relative to the string area. String 0 has no entry: it is implicitly at offset 0. |
| 0x10 + 4*(N-1) | rest | — | String area |

### String area

- 8-bit files: each string ends at the first 0x00 byte.
- `_U` files: each string ends at the first 0x0000 code unit, scanned in 2-byte steps from the string start.
- Offsets are in bytes, including in `_U` files.

The following was checked on all 378 files:

- Offsets increase.
- Strings are stored back to back with no padding.
- Every offset in the `_U` files is even.
- The file ends exactly at the last string's terminator.

## Tool output

The tool writes one line per string, `index<TAB>text`. Backslash, CR and LF are escaped as `\\`, `\r` and `\n`.

## Worked example (`FEC_EN.dat`, checked with Python)

```
00000000  02 00 00 00 29 00 00 00  F3 03 00 00 00 00 00 00
00000010  09 00 00 00 0D 00 00 00  13 00 00 00 ...
```

- N = 0x3F3 = 1011. The string area starts at 0x10 + 4*1010 = 0xFD8.
- String 0 is at 0xFD8: `THROTTLE\0`.
- String 1 is at 0xFD8 + 0x09: `AIM\0`.
- String 2 is at 0xFD8 + 0x0D.

`FEC_EN_U.dat` has the same header shape (N = 0x38B). Its strings are UTF-16LE, e.g. `44 00 69 00 73 00 ...`.

## Unknown / not understood

- 0x04 (always 0x29) and 0x0C (always 0): meaning unknown.
- The 8-bit encoding outside Latin-1: only 0xA4 (button icon) is named by the tool. The full mapping of game-specific glyph codes is not documented. See `fonts.md`: 8-bit fonts map codes through a 256-entry character map.
