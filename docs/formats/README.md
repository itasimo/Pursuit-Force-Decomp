# Pursuit Force file formats

Specifications of the data formats used by Pursuit Force (PSP, Bigbig Studios,
2005), reverse engineered for this project. Most are Bigbig's own engine
formats; several wrap standard PSP hardware data (graphics engine display
lists, swizzled textures, PS-ADPCM audio), and a few are standard Sony formats.

Each page gives byte layouts, how the parts link together, which tool in
`tools/` reads the format, what was verified against the real game files, and
what is still unknown. The tools are the reference implementation: if a page
and a tool disagree, the page says so.

All values are little-endian unless stated otherwise.

| Page | Files | Kind |
|------|-------|------|
| [archives.md](archives.md) | `ALL.PAK`, `MusicPSP.pak` | custom archive |
| [stf.md](stf.md) | `.stf` mission bundles | custom archive, gzip-compressed |
| [textures.md](textures.md) | `.pspptx`, textures embedded in other files | custom header + PSP GE pixel formats and swizzle |
| [models.md](models.md) | `.pspp3d`, `.psppve`, `.pob`, `.pspl3d`, `land.pspchunk` | custom scene graph + PSP GE display lists and vertex formats |
| [characters.md](characters.md) | `.chpsp` | custom skeleton/LODs + skinned PSP GE vertices |
| [animations.md](animations.md) | `.anp` | custom, with a custom 16-bit float |
| [audio.md](audio.md) | `.VIB`/`.VDB`, `.eva`/`.vbf`, `.VAG`, `.at3` | custom bank headers + standard PS-ADPCM; VAG and ATRAC3plus are standard |
| [movies.md](movies.md) | `.pmf` | standard Sony PSMF (H.264 + ATRAC3plus) |
| [text.md](text.md) | `Data/Text/*.dat` | custom string tables |
| [inp.md](inp.md) | `.inp` | custom compiled config trees |
| [tables.md](tables.md) | `LeaderBoard.dat`, `Results.dat`, `VehicleStats.dat` | fixed-size binary tables |
| [fonts.md](fonts.md) | `Data/Fonts/*` | custom glyph tables + PSP textures |

Not decoded yet: materials (which texture goes on which mesh; see the lead in
models.md), particles (`.pspppprt`), cameras (`.CAM`), physics
(`.PHY`/`.pph`) and splines (`.asp`). The decompiled code that loads them is
the way to finish these.
