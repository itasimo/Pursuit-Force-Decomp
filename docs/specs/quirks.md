# Original quirks

Every known bug or oddity of the original game that the engine must
reproduce ([../clean-room.md](../clean-room.md#fidelity-the-originals-bugs-carry-over)).
Each entry links to the spec section that defines it in full.

Entry format:

- **ID**: Q-NNN.
- **Where**: the spec page and section.
- **What happens**: what the player or the data sees, and the exact
  conditions that trigger it.
- **Exact behaviour**: values, timing, the order of events. Enough to
  reproduce it.
- **Applies to the PC engine**: yes, or no for things tied to PSP hardware or
  firmware.
- **Evidence**: how the research side established it (a test on the
  original, or the analysis it came from, described in words).

| ID | Where | What happens | Applies |
|----|-------|--------------|---------|
| Q-001 | boot | When the game loads one of its PSP modules (`sceKernelLoadModule`), one field of the loading options is never set, so the firmware receives whatever was on the stack. The firmware ignores it. | no (PSP firmware only) |
| Q-002 | [zones.md](zones.md#quirks) | Loading a level without a valid zone chunk keeps the previous level's zone table. | yes |
| Q-003 | [zones.md](zones.md#quirks) | A zone that follows an entity measures from the entity's position to its stored centre and ignores the position asked about. | yes |
| Q-004 | [zones.md](zones.md#quirks) | Deactivating a zone switches off every object, even ones already off. | yes |
| Q-005 | [game-loop.md](game-loop.md#quirks) | Each state's "extra ticks" loop exists but the counter is never changed from 0 (to verify). | yes |

New entries are added as the behaviour specs are written.
