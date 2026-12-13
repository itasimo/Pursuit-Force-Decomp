# Engine milestone 1: skeleton and asset library

The first step of the clean-room engine is a library that reads every data
format of the game, plus a command-line tool to exercise it. Nothing is drawn
on screen yet; the renderer is milestone 2. This page is a set of engineering
requirements; it is not derived from the original game's code.

Sources for the implementation: [`docs/formats/`](../formats/README.md) only
(see [../clean-room.md](../clean-room.md) for what must not be opened).

## Language, build, dependencies

- C++17, CMake 3.20 or newer. The engine must build with GCC and Clang on
  Linux and with MSVC or MinGW on Windows, without changes.
- Treat warnings seriously: `-Wall -Wextra` (or `/W4`) must build clean.
- Follow [fidelity.md](fidelity.md) from the start, even though this milestone
  has no game logic: `float` (never `double`) for values that are floats in
  the data, `-ffp-contract=off -fno-fast-math` (`/fp:strict` on MSVC), and
  wrapping/shift/division/float-to-int helpers in `src/core/`. All later
  milestones depend on those helpers being exact.
- No dependencies are needed in this milestone except:
  - a DEFLATE/gzip decompressor for `.stf` bundles. Use
    [miniz](https://github.com/richgel999/miniz) (MIT), vendored under
    `engine/third_party/`, or write one.
  - a PNG writer for the CLI. Use
    [stb_image_write](https://github.com/nothings/stb) (public domain),
    vendored, or write one.
- All file data is little-endian; read it with explicit byte-order helpers,
  never by casting structs over buffers (portability, alignment).
- Never trust sizes and offsets read from a file: check every read against
  the buffer size and report a clear error instead of crashing.
- Decode values bit-exactly as the format pages specify: the custom 16-bit
  float, fixed-point vertex formats and colour expansions must give the same
  bits as the original, not "close enough". Where a format page notes that
  the game ignores or masks part of a field, do the same.

## Layout

```
engine/
  CMakeLists.txt
  README.md          how to build and run, which spec pages are implemented
  Dockerfile         Linux build environment (Debian, cmake, g++)
  src/core/          byte reader, file system (game folder + archives), logging
  src/assets/        one module per format page
  tools/pftool.cpp   command-line tool
  tests/             unit tests (no game files needed) + an optional test
                     over a real game folder
  third_party/       vendored libraries, each with its licence
```

The library is one static library (`pfcore`). The game folder is given at run
time (`--game DIR`: the folder that contains `PSP_GAME/`); nothing is
hard-coded.

## Virtual file system

The game reads its data from `PSP_GAME/USRDIR/` and from the archives
`ALL.PAK` and `MusicPSP.pak` there ([archives.md](../formats/archives.md)).
The library mounts all three and offers:

- `exists(path)`, `read(path) -> bytes`, `list(prefix)`. Paths use `/`, are
  case-insensitive, and are relative to `USRDIR` (for example
  `Data/Vehicles/CivTaxi.psppve`).
- Loose files in `USRDIR` and archive entries appear in one tree. If both
  hold the same path, decide from the format docs which one wins, and state
  the rule in `engine/README.md`.

`.stf` mission bundles ([stf.md](../formats/stf.md)) open as a further
archive: `openBundle(path)` returns an object with the same
`exists/read/list` interface.

## Formats

One module per page of `docs/formats/`, each turning bytes into plain C++
data (no graphics API types):

| Module | Page | Result |
|--------|------|--------|
| textures | textures.md | width, height, RGBA8 pixels (unswizzled, palettes applied), for `.pspptx` and embedded textures |
| models | models.md | meshes: positions, normals, UVs, colours, triangle lists (strips converted), per-mesh texture reference where known, node hierarchy with transforms, LODs |
| characters | characters.md | skeleton (parent, bind pose), skinned meshes (bone indices + weights), LODs |
| animations | animations.md | per-bone keyframe tracks, the custom 16-bit float decoded |
| audio | audio.md | PCM16 samples + sample rate + loop points for VIB/VDB, eva/vbf and VAG; `.at3` is only identified (decoding ATRAC3plus is a later milestone) |
| text | text.md | string tables (UTF-8 out, UTF-16 files converted) |
| inp | inp.md | config tree: named groups, key = value strings |
| tables | tables.md | leaderboards, results, vehicle stats as structs |
| fonts | fonts.md | glyph rectangles, character map, atlas textures |

Movies (`.pmf`) are out of scope for this milestone.

## Command-line tool

`pftool --game DIR <command>`:

- `ls [PREFIX]`: list files in the virtual file system.
- `cat PATH > file`: write a file's raw bytes to stdout.
- `texture PATH OUT.png`: decode a texture (or every texture embedded in a
  model or bundle, to `OUT_<n>.png`).
- `model PATH OUT.obj`: write the meshes of a model, vehicle, object, level
  tile or bundle as Wavefront OBJ, with groups per mesh.
- `sound PATH OUTDIR`: write each sound of a bank as WAV (with a `smpl`
  chunk for loop points).
- `text PATH`: print a string table, one `index<TAB>text` line per string.
- `inp PATH`: print a config tree as indented text.
- `info PATH`: print what the library recognises in a file (format, counts,
  sizes).

## Tests

- Unit tests that don't need game files: byte reader bounds checks, the
  16-bit float, swizzle and palette decoding, strip-to-triangle conversion,
  UTF-16 to UTF-8, archive directory parsing on a small synthetic archive.
- An integration test, run only when `PF_GAME_DIR` is set, that opens every
  file in the virtual file system with the matching module and fails on any
  error or unrecognised file of a documented format.

## Acceptance

1. Builds clean in the `engine/Dockerfile` container and runs the unit tests.
2. The integration test passes on a complete US game folder.
3. Black-box check by the research side: pftool's PNG, OBJ, WAV and TXT
   output is compared with the project's existing converters. Results are
   reported as differences in output only, never as code.
