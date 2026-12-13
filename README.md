# Pursuit Force Decompilation

A work-in-progress decompilation of **Pursuit Force** (PSP, 2005, Bigbig Studios / Sony Computer Entertainment), USA release (UCUS-98640).

The aim is to keep this game alive: source code that rebuilds the game, every asset format reverse engineered and documented, and, in the long run, native Windows and Linux builds.

> **You need your own legally obtained copy of the game.** Nothing here replaces it: the build starts from your own decrypted executable and is checked against it.

## Status

| Part | Status |
|------|--------|
| Executable split | Done: 6,279 functions in `asm/`, all 172 PSP system imports named |
| Matching rebuild | **Done**: `make` rebuilds the executable byte-identical to the original |
| Non-matching build (C) | **Plays the first mission**: about 4,100 functions run as machine-decompiled C, the rest as assembly. Boot, menus, profile, career and mission start look the same as the original in PPSSPP, with no crashes during the tested driving |
| Hand-cleaned C | 8 functions (the zone system, `src/code_08800000.c`) |
| Assets | All extracted and convertible to PNG, WAV, OBJ, glTF, TXT/CSV, MP4 (see below) |
| File formats | Documented in [`docs/formats/`](docs/formats/README.md) |
| Not decoded yet | Materials (which texture goes on which model), particles, cameras, physics, splines |

## How a decompilation works

