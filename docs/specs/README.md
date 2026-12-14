# Specifications

How Pursuit Force behaves, written for the clean-room engine in `engine/`
(see [../clean-room.md](../clean-room.md)). Data file layouts are in
[../formats/](../formats/README.md).

| Page | Contents | Status |
|------|----------|--------|
| [fidelity.md](fidelity.md) | Low-level rules for matching the original exactly: floats, integers, order, timing, randomness | ready (some points to verify) |
| [quirks.md](quirks.md) | Catalogue of the original's bugs and oddities the engine reproduces | started |
| [game-loop.md](game-loop.md) | Program flow, startup order, the state machine and the frame step | started |
| [zones.md](zones.md) | Level zones: loading, containment test, switching objects on and off (worked example of per-function entries) | ready |
| [files.md](files.md) | File system: file slots and reads, PAK archive lookup, `.stf` bundle loading, gzip/inflate, the game's heap, and the C library's formatted output | started |
| [startup.md](startup.md) | Startup and shutdown subsystems, per-frame timing and fades, the generic resource loader, fonts, text tables, input actions, UI drawing, the meter and slow motion | started |
| [game-data.md](game-data.md) | `GameData.inp`, `Missions.inp`, `Race.inp` loaders, mission and area tables, session records and leaderboards, light sets, traffic lights, the memory card front end | started |
| [system.md](system.md) | File and heap initialisation, the background read queue, codec module loading, render-state setters, pad input, hardware lights and materials | started |
| [states.md](states.md) | The methods of game states S2–S11, world drawing, surfaces, unlocks and frontend loading | started |
| [platform.md](platform.md) | PSP system layer (callbacks, UMD, power, volatile memory, timers), textures and the `.tga` loader, VRAM texture pool | started |
| [gu.md](gu.md) | The PSP graphics library: display-list commands, their bit layouts, and the rendering state the PC renderer must reproduce | started |
| [math.md](math.md) | Vector and matrix maths, sin/cos tables, the PSP save-data dialog wrapper, string-to-float, Bézier patch meshes | started |
| [meshes.md](meshes.md) | Meshes, skin meshes and skins, patch sets, stencil shadow volumes, quaternion helpers | started |
| [anim-audio.md](anim-audio.md) | Animation key sampling and blending; the sound system (banks, channels, streams, mixer, 3D panning) | started |
| [audio-draw.md](audio-draw.md) | Music and speech streams, sound voices and volumes, 2D/3D draw helpers, node hierarchies, frame begin/end, material lists | started |
| [physics.md](physics.md) | Physics front end (init, step, closest-hit queries, rigid-body wrappers), compound shapes driven by character bones, the end of the graphics library and its debug overlay | started |
| [collision.md](collision.md) | The collision world's services, the body base class, relocating loaded collision data, pair/segment handler tables, the pyramid shape | started |
| [collision-pairs.md](collision-pairs.md) | Sweep-and-prune broadphase, contact and joint pools, box/cylinder/wall/ground pair handlers, posed objects and trigger boxes | started |
| [shapes.md](shapes.md) | Ray casts per shape type, the grid-mesh terrain and its ray walk, the rigid body class and its integration, sphere pair handlers, walls, water surface drawing | started |
| [water.md](water.md) | The water shape: a height-field simulation built around the viewer; and the collision world (step, pairs, contacts, ground probes) | started |
| [contacts.md](contacts.md) | Contact solving, trigger shapes, the broadphase pair set, mesh-tree shapes, box and compound ray hits, keyed data containers, camera placement, world streaming slots | started |
| [effects-text.md](effects-text.md) | Landscape section streaming, list helpers, particle effects and emitters, font text drawing, frame timing, geometry tests, the glow list | started |
| [ini-glow-font.md](ini-glow-font.md) | Config trees (`.inp` in place, text `.ini` parser), glows with their fade states, font faces (glyphs, kerning, page materials) | started |
| [models.md](models.md) | The model object and its frame hierarchy: unpack, fix-up, save, the draw queue and per-frame drawing with fades | started |
| [particles.md](particles.md) | The particle handler (pool, buckets, emitters, streaming), model lighting, PVS, the visibility grid, the PAK archive object, palettes | started |
| [grid-chunks.md](grid-chunks.md) | Visibility grids and grid sets, chunk directories, the relocation table, the random number generator, bundle helpers, packed files, record readers | started |
| [view-records.md](view-records.md) | Packed-chunk record accessors, texture sets, animation track building, vertex packing, the view (projection, box test, point projection) | started |
| [movie.md](movie.md) | The movie player's top level, transform nodes, RGB/HSV conversion, effect libraries, model record readers | started |
| [movie-internals.md](movie-internals.md) | Movie display, decode and read threads, A/V sync, vblank events; disc-safe file calls; FPU control; SAS voice wrappers | started |
| [wave-runtime.md](wave-runtime.md) | SAS voice settings, the SDK wave mixer used while paused, the vblank handler, and the C++ runtime (new/delete, static constructors, exceptions, arrays) | started |
| [trivial.md](trivial.md) | Functions that do nothing or only return a fixed number (default class methods), generated by `tools/spec_trivial.py` | ready |
| [engine-m1-assets.md](engine-m1-assets.md) | Milestone 1: engine skeleton and asset library (requirements) | ready |

Subsystem pages, one entry per original function (frontend, vehicles, missions…)
are added as the research side writes them.
