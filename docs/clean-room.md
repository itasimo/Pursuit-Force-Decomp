# Clean-room process

The goal is a new, native PC version of Pursuit Force (Windows and Linux)
whose source code can be published, so that anyone can build the game from
this repository and play it with the data files from **their own copy**.

Code derived from the original executable can't be published: not the split
assembly, not the machine-decompiled drafts, not the hand-decompiled C in
`src/`. So the new engine is written the clean-room way, in two separate
steps.

## 1. Research (specs)

People working on the research side study the original game: the split
assembly, the decompiled C and the running game. They write what they learn as
**specifications** in plain language:

- `docs/formats/`: how the data files are laid out.
- `docs/specs/`: how the game behaves. This covers what happens at boot, how
  the frame loop runs, how a vehicle drives, how missions are scripted and how
  menus work.

A spec describes behaviour, data layouts, constants, formulas and, where
words aren't precise enough, **pseudo-code**. It never contains code from the
original: no assembly, no decompiled C, and no lightly reworded copy of
either.

### Writing pseudo-code

Pseudo-code in a spec states *what* must happen, precisely enough to
reproduce the original bit for bit. It must not be a translation of *how* the
original's code is written. The rules:

1. **The spec's own vocabulary.** Name things by what they are (`zone`,
   `object`, `player car`). Never use original addresses, register names,
   `func_`/`D_` labels or the decompiler's variable names.
2. **Organised by behaviour.** Write one procedure per thing the game does.
   Merge or split the original's functions as clarity needs. Don't mirror its
   helper functions, temporary variables, loop shapes, `goto`s or anything
   else the compiler produced.
3. **Neutral notation.** Write indented pseudo-code (`for each object in
   zone.objects:`) or mathematical notation, not C or C++ that would compile.
4. **Exact where results depend on it.** Mark a step **[exact]** when its
   order or arithmetic decides the result: float expressions with the exact
   grouping and precision, which random number is drawn when, the update
   order, comparison boundaries (`<` versus `<=`), integer widths and
   wrap-around. Everywhere else, describe the result and leave the
   implementer free.
5. **Quirks spelled out.** If the original does something odd, the
   pseudo-code does the same odd thing, marked **[quirk Q-NNN]** and listed
   in [specs/quirks.md](specs/quirks.md).
6. **Data layouts as tables.** Byte offsets, sizes and meanings of the data
   the original works with are facts about the data. Give them as tables, as
   in `docs/formats/`.
7. **Provenance at the end.** Each page ends with a "Derived from" section
   listing what the research side studied: functions by address, and tests
   on the original. The implementer has no use for it; it documents that
   the two sides stayed apart.

**Complete coverage.** The specs together cover the exact behaviour of every
function of the original, bugs included: nothing is summarised away. Small
helpers (accessors, vector maths, constructors, locking wrappers) don't get
pages of their own; their effects are written into the procedures that use
them. To make sure nothing is missed, every function a page describes is
listed in its "Derived from" section, and `tools/spec_coverage.py` reports how
many of the 6,278 functions are covered (`--missing` lists the rest).

A useful test for any spec: someone could have written it from careful
experiments on the running game plus the data formats, without ever seeing
the code. The code just made the work faster and the details exact.

[specs/zones.md](specs/zones.md) is a worked example.

## 2. Implementation (engine)

People working on the implementation side write the engine in `engine/` from
the specs alone. They **must not** open:

- `asm/`, `bin/`, `build/` (split code, machine-decompiled drafts)
- `src/`, `include/` (decompiled C and its headers)
- `config/` and `tools/` other than as listed in a spec
- the original executable (`baserom/`, `EBOOT.BIN`) or any disassembly of it

They may use:

- `docs/formats/` and `docs/specs/`
- the game's data files from their own copy (for testing)
- public documentation (file format standards, SDL, OpenGL and so on) and
  open-source libraries with compatible licences

If a spec is unclear or missing something, the implementer asks for the spec
to be fixed (an issue or a note in the spec) instead of looking at the
original.

## Fidelity: the original's bugs carry over

The engine reproduces the original game, **including its bugs and quirks**, as
closely as a raw decompilation would. A glitch players know, an exploit, a
physics oddity, a menu that misbehaves in a corner case or an off-by-one in a
timer are all part of the game, and the engine keeps them.

- Specs describe what the original *does*, not what it was meant to do. Each
  known bug or quirk gets a **"Original quirk"** note saying exactly what
  happens and under which conditions, so it can be reproduced. The list of all
  of them is in [specs/quirks.md](specs/quirks.md).
- The engine implements quirks exactly as specified. Each one is marked in the
  code with a comment naming its spec section. A fix may exist only behind an
  explicit option that is **off** by default.
- Things a rewrite normally lets slide must match the original: float
  precision and order of operations, integer wrap-around, the order in which
  objects are updated, random number generation, frame timing, and what
  happens with out-of-range data. The rules are in
  [specs/fidelity.md](specs/fidelity.md).
- When the engine and the original disagree, the original is right unless a
  spec says the difference is intended (for example a PC display resolution).

## Who did what

Changes to `engine/` record in their commit message which spec pages they
implement. Spec pages record what they were derived from (which functions,
which experiments). Keeping the two sides apart, and documented, is what makes
the engine a clean-room work.
