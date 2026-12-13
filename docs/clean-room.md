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

A spec describes behaviour, data layouts, constants and formulas in plain
language. It never contains code from the original: no assembly, no
decompiled C, and no lightly reworded copy of either.

### Two parts per function: public entry and private pseudo-code

The research side writes two things for every original function:

- **The public entry**, in `docs/specs/<subsystem>.md`. This is everything
  the implementer gets and everything that is published.
- **Pseudo-code snippets**, in `research/pseudo/<subsystem>.md`, under the
  same entry name. They are a working aid for the research side (checking
  the description, testing hypotheses). `research/` is ignored by git: the
  snippets are never committed, never published and **never given to an
  implementer**.

So the engine is written from the public descriptions alone. The public
entry must therefore be precise enough on its own: whatever the snippet
would have told the implementer has to be said in the description.

### Writing the public entry

Each entry has these parts:

- **Name**: a descriptive name of our own (`Zone_Contains`).
- **Original**: a line `Original: func_XXXXXXXX` naming the function it
  describes (provenance and coverage counting; the implementer ignores it).
- **Description**: what the function is for, in one or two sentences.
- **Inputs**: each parameter, its type (width and signedness) and meaning.
- **Output**: the result, its type and meaning, including every special value.
- **Reads / changes**: the globals and fields it reads and writes.
- **Behaviour**: what it does, as numbered steps in plain sentences, in the
  order the original does them.
- **Quirks**: anything odd it does, with a quirk number.

The rules:

1. **Our own vocabulary.** Name things by what they are (`zone`, `object`,
   `player car`). Never use original addresses (except the `Original:`
   line), register names, `D_` labels or the decompiler's variable names.
2. **One entry per original function.** The engine implements one function
   per entry, so calls, order and side effects line up with the original.
   Describe the function in terms of its parameters and the data it works
   on. Leave out what the compiler produced (register moves, temporaries,
   the stack frame, `goto`s, loop layout), since it has no observable effect.
3. **Prose, not code.** Behaviour is written as sentences and numbered
   steps ("2. If the zone follows an entity, take that entity's position
   instead of the one passed in."), or mathematical notation for formulas.
   Never C, C++ or code-like pseudo-code.
4. **Exact where results depend on it.** Mark a step **[exact]** when its
   order or arithmetic decides the result, and say precisely what is
   needed: float grouping and precision, which random number is drawn when,
   the call order, comparison boundaries (`<` versus `<=`), signed versus
   unsigned, integer widths and wrap-around, whether a value is read once
   or again on every pass.
5. **Quirks spelled out.** If the original does something odd, the entry
   says the engine does the same, marked **[quirk Q-NNN]** and listed in
   [specs/quirks.md](specs/quirks.md).
6. **Data layouts as tables.** Byte offsets, sizes and meanings of the data
   the original works with are facts about the data. Give them as tables, as
   in `docs/formats/`.
7. **Provenance.** Each page ends with a "Derived from" section for anything
   else that was studied (data, tests on the original).

**Complete coverage.** Every one of the original's 6,278 functions gets an
entry, so nothing is summarised away. `tools/spec_coverage.py` reports how
many are covered (`--missing` lists the rest). Pages group the entries of one
subsystem (zones, the game loop, the file system…).

**The trade-off, recorded honestly.** Writing one entry per original function
was a deliberate choice of this project, made for the highest possible
fidelity. The pseudo-code snippets stay on the research side, and the
implementer works from the public descriptions only. It also means the specs follow the original's structure: how its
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

They also must not open `research/` (the private pseudo-code), even where a
copy exists on the same machine.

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
