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
2. **One entry per original function.** Every function of the original gets
   its own entry. The entry gives a descriptive name, the inputs and result,
   what it reads and changes, the exact behaviour as pseudo-code, and its
   quirks. The engine implements one function per entry, so calls, order and
   side effects line up with the original as closely as possible. Describe
   the function in terms of its parameters and the data it works on. Leave
   out what the compiler produced (register moves, temporaries, the stack
   frame, `goto`s, loop layout), since it has no observable effect.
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
7. **Provenance.** Each entry names the original function it describes
   (`Original: func_XXXXXXXX`), and each page ends with a "Derived from"
   section for anything else that was studied (data, tests on the original).
   The implementer has no use for either; they document that the two sides
   stayed apart and let `tools/spec_coverage.py` count coverage.

**Complete coverage.** Every one of the original's 6,278 functions gets an
entry, so nothing is summarised away. `tools/spec_coverage.py` reports how
many are covered (`--missing` lists the rest). Pages group the entries of one
subsystem (zones, the game loop, the file system…).

**The trade-off, recorded honestly.** Writing one entry per original function
was a deliberate choice of this project, made for the highest possible
fidelity. It also means the specs follow the original's structure: how its
code is divided into functions and how they call each other. That is closer
to the original than a classic clean room, where the spec only describes
behaviour, and it weakens the argument that the engine is an independent
work. The rules above, especially that no code is ever copied and nothing
the compiler produced is described, keep the specs descriptions rather than
translations. Get legal advice before relying on this to publish.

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