If you are new to this (this is the author's first one too), the process used by projects such as the Super Mario 64, Ocarina of Time or Paper Mario decompilations is:

1. **Split** the original executable into assembly files (one per function) and data, using [splat](https://github.com/ethteck/splat).
2. **Rebuild** those pieces with an assembler and linker and check that the result is byte-identical to the original. From then on, every change is tested against this check.
3. **Decompile** function by function: rewrite each assembly function in C.
   - A *matching* decompilation goes on until the original compiler turns the C into exactly the same instructions.
   - A *non-matching* one only needs C that behaves the same. That is enough to read, change and port the game, and it is what this project does first.
4. Over time, name functions and variables, and document how the game works.

The asset tools in `tools/` are the other half: they document every file format the code reads, which is exactly what you need when naming and understanding that code.

## Setup

### Requirements

- Python 3.9+ and `pip install -r requirements.txt` (splat, spimdisasm, rabbitizer, m2c).
- [Docker](https://www.docker.com/), for the build toolchain.
  - The [pspdev](https://github.com/pspdev/pspdev) image provides GNU binutils for the PSP's Allegrex CPU, the only assembler that knows its VFPU (vector) instructions.
  - The `Dockerfile` adds Python to it.
  - Without Docker, install pspdev natively (`psp-as`, `psp-ld`, `psp-objcopy`, `psp-prxgen`) plus `make` and Python. LLVM cannot build this game: it has no VFPU support, and the official Windows LLVM builds have no MIPS target at all.
- For the C builds: SN Systems **pspsnc 1.2.7503.0** in `tools/compilers/pspsnc_1.2.7503.0/` (from the [decompme/compilers](https://github.com/decompme/compilers) releases).
  - pspsnc is a Windows program. Wine may work on Linux, but that hasn't been tested.
  - The folder is git-ignored. Don't commit or redistribute the compiler.
- [ffmpeg](https://ffmpeg.org/), only for ATRAC3plus music and cutscene audio.
- [PPSSPP](https://www.ppsspp.org/) to run what you build.

### The base executable

The game executable (`PSP_GAME/SYSDIR/EBOOT.BIN`) is encrypted. Create a decrypted copy from **your own** game, for example with PPSSPP:

1. Settings → Tools → Developer tools → enable **Dump decrypted EBOOT.BIN on game boot**
2. Start the game once
3. Copy `PSP/SYSTEM/DUMP/UCUS98640_Game03.BIN` (in PPSSPP's memory stick folder, by default `Documents/PPSSPP`) to `baserom/EBOOT.BIN`

The US release dump has SHA-1 `61c1ffa80d6c7ab0b9b85c842e4a6a792deffa1a`. `baserom/` is git-ignored; never commit it.

### Matching build

```sh
make setup        # = python tools/configure.py baserom/EBOOT.BIN && python -m splat split config/EBOOT.yaml
docker build -t pursuitforce-decomp .
docker run --rm -v "$PWD:/src" -w /src pursuitforce-decomp make -j8
# OK: build/EBOOT.BIN matches the original
```

- **What `configure.py` does:** it prints the executable's sections, names the system imports from `config/psp_nids.txt`, and writes the splat config.
- **Why the executable is relocated first:** it is a relocatable module (PRX) linked at address 0, so every address in it is a small number that a disassembler would confuse with an ordinary constant. `tools/prxreloc.py` applies the module's own relocation table to move it to `0x08800000`, the start of PSP user memory, and the split works on that copy.
- **How the check works:** the build links at `0x08800000`, undoes the relocation, and compares the result with the original SHA-1.

### Non-matching build (C)

The non-matching build (`build/nm/EBOOT.BIN`) replaces assembly with C that behaves like the original. The C comes from two places:

- **`src/`**: hand-cleaned C with real types, struct fields and names. It always wins over a draft.
- **`build/nm/auto/`**: machine-decompiled drafts, regenerated by `tools/m2c_auto.py` and never committed (they are derived from the game's code).

```sh
python tools/m2c_auto.py         # drafts: m2c + pspsnc, about 30-60 minutes the first time
python tools/snc_compile.py      # compile src/*.c with pspsnc
docker run --rm -v "$PWD:/src" -w /src pursuitforce-decomp make nonmatching
# OK: build/nm/EBOOT.BIN
```

`make nonmatching NM_AUTO=0` builds without the drafts. `NM_AUTO_LIST=file` links only the drafts listed in `file`, which is how a broken draft is bisected.

To play it, copy the game folder (with the complete `USRDIR`, including `ALL.PAK`) and replace `PSP_GAME/SYSDIR/EBOOT.BIN` with `build/nm/EBOOT.BIN`. PPSSPP runs unencrypted executables.

#### How the non-matching link works (`tools/nonmatching.py`)

- **Original addresses stay put.**
  - A function now in C becomes a zero-filled hole of its original size. Labels inside it stay, so jump tables still link.
  - All C code and data go in new sections after `.bss`, so code that relies on two addresses keeping their distance keeps working.
- **New relocation table.** The result is linked with relocations kept (`psp-ld -q`) and converted by PSPSDK's `psp-prxgen`, which writes a new relocation table.
- **Raw numbers become symbols.** About 900 relocated values that the split printed as plain numbers are rewritten as "label + offset" using the original relocation table, so the PSP still relocates them at load time. With no C linked, the loaded result is byte-identical to the original.

#### How the drafts are made (`tools/m2c_auto.py`)

[m2c](https://github.com/matt-kempster/m2c) turns each function's assembly into C, in two passes: the first learns every function's signature, the second decompiles with those prototypes. A draft is used only if it passes every check below; otherwise the function stays assembly. The checks exist because a wrong draft usually doesn't crash right away, it breaks the game minutes later.

**Kept as assembly:**
- functions that fall through into the next one;
- functions entered from other code (not only at their start);
- functions that hand an argument register unchanged to a virtual call (m2c guesses those calls' arguments from the registers set just before them and gets pass-through ones wrong);
- functions listed in `tools/m2c_exclude.txt`: drafts that pass every check but were found to break the game, each with the reason.

**Rejected:**
- drafts whose signature doesn't match the registers the assembly reads, including float results callers read from `$f0`;
- drafts that take a float from an indirect call's integer result.

**Fixed while generating:**
- Stack variables become views into one 16-byte aligned buffer laid out like the original frame. The game passes their addresses around, and its VFPU code expects 16-byte alignment.
- Parameters are always 32-bit: a narrower type would truncate values the original code uses in full.
- Globals m2c left untyped get the access width the assembly uses, so table lookups read 1, 2 or 4 bytes like the original.
- Empty wait loops read their flag through a volatile access, because the original rereads it on every pass.

**Final check:** each draft is compiled with pspsnc and accepted only if the object calls the same functions, the same number of times, and touches the same globals as the original. Where the original uses branch-likely instructions, the object must also keep every `addiu r, r, k` register update: m2c drops the pointer increments in some of those loops (`strcmp` never advanced and the game hung on the title screen).

The reason for every rejection is written to `build/m2c/report.txt` and `build/m2c/signatures.txt`.

#### Compiler

The startup code calls `sceKernelSetCompilerVersion(0x030303)` (GCC 3.3.3), but that value comes from Sony's SDK startup objects. The game code itself was compiled with **SN Systems SNC (pspsnc)**: register moves are `or` (45,459) rather than GCC's `addu` (624), and zero is loaded with `ori x,$zero,0` (5,413) rather than `addu x,$zero,$zero` (137). Library objects linked from the SDK are GCC 3.3.3.

pspsnc 1.2.7503.0, the version available on decomp.me, reproduces the game's C++ virtual-call code but not its exact instruction order. The original was most likely an older (2005) pspsnc, so byte-matching C is not possible yet. `tools/compiler_probe.py` diffs a compiled guess against the game.

## Extracting the assets

```sh
make assets
```

writes everything to `out/` (about 1.7 GB, git-ignored):

| Folder | Contents | Open with |
|--------|----------|-----------|
| `out/textures/` | every `.pspptx` texture file | any image viewer |
| `out/textures_embedded/` | textures stored inside models, levels and mission bundles | any image viewer |
| `out/models/` | every model, vehicle, object, level and mission bundle; `_lodN.obj` = lower detail levels, `_alt.obj` = alternate parts (damaged panels, spinning wheels) | Blender, any OBJ viewer |
| `out/characters/` | rigged characters with their own animations (bosses, lieutenants) | Blender (File → Import → glTF 2.0), any glTF viewer |
| `out/animations/` | the shared human animation sets (`Male1_*`: on foot, jumps, every vehicle, weapons) on a stand-in body | Blender, any glTF viewer |
| `out/audio/` | all audio + `manifest.json` (source file, sample rate, volume, loop points of every sound) | any audio player; loops are in the WAV `smpl` chunk |
| `out/text/` | every string table, one `index<TAB>text` line per string | any text editor (UTF-8) |
| `out/data/` | game config trees (`.inp`) and binary tables as CSV | any text editor / spreadsheet |
| `out/fonts/` | font atlases (`<font>_<page>.png`) and `<font>.csv` (character code → atlas rectangle) | image viewer, spreadsheet |
| `out/movies/` | cutscenes | any video player |

What `make assets` covers:
- all 488 texture files, plus every texture embedded in models, levels and missions;
- all 400 model files: props, weapons, 56 vehicles, 28 world objects, 64 characters, frontend scenes, 31 level terrains and 79 mission bundles;
- 64 rigged characters and all 1,731 animations;
- all 1,295 sounds, with their original names and loop points;
- all 378 string tables, in every language;
- all 15 config files and the binary data tables;
- all 39 fonts;
- all 12 movies.

Each tool also works on single files, e.g. `python tools/psp3d2obj.py Data/Vehicles/CivTaxi.psppve out.obj`. `tools/objpreview.py` renders an OBJ to a PNG for a quick look.

## File formats

The full specifications are in [`docs/formats/`](docs/formats/README.md): byte layouts, what is verified, and what is still unknown. Each format is also described at the top of the tool that reads it.

| Files | Contents | Tool |
|-------|----------|------|
| `ALL.PAK`, `MusicPSP.pak` | archives | `pak_extract.py` (Python port of `Pursuit Force.bms`) |
| `.pspptx` | textures: RGBA8888, 4/8-bit palettes, PSP swizzled | `pspptx2png.py` |
| `.pspp3d`, `.psppve`, `.pob`, `.pspl3d` | models, vehicles, world objects, frontend scenes: PSP GPU display lists, vertex tables, scene-graph nodes | `psp3d2obj.py` |
| `land.pspchunk` | level terrain, split into tiles | `psp3d2obj.py` |
| `.stf` | gzip-compressed "STuF" mission bundles (props, set pieces, vehicles, characters, textures) | `psp3d2obj.py`, `pspptx2png.py --scan` |
| `.chpsp` | characters: skinned meshes (8 weights per vertex, bone palettes), skeleton, LODs | `char2gltf.py`, `psp3d2obj.py` |
| `.anp` | animation packs: per-bone keyframes in a custom 16-bit float format | `char2gltf.py` |
| `.VIB` + `.VDB`, `.eva` + `.vbf`, `.VAG` | sound banks, engine sounds, single sounds (PS-ADPCM) | `audio2wav.py` |
| `.at3`, `.pmf` | ATRAC3plus music, cutscene movies (audio track) | `audio2wav.py` (uses ffmpeg) |
| `.pmf` | cutscene video (H.264 480×272) muxed with the decoded audio | `pmf2mp4.py` (uses ffmpeg; run `audio2wav.py` first) |
| `Data/Text/*.dat` | string tables: offset table + strings (`_U` files UTF-16) | `text2txt.py` |
| `.inp` | compiled config: tree of named groups with key = value strings | `inp2txt.py` |
| `LeaderBoard.dat`, `Results.dat`, `VehicleStats.dat` | default high scores, score targets, vehicle-select stat bars | `tables2txt.py` |
| `.pspppfnt` | bitmap fonts: glyph records (UV rectangles), character map, embedded 4-bit atlases | `font2png.py` |

## Repository layout

```
Pursuit Force (USA) (PSP) (PSN)/   the game files
baserom/       your decrypted EBOOT.BIN (git-ignored)
config/        symbol names, PSP import names, SHA-1 of the target; EBOOT.yaml is generated
asm/, bin/     split assembly and data (generated by `make setup`)
src/           hand-cleaned C (non-matching build)
include/       headers: common.h (types, virtual-call helpers), functions.h (asm functions called
               from C), psp_imports.h (PSP system functions), m2c_macros.h (for the drafts)
tools/         build, decompilation and asset tools
docs/formats/  file format specifications
build/         build output and the machine-decompiled drafts (generated)
out/           converted assets (generated)
```

## Contributing

- **Clean up a function:** take its draft from `build/nm/auto/` (or the assembly, via `tools/showfunc.py func_XXXXXXXX`), give it real types, struct fields and names, and put it in `src/`. Then build with `make nonmatching` and check that the game still runs. Assembly functions called from C are declared in `include/functions.h`.
- **Name things:** add names you identify to `config/symbol_addrs.txt`.
- **Document a format:** working out a file format that isn't decoded yet (see the list above) is just as useful.

## Known gaps

- **Testing:** the non-matching build has been played through the first mission's start only. Longer play may still hit a bad draft; bisect with `NM_AUTO_LIST` to find it.
- **Functions still in assembly:** about 2,500. Most m2c drafts failed a check (signature, compile error, globals).
- **Byte-matching C** needs the exact original compiler, which hasn't been found.
- **Unrecognised function starts:** 155 call targets aren't recognised as function starts by the splitter yet. They assemble as absolute symbols, and the non-matching build ties them to their containing function.
- **Materials** aren't decoded, so models are exported without their textures applied.
- **Animation speed** isn't stored in the files; 30 frames per second is assumed.
- **Bone names** aren't stored in the game, so the skeletons use `bone00` … `bone20`:
  - 0 root, 1 hips, 2 spine, 3 chest
  - 4–7 and 8–11 arms
  - 12 neck, 13 head
  - 14–16 and 17–19 legs
  - 20 attachment
- **Mission briefing and speech text** (`Data/Text/*.dat`) isn't converted yet.

## Credits

- Dave — original QuickBMS script for `ALL.PAK` (2019)
- Built on [splat](https://github.com/ethteck/splat), [spimdisasm](https://github.com/Decompollaborate/spimdisasm), [rabbitizer](https://github.com/Decompollaborate/rabbitizer), [m2c](https://github.com/matt-kempster/m2c) and the [pspdev](https://github.com/pspdev/pspdev) toolchain
- [PPSSPP](https://www.ppsspp.org/), whose HLE tables name the PSP system functions and whose debugger made testing the C build possible
