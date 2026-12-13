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
| [engine-m1-assets.md](engine-m1-assets.md) | Milestone 1: engine skeleton and asset library (requirements) | ready |

Subsystem pages, one entry per original function (frontend, vehicles, missions…)
are added as the research side writes them.
