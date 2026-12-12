# Small binary tables (`LeaderBoard.dat`, `Results.dat`, `VehicleStats.dat`)

Tool: `tools/tables2txt.py`

The tool also copies the plain-text lists `CommonStaticDataList*.dat` and `CommonMissionStuff.dat` from `Data/` unchanged. Those are text, not binary formats, and are not covered here.

All three tables:

- are little-endian;
- have no header, count or compression;
- are fixed-size records, and the record count is the file size divided by the record size.

## LeaderBoard.dat

Location: `USRDIR/Data/LeaderBoard.dat`. 11160 bytes = 558 records of 20 bytes = 93 boards x 6 records.

According to the tool's docstring these are the default high-score tables: 6 records per board, 5 scores plus 1 separator.

### Record (20 bytes)

| Offset | Size | Type | Tool's name | Meaning |
|---|---|---|---|---|
| 0x00 | 1 | u8 | (docstring: "0") | Not output by the tool. On the real file: 0 for score records, 1 for empty/separator records (see below). |
| 0x01 | 1 | u8 | `flag` | The tool treats non-zero as a separator and skips the record. On the real file this byte is 0 in all 558 records. |
| 0x02 | 1 | u8 | `a` | Unknown |
| 0x03 | 1 | u8 | `b` | Unknown |
| 0x04 | 4 | u32 | `c` | Unknown. The docstring says it is "always 5". |
| 0x08 | 4 | u32 | `score` | Score |
| 0x0C | 8 | char[8] | `name` | Player name, NUL-padded. The tool decodes it as Latin-1 up to the first NUL. Names can fill all 8 bytes with no NUL. |

Board index = record index / 6; slot = record index % 6.

### Checks against the real file

Two docstring claims do not hold on the real file:

- **The separator flag is byte 0x00, not 0x01.** Byte 0 is 1 in 103 records:
  - slot 5 of every board (93 records);
  - all five slots of boards 61 and 92 (10 records).

  These records are all zero from 0x01 to 0x0C. Their name field is `00 BC BC BC BC 00 BC BC`.

  Because the tool tests byte 0x01, it never skips anything. Its CSV contains all 558 records, and the separators appear as rows with every field 0 and an empty name.
- **`c` is not always 5.** In score records:
  - byte 0x04 is 5 (399 records) or 4 (56 records);
  - byte 0x05 is 0–5;
  - byte 0x06 is always 0;
  - byte 0x07 takes 35 different values.

  Only 31 of the 93 boards have `c == 5` in all five slots. Whether `c` is really one u32 or several smaller fields is unknown.

Within a board, scores are in descending order (slot 0 is the highest). Example: board 0, slot 0 is `00 00 13 08 05 00 00 00 C6 1B 00 00 4A 6F 6E 00 ...`, which gives a=0x13, b=8, c=5, score=7110 and name `Jon`.

## Results.dat

Location: `USRDIR/Data/Results.dat`. 248 bytes = 62 records.

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 4*i | 4 | u32 | Value i. The docstring calls these "score targets"; the meaning of each index is unknown. |

Example: the first bytes are `58 1B 00 00 20 4E 00 00`, giving values 7000 and 20000.

## VehicleStats.dat

Location: `USRDIR/Data/Frontend/VehicleSelect/VehicleStats.dat`. 928 bytes = 58 rows.

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 16*i + 0x00 | 4 | f32 | stat0 |
| 16*i + 0x04 | 4 | f32 | stat1 |
| 16*i + 0x08 | 4 | f32 | stat2 |
| 16*i + 0x0C | 4 | f32 | stat3 |

- The docstring describes these as vehicle-select stat bars. Which stat each column is, is unknown.
- All values in the real file are in 0.0–1.0. Row 0 is `(0.8, 0.9603, 0.4484, 0.5823)`.
- The docstring says all-zero rows separate vehicle classes. There are 20 all-zero rows (1, 7, 10, 13, 20, 22, 30–37, 46, 48–51, 57). Some form runs (30–37, 48–51), so not every zero row is a single separator. It is unknown which zero rows are separators and which are unused slots.
- The same folder also holds `VehicleStats.inp` (see `inp.md`). How it relates to this table has not been checked.

## Unknown / not understood

- LeaderBoard:
  - meaning of `a`, `b` and `c` (bytes 0x02–0x07);
  - the `0xBC` filler in separator names;
  - why boards 61 and 92 are entirely empty;
  - which board belongs to which mission or mode.
- Results: the meaning of each of the 62 indices.
- VehicleStats:
  - the meaning of each column;
  - the mapping from row to vehicle;
  - the role of the all-zero rows.
