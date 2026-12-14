# Fidelity rules

The engine must behave like the original game, bugs included
([../clean-room.md](../clean-room.md#fidelity-the-originals-bugs-carry-over)).
This page lists the low-level rules that make that possible: where a
straightforward C++ rewrite would quietly behave differently from the PSP
original. Every behaviour page relies on these rules.

Points marked **(to verify)** are what the research side expects; they still
need confirming with tests on the original and are then updated here.

## Floating point

The original computes in IEEE-754 **single precision** (32-bit `float`). The
PSP's FPU has no double-precision hardware, and the game's own code uses
`float` throughout.

- Use `float` for every game value the original keeps as a float. Never let
  intermediate results widen to `double`: no `double` literals (write `0.5f`),
  and no `<cmath>` overloads that return `double`.
- Keep the operation order the spec gives. `(a + b) + c` and `a + (b + c)`
  differ in float, and over many frames the difference becomes visible (a car
  ends up somewhere else).
- Compile without fused multiply-add and without "fast math":
  `-ffp-contract=off -fno-fast-math` on GCC/Clang, `/fp:strict` on MSVC. The
  PSP FPU has no fused multiply-add for game code, so fusing changes results.
- Denormal (very small) numbers: the PSP FPU treats them as zero **(to
  verify)**. If confirmed, the engine sets flush-to-zero / denormals-are-zero
  mode on the CPU at startup. The game reads and writes the FPU control
  register (`Fpu_GetControl` / `Fpu_SetControl`, [movie-internals.md](movie-internals.md));
  its value at start-up, which includes the flush-to-zero bit, has not been
  read yet. Read it on the running game (debugger) before deciding.
- Float to integer conversion: the PSP truncates toward zero, and an
  out-of-range or NaN value gives a fixed result (`0x7FFFFFFF` or
  `0x80000000`, **to verify**). C++ leaves this undefined, so the engine uses
  one helper function that returns exactly what the PSP returns.
- Square roots, sines, cosines, reciprocals and similar functions: where the
  original uses the PSP's vector unit (VFPU), those instructions are
  approximations, not the exact values `std::sin` gives. The spec for each
  such use states which approximation applies. The engine implements it in
  one module (`vfpu`), checked bit for bit against results measured on the
  original, never with `std::` math.

## Integers

- 32-bit integers wrap around on overflow in the original. In C++, signed
  overflow is undefined, so do wrapping arithmetic through unsigned types or
  helper functions wherever a spec says a value can overflow (timers, scores,
  counters).
- Variable shifts use only the low 5 bits of the shift amount (`x << 33` is
  `x << 1`). In C++ a shift of 32 or more is undefined, so use a helper.
- Division by zero does not trap on the PSP: the game carries on with a
  junk quotient. The value it gets is **(to verify)**. The engine's division
  helper returns that same value where a spec says it can happen.
- Byte and halfword values are sign- or zero-extended exactly as the spec
  says. Signedness mistakes are a classic source of wrong behaviour.

## Memory the original reads without setting

Some original bugs read memory that was never written: a field the
constructor forgot, or an entry past the end of a table. The original then
sees whatever happens to be there:

- The game's heap allocator fills fresh blocks with a pattern (`0xBC` bytes
  have been seen in an unset object pointer) **(to verify)**.
- Reading past the end of a table reads whatever data follows it in the
  original's memory layout.

For each such bug, the quirk entry states **the value the original actually
gets**, and the engine supplies that value explicitly. The engine itself
never reads uninitialised memory: that would be non-deterministic on a PC.

## Order and timing

- **Update order:** objects are updated, collided and drawn in the order the
  spec gives (for example list insertion order). Changing the order changes
  who wins a collision or which sound plays.
- **Sorting:** where the original sorts, the spec names the algorithm,
  including how equal keys end up ordered. `std::sort` is not stable, so it
  can't be used unless equal keys can't occur.
- **Random numbers:** the engine uses the original's generator: same
  algorithm, same seed, and drawn at the same points in the frame. One extra
  call shifts everything after it.
- **Frame timing:** the game logic runs at the original's tick rate. Whether
  the original slows down when a frame takes too long, or takes the elapsed
  time into account, is in the frame-loop spec. The engine copies that
  behaviour; it never just multiplies by a real-time delta of its own.
- **Input:** buttons are read at the same point in the frame as in the
  original, so input lag and the frame a press registers on match.

## Data handling

- Read every field the way the original reads it: the same width, the same
  sign, and the same bits ignored. For example, if the game masks a value to
  8 bits, so does the engine, even if the file stores 16.
- When a data file holds something the original handles oddly (a negative
  count, an index out of range), the engine does what the original does, as
  stated in the format or behaviour spec. A generic "reject the file" isn't
  faithful.

## What may differ

These are platform differences, not game behaviour:

- the display resolution and aspect ratio, upscaling, and the window;
- audio output devices and video drivers;
- loading speed;
- where saves are stored. Their contents are a separate question, for a save
  spec.

Every other difference is a bug in the engine.
