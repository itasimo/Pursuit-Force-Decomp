# System: start-up, read queue, render state, input, lights and materials

The low-level services that sit next to the file layer and the heap of
[files.md](files.md): the start-up of the file layer (`File_Init`), the
heap (`Heap_Init`) and the graphics device (`Render_Init`), the device
selection, a queue of background sector reads, loading the PSP's codec
modules, saving a gallery picture, the render-state setters the game uses
everywhere, the pad, the four hardware lights and the material record that
sets colour, blending and texture state before a mesh is drawn. One entry
per original function; *when* the game calls them belongs to the pages of
their callers. Names and tables of [files.md](files.md) (file slots, read
requests, `deviceMode`, `baseFolder`, `errorCallback`, block descriptors,
`spareList`, `firstFree`, `bytesInUse`…) are used here unchanged.

## Data

All integers are little-endian. Colours are 32-bit words in the PSP's
order: bits 0–7 red, 8–15 green, 16–23 blue, 24–31 alpha.

### Platform notes (what the PC engine replaces)

| PSP mechanism | Platform-neutral meaning used on this page |
|---------------|---------------------------------------------|
| the PSP graphics library (`Gu_…?` operations below) | the engine's renderer; it must keep the same state values and the same order of state changes |
| raw display-list words written by the game (table below) | render-state changes recorded in the frame's command list; the engine records the same changes (compiled material lists stored in data files contain these words, so the engine must understand them) |
| UMD drive status, activate, wait for drive state | nothing to do on PC: the medium is present and ready |
| loading and starting a PSP module (`.prx`) | nothing to do on PC (codecs are linked into the engine) |
| reading the pad buffer | read the current controller state into the PSP button bits and two stick bytes |
| VBlank sub-interrupt handler | a function the engine calls once per displayed frame |
| directories and files on the memory stick | ordinary folders and files in the engine's save folder |

### Graphics library operations (outside this page)

The original links the PSP SDK's graphics library. These operations are
referred to by provisional names; their effect is the standard one.

| Name | Effect |
|------|--------|
| `Gu_Init?` | start the graphics library |
| `Gu_Start?(kind, buffer, size)` | start recording a command list into `buffer` (kind 0: immediate list, 1: list to be called) |
| `Gu_Finish?`, `Gu_Sync?(0, 0)` | end the list; wait until the GPU has executed it |
| `Gu_SwapBuffers?` | show the frame just drawn; returns the new draw buffer address |
| `Gu_Display?(on)` | turn the display on |
| `Gu_SetCallback?(4, function)` | set the "list finished" callback |
| `Gu_DrawBuffer?(format, address, width)`, `Gu_DispBuffer?(w, h, address, width)`, `Gu_DepthBuffer?(address, width)` | place the colour, display and depth buffers in video memory (addresses are offsets into video memory; width in pixels) |
| `Gu_Scissor?(x, y, width, height)` | scissor rectangle; stored as inclusive corners x + width − 1, y + height − 1 (see [gu.md](gu.md)) |
| `Gu_Viewport?(cx, cy, w, h)` | viewport centred at (`cx`, `cy`) in the 4096×4096 drawing space, `w`×`h` pixels |
| `Gu_Offset?(x, y)` | top-left of the screen in the drawing space |
| `Gu_DepthRange?(near, far)` | depth range |
| `Gu_Enable(state)`, `Gu_Disable(state)` | states: 0 alpha test, 1 depth test, 2 scissor test, 4 blending, 7 fog, 8 clip planes, 11–14 lights 0–3, 21 fragment colour doubling |
| `Gu_ClearColor?`, `Gu_ClearDepth?`, `Gu_ClearStencil?`, `Gu_Clear(flags)` | clear values; clear with flags (0x17 = colour, stencil, depth, fast) |
| `Gu_Ambient?(colour)` | ambient light colour and alpha |
| `Gu_Color(colour)` | material colour for all components |
| `Gu_ShadeModel?(mode)` | 1 = smooth shading |
| `Gu_DepthFunc?(f)`, `Gu_DepthMask?(m)` | depth test function; `m` = 1 disables depth writes |
| `Gu_StencilFunc?(f, ref, mask)`, `Gu_StencilOp?(fail, zfail, zpass)` | stencil test |
| `Gu_AlphaFunc?(f, ref, mask)` | alpha test |
| `Gu_BlendFunc?(op, src, dst, fixA, fixB)` | blending |
| `Gu_Fog?(near, far, colour)` | fog |
| `Gu_Specular?(power)` | specular power (float) |
| `Gu_Light?(index, type, components, direction)` | light `index` (type 0 = directional; components 2 = diffuse, 6 = diffuse and specular) |
| `Gu_LightColor?(index, component, colour)` | component 1 ambient, 2 diffuse, 4 specular |
| `Gu_LightMode?(m)` | 1 = separate specular colour |
| `Gu_ListPosition()` / `Gu_SetListPosition(p)` | read / set the address where the next command word of the current list goes |

Comparison functions use the PSP numbering: 0 never, 1 always, 2 equal,
3 not equal, 4 less, 5 less or equal, 6 greater, 7 greater or equal.
Blend operation 0 is add; blend factors 2 = source alpha, 3 = one minus
source alpha.

### Display-list words written directly

A word is the command in bits 24–31 and the argument in bits 0–23.

| Command | Argument | Meaning |
|---------|----------|---------|
| 0x0A | address bits 0–23 | call the list at that address |
| 0x10 | address bits 24–27, placed in bits 16–19 | base for the next call |
| 0x17 | 0 or 1 | lighting on/off |
| 0x18–0x1B | 0 or 1 | light 0–3 on/off |
| 0x1E | 0 or 1 | texturing on/off |
| 0x21 | 1 | blending on |
| 0x4A, 0x4B | 0 | texture offset U, V = 0 |
| 0x53 | 7 | the vertex colour feeds ambient, diffuse and specular |
| 0x55, 0x56 | colour bits 0–23 | material ambient colour, material diffuse colour |
| 0x57 | colour bits 0–23 | material specular colour |
| 0x58 | alpha (0–255) | material ambient alpha |
| 0x5B | the float's top 24 bits | specular power |
| 0x5C, 0x5D | colour bits 0–23 / alpha | ambient light colour / alpha |
| 0x5F | 0 or 1 | light 0 components: 0 diffuse, 1 diffuse and specular (type directional) |
| 0xDF | src \| dst << 4 \| op << 8 | blend function |
| 0xE0, 0xE1 | colour bits 0–23 | blend fixed colours A, B |

### Render globals

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| renderReady | u8 | 0 | set to 1 by `Render_Init` |
| ambientAlpha | u8 | 0xFF | the alpha `Render_SetAmbientAlpha` last set (read by other pages) |
| lastSwap | u32 | 0 | result of the last `Gu_SwapBuffers?` in `Render_Init` |
| immediateLists | ptr[2] | | two 0x1000-byte list buffers |
| immediateListSize | u32 | | 0x1000 |
| frameLists | ptr[2] | | two list buffers for the frame's main list |
| frameListSize | u32 | | size of each frame list (startup passes 0x20000) |
| frameListIndex | s32 | | which frame list is being recorded (0 at start; flipped elsewhere) |
| screenWidth, screenHeight | s32 | | 480, 272 |
| screenWidth2, screenHeight2 | s32 | | 480, 272 (a second copy) |
| offsetX, offsetY | s32 | | 0x710, 0x778 |
| shadeModel | s32 | | 1 |
| fogNear, fogFar | f32 | | 0.0, 1.0 |
| fogColour | u32 | | 0xFFFFFFFF |
| fogOn | u8 | | 0 |
| depthFunc | s32 | | 7 |
| depthWrite | u8 | | 1 |
| clipPlanesOn | u8 | | 0 |
| blendOn | u8 | | 0 |
| frameListStarted | u8 | | 1 |
| stencilFunc, stencilRef, stencilMask | s32, u8, u8 | | 1, 0, 0 |
| stencilFail, stencilZFail, stencilZPass | s32 ×3 | | 0, 0, 0 |
| alphaFunc, alphaRef, alphaMask | s32, u8, u8 | | 6, 0, 0xFF |
| blendOp, blendSrc, blendDst, blendFixA, blendFixB | s32 ×5 | | 0, 2, 3, 0, 0 |
| currentCamera | ptr | | the camera last given to `Render_SetCamera` |
| defaultCamera | camera record | | set up by `Camera_Init?` in `Render_Init` |
| viewportX, viewportY | s16, s16 | | the camera viewport's first two fields |
| unusedFlagA | u8 | | cleared by `Sys_ClearUnusedFlagA`; nothing reads it |

Camera fields used on this page (the camera record belongs to another
page): 0xCC, 0xD0, 0xD4, 0xD8 (s32 viewport x, y, width, height;
`Camera_Init?` sets 0, 0, 480, 272), 0xDC (s32 clear depth), 0xE0 (u32
clear colour).

### Read queue

`File_Init` creates a queue of background reads in heap memory, with a
fixed capacity (startup passes 32). Entries are 0x2C bytes:

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | slot | the file slot to read from |
| 0x04 | ptr | buffer | destination |
| 0x08 | u32 | firstSector | |
| 0x0C | u32 | sectorCount | |
| 0x10 | s32 | state | 0 waiting, 1 reading, 2 finished / free, 3 cancelled |
| 0x14 | function | simpleCallback | called with (userB); the add functions always set it to none |
| 0x18 | function | pairCallback | called with (userA, userB) |
| 0x1C | function | fullCallback | called with (userA, userB, buffer, sectorCount) |
| 0x20 | u32 | userA | caller's value; also the key for `FileQueue_Cancel` |
| 0x24 | u32 | userB | caller's value |
| 0x28 | u32 | — | copied along, never used |

| Name | Type | Meaning |
|------|------|---------|
| queue | ptr | the entries (capacity × 0x2C bytes) |
| queueCapacity | u32 | number of entries |
| queueCount | u32 | live entries; they occupy indices 0 to queueCount − 1, the one being read is always entry 0 |
| fileSystemReady | u8 | 1 between `File_Init` and `File_Shutdown` |

Other file-layer globals (`deviceMode` initial 0, the 16 slots, the 32
read requests, `baseFolder`, `errorCallback`) are those of
[files.md](files.md).

### Heap set-up globals

In addition to the heap globals of [files.md](files.md):

| Name | Type | Meaning |
|------|------|---------|
| descriptorPool | ptr | the descriptors, 0x14 bytes each, from the system allocator |
| descriptorCount | u32 | number of descriptors |
| heapArea | ptr | the managed memory, from the system allocator |
| heapSize | u32 | its size in bytes |

Startup (outside this page) calls `Heap_Init(21994 × 1024 − 0x2000,
0x400, 2)`: 22,513,664 bytes, 1024 descriptors, fill mode on. The 21994 is
the PSP heap-size setting of the executable (in KiB).

### Input globals

| Name | Type | Meaning |
|------|------|---------|
| buttons | u32 | PSP button bits held in the last sample |
| prevButtons | u32 | `buttons` before the last `Input_Update` |
| stickX, stickY | u8, u8 | analogue stick, 0–255, 128 at rest (in theory) |
| prevStickX, prevStickY | u8, u8 | the previous values |
| unusedFlagB | u8 | set/cleared by `Sys_SetUnusedFlagB` / `Sys_ClearUnusedFlagB`; nothing reads it |

PSP button bits: 0x0001 select, 0x0008 start, 0x0010 up, 0x0020 right,
0x0040 down, 0x0080 left, 0x0100 L, 0x0200 R, 0x1000 triangle,
0x2000 circle, 0x4000 cross, 0x8000 square.

### Lights

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| lightingOn | u8 | | last value given to `Lighting_Enable` |
| ambient | u32 | | ambient light colour (0xFF404040 after `Lights_Init`) |
| specularPower | f32 | | 24.0 |
| lightSlots | ptr[4] | | the light object for hardware lights 0–3, or none |
| lightOn | u32[4] | 0 | 1 if `Lights_Apply` switched that light on |
| savedAmbientRGB, savedAmbientAlpha | u32, u32 | 0 | ambient as last applied, split |

Light object (at least 0x2C bytes):

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | s32 | index | hardware light it was last applied to |
| 0x04 | u32 | diffuse | diffuse colour |
| 0x08 | u32 | specular | specular colour |
| 0x0C | u8 | enabled | |
| 0x0D | u8 | specularOn | |
| 0x0E | u8 | separateSpecular | |
| 0x0F | u8 | changed | set by every setter; cleared by `Light_Apply` |
| 0x10 | u32 | — | set to 0 by `Light_Construct` |
| 0x14 | ptr | methods | method table; its only method (third slot) is "apply to hardware light *i*" = `Light_Apply` |
| 0x20 | f32[3] | direction | direction the light shines towards |

A method slot is 8 bytes: an s16 adjustment added to the object's address
before the call, two unused bytes, then the function. The light table's
adjustment is 0.

### Materials

Material record (0x3C bytes):

| Offset | Type | Field | Meaning |
|--------|------|-------|---------|
| 0x00 | ptr | texture | texture record or none. In saved data: 0xFF000000 + index into a texture table, or an offset |
| 0x04 | u32 | colour | material colour (ambient and diffuse) and alpha |
| 0x08 | u32 | — | initial 0xFF000000; not used on this page |
| 0x0C | u32 | — | initial 0xFFFFFFFF; not used on this page |
| 0x10 | u8 | — | 7 after init and load; not used on this page |
| 0x11 | u8 | flags | bit 1: specular |
| 0x14 | u8 | — | initial 1 |
| 0x15, 0x16, 0x17 | u8 ×3 | blendOp, blendSrc, blendDst | initial 0, 2, 3 |
| 0x18, 0x1C | u32 ×2 | blendFixA, blendFixB | |
| 0x20 | ptr | extra | a pointer relocated on load (its target is not used on this page) |
| 0x24 | u8 | specularStrength | |
| 0x25 | u8 | shininess | |
| 0x26 | u8 | — | |
| 0x27 | u8 | — | copy of the global `materialByte` at init and load |
| 0x28 | ptr | list | a compiled command list (heap memory) or none |
| 0x2C | u8 | effectMode | 0 none; 1 or 2 (see `Material_SetupTexEffect`) |
| 0x2D–0x32 | u8 ×6 | effect parameters | |
| 0x34, 0x38 | f32 ×2 | effect parameters | |

Texture record fields used: 0x04 (pointer; decides the compiled list size,
outside this page), 0x0C and 0x0E (u16 width and height).

| Name | Type | Initial | Meaning |
|------|------|---------|---------|
| materialsOn | u8 | 1 | 0: `Material_Emit` does nothing |
| materialsReady | u8 | 0 | 1 between `Materials_Init` and `Materials_Shutdown` |
| currentMaterial | ptr | none | the material last emitted |
| materialClock | f32 | 0.0 | advanced by `Materials_AdvanceClock` (read by the effect code, outside this page) |
| specularScale | u8 | 0xFF | multiplies `specularStrength` |
| materialByte | u8 | 0 | copied into material byte 0x27 |
| texOffsetDirty | u8 | 0 | set by the effect code (outside); makes `Material_Emit` reset the texture offset |
| defaultMaterial | material | | |

## Functions

### Render_SetCamera (camera, clear)

Original: func_089A8130

- **Description:** makes a camera current and sets the viewport, depth
  range and scissor from it.
- **Inputs:** `camera`, a camera record or none; `clear`, u8 (non-zero:
  clear the screen as well).
- **Output:** none.
- **Reads / changes:** `currentCamera`, `viewportX`, `viewportY`; graphics
  state.
- **Behaviour:**
  1. If `camera` is none, set `currentCamera` to `defaultCamera`;
     otherwise to `camera`. Let `vp` be the four viewport fields (0xCC…)
     of `currentCamera`.
  2. `Gu_Viewport?(vp.x + 2048, vp.y + 2048, vp.width, vp.height)`.
  3. `Gu_DepthRange?(0x7FFF, 0)`.
  4. `Gu_Scissor?(vp.x, vp.y, vp.width, vp.height)`; `Gu_Enable(2)`.
  5. Store the low 16 bits of `vp.x` and `vp.y` in `viewportX`,
     `viewportY`.
  6. If `clear` is non-zero, call `Render_ClearScreen`.
  7. Call `Camera_Apply?(camera)` with the **argument** as passed, even
     when it was none. **[quirk Q-309]**

### Render_ClearScreen ()

Original: func_089A820C

- **Description:** clears colour, stencil and depth with the current
  camera's clear values.
- **Behaviour:**
  1. `Gu_ClearDepth?(currentCamera.clearDepth)`,
     `Gu_ClearColor?(currentCamera.clearColour)`, `Gu_Clear(0x17)`.

### Render_SetDepthFunc (function)

Original: func_089A824C

- **Behaviour:**
  1. Store `function` in `depthFunc`; `Gu_DepthFunc?(function)`.

### Render_SetDepthWrite (on)

Original: func_089A826C

- **Inputs:** `on`, u8.
- **Behaviour:**
  1. Store `on` in `depthWrite`.
  2. If it is non-zero, `Gu_DepthMask?(0)` (writes on); else
     `Gu_DepthMask?(1)`.

### Render_SetAlphaTest (function, ref, mask)

Original: func_089A82A8

- **Inputs:** `function`, s32; `ref`, `mask`, u8.
- **Behaviour:**
  1. Store the three in `alphaFunc`, `alphaRef`, `alphaMask`.
  2. `Gu_AlphaFunc?(alphaFunc, alphaRef, alphaMask)` with the stored
     values.
  3. `Gu_Enable(0)`: the alpha test is always switched on.

### Render_SetBlendFunc (op, src, dst, fixA, fixB)

Original: func_089A82E8

- **Behaviour:**
  1. Store the five values in `blendOp`…`blendFixB`;
     `Gu_BlendFunc?(op, src, dst, fixA, fixB)`. Blending is not switched
     on.

### Render_SetBlend (on)

Original: func_089A8328

- **Behaviour:**
  1. Store `on` (u8) in `blendOn`. If non-zero `Gu_Enable(4)`, else
     `Gu_Disable(4)`.

### Render_SetAlphaRef (ref)

Original: func_089A8364

- **Behaviour:**
  1. Store `ref` (u8) in `alphaRef`; `Gu_AlphaFunc?(alphaFunc, alphaRef,
     alphaMask)`. The test is not switched on here.

### Render_SetFogNear (near)

Original: func_089A8398

- **Inputs:** `near`, f32.
- **Behaviour:**
  1. Store it in `fogNear`; `Gu_Fog?(fogNear, fogFar, fogColour)`.

### Render_SetFogFar (far)

Original: func_089A83C8

- **Behaviour:**
  1. Store `far` (f32) in `fogFar`; `Gu_Fog?(fogNear, far, fogColour)`.

### Render_SetFogColour (colour)

Original: func_089A83FC

- **Behaviour:**
  1. Store `colour` in `fogColour`; `Gu_Fog?(fogNear, fogFar, colour)`.

### Render_SetFog (on)

Original: func_089A842C

- **Behaviour:**
  1. Store `on` (u8) in `fogOn`. If non-zero `Gu_Enable(7)`, else
     `Gu_Disable(7)`.

### Render_SetClipPlanes (on)

Original: func_089A8468

- **Behaviour:**
  1. Store `on` (u8) in `clipPlanesOn`. If non-zero `Gu_Enable(8)`, else
     `Gu_Disable(8)`.

### Render_SetVblankHandler (handler, endFrame)

Original: func_089A84A4

- **Description:** installs a function to be called at every vertical
  blank.
- **Inputs:** `handler`, a function or none; `endFrame`, u8.
- **Behaviour:**
  1. If `endFrame` is non-zero, call `Render_EndFrame?(1)` first.
  2. Install `handler` as the per-frame handler number 0 (none removes
     it; `Platform_SetVblankHandler?(0, handler, 0)`).

### Render_ClearVblankHandler ()

Original: func_089A84E4

- **Behaviour:**
  1. Remove per-frame handler number 0
     (`Platform_SetVblankHandler?(0, none, 0)`).

### Render_SetAmbientAlpha (alpha)

Original: func_089A8508

- **Inputs:** `alpha`, u8.
- **Behaviour:**
  1. Store `alpha` in `ambientAlpha`.
  2. `Lights_SetAmbient((ambient AND 0x00FFFFFF) OR (alpha << 24))`.

### Render_Init (width, height, frameListBytes, pixelFormat)

Original: func_089A8548

- **Description:** starts the graphics device, sets every render state to
  its start value and shows two cleared frames.
- **Inputs:** `width`, `height`: not used (startup passes 480, 272)
  **[quirk Q-311]**; `frameListBytes`, u32 (startup: 0x20000);
  `pixelFormat`, s32 (startup: 3 = 32-bit colour; 1 = 16-bit 5551).
- **Output:** none.
- **Reads / changes:** all render globals; allocates heap memory.
- **Behaviour:**
  1. `renderReady` = 1. Ask the system for the video memory address (the
     result is not used).
  2. `immediateListSize` = 0x1000, `frameListSize` = `frameListBytes`.
  3. Allocate, in this order, with `Heap_Alloc(0x40, …)`:
     `immediateLists[0]` and `[1]` (`immediateListSize` bytes each), then
     `frameLists[0]` and `[1]` (`frameListSize` bytes each). Not checked.
  4. `frameListIndex` = 0. `Gu_Init?()`. `Gu_Start?(0,
     immediateLists[0], immediateListSize)`.
  5. `screenWidth` = `screenWidth2` = 480; `screenHeight` =
     `screenHeight2` = 272.
  6. `Gu_DrawBuffer?(pixelFormat, 0, 512)`. If `pixelFormat` is 1:
     `Gu_DispBuffer?(480, 272, 0x44000, 512)` and
     `Gu_DepthBuffer?(0x88000, 512)`; otherwise
     `Gu_DispBuffer?(480, 272, 0x88000, 512)` and
     `Gu_DepthBuffer?(0x110000, 512)`.
  7. `Gu_Scissor?(0, 0, 480, 272)`; `Gu_Enable(2)`.
  8. `Render_SetClipPlanes(0)`.
  9. `Gu_ClearColor?(0xFF000000)`, `Gu_ClearDepth?(0)`,
     `Gu_ClearStencil?(0)`, `Gu_Clear(0x17)`.
  10. `Gu_Ambient?(0xFF808080)`, `Gu_Color(0xFFFFFFFF)`.
  11. `offsetX` = 0x710, `offsetY` = 0x778; `Gu_Offset?(offsetX,
      offsetY)`.
  12. `shadeModel` = 1; `Gu_ShadeModel?(1)`.
  13. `fogNear` = 0.0, `fogColour` = 0xFFFFFFFF, `depthFunc` = 7,
      `fogOn` = 0, `fogFar` = 1.0 (fog itself is not sent or switched);
      `Gu_DepthFunc?(7)`.
  14. `depthWrite` = 1 (no mask is sent); `Gu_Enable(1)`.
  15. `stencilFunc` = 1, `stencilRef` = 0, `stencilMask` = 0;
      `Gu_StencilFunc?(1, 0, 0)`. `stencilFail` = `stencilZFail` =
      `stencilZPass` = 0; `Gu_StencilOp?(0, 0, 0)`.
  16. `alphaFunc` = 6, `alphaRef` = 0, `alphaMask` = 0xFF;
      `Gu_Enable(0)`; `Gu_Enable(21)` (fragment colour doubling: the
      final colour is doubled, for the whole game); `Gu_AlphaFunc?(6, 0,
      0xFF)`.
  17. `blendOp` = 0, `blendSrc` = 2, `blendDst` = 3, `blendFixA` =
      `blendFixB` = 0; `Gu_BlendFunc?(0, 2, 3, 0, 0)`. `blendOn` = 0;
      `Gu_Disable(4)`.
  18. `Camera_Init?(defaultCamera)`; `Render_SetCamera(defaultCamera, 1)`.
  19. `Gu_Finish?`, `Gu_Sync?(0, 0)`, wait for the vertical blank,
      `lastSwap` = `Gu_SwapBuffers?()`.
  20. `Gu_Start?(0, immediateLists[1], immediateListSize)`;
      `Gu_Clear(0x17)`; `Gu_Finish?`, `Gu_Sync?(0, 0)`, wait for the
      vertical blank, `lastSwap` = `Gu_SwapBuffers?()`.
  21. `Gu_Display?(1)`. Write back the data cache (nothing on PC).
  22. `Gu_Start?(1, frameLists[frameListIndex], frameListSize)`: the
      first frame's list is being recorded from here on.
  23. `frameListStarted` = 1. `Gu_SetCallback?(4, a function that does
      nothing)`.

### Sys_ClearUnusedFlagA ()

Original: func_089A899C

- **Description:** clears a byte nothing reads. No caller was found.
- **Behaviour:**
  1. Set `unusedFlagA` to 0.

### FileQueue_Compact ()

Original: func_089A89C0

- **Description:** moves the waiting and running entries of the read
  queue to the front, in order, and marks the rest free.
- **Reads / changes:** `queue`, `queueCount`.
- **Behaviour:**
  1. `n` = 0. **[exact]** For each index `i` from 0 while `i` is below
     `queueCapacity` (unsigned, re-read every pass): if entry `i`'s state
     is 0 or 1, copy its 0x2C bytes to entry `n` (word by word; `n` ≤ `i`)
     and add 1 to `n`. Entries in state 2 or 3 are dropped. All
     entries are scanned, not only the first `queueCount`.
  2. `queueCount` = `n`.
  3. **[exact]** Starting at index `n`, while the index is below
     `queueCapacity` (re-read): set that entry's state to 2, then add **2**
     to the index. So only entries `n`, `n` + 2, `n` + 4… are marked
     free; entries `n` + 1, `n` + 3… keep their old contents.
     **[quirk Q-300]**

### Module_Load (path, userPartition) -> result

Original: func_089A8ADC

- **Description:** loads and starts a PSP system module
  (`modules_psp/…prx`: sound core, audio codec, ATRAC3plus, video codec,
  MPEG). On PC: do nothing and return 0.
- **Inputs:** `path`, a game file name; `userPartition`, u8 (non-zero:
  memory partition 1, else 2; the game always passes 1).
- **Output:** s32: 0, or the negative error of the load or the start.
- **Behaviour:**
  1. Build the path with `File_BuildPath`. Load the module with options:
     size 0x14, text and data partition 1 if `userPartition` else 2,
     position 0, access 1; one option field is never set
     ([quirk Q-001](quirks.md)).
  2. If the load fails, print `load failed 0x<code>` (format
     `load failed 0x%x\n`) and return the code.
  3. Start the module with no arguments. If that fails, print
     `sceKernelStartModule failed 0x%08x\n` with the code and return it.
  4. Return 0.

### File_Init (queueCapacity)

Original: func_089A8BA8

- **Description:** starts the file layer: read queue, slots, read
  requests, base folder and disc.
- **Inputs:** `queueCapacity`, u32 (startup passes 32).
- **Reads / changes:** prints; `fileSystemReady`, the queue globals, the
  slot and request tables, `baseFolder`, `deviceMode`, `errorCallback`.
- **Behaviour:**
  1. Print, with `Lib_Printf`, an empty line, `*** UMD VERSION`,
     `*** Please ensure correct disc is in drive...` and an empty line
     (each line ends with a newline).
  2. `fileSystemReady` = 1. `queueCapacity` = the argument. `queue` =
     `Mem_Alloc(queueCapacity × 0x2C)` (u32 arithmetic; not checked).
     `queueCount` = 0.
  3. For each index below `queueCapacity` (re-read): state = 2.
  4. For the 16 file slots: `id` = −1, `lastError` = 0.
  5. For the 32 read requests: `slot` = −1.
  6. Copy the empty string into `baseFolder` (`Lib_StrCopy`).
  7. `File_SelectDevice(2)` (the result is not checked).
  8. `errorCallback` = none. (Startup installs `File_ErrorCallback`
     afterwards and copies a fixed folder name of up to 0x104 bytes into
     `baseFolder`; that is outside this page.)

### File_Shutdown ()

Original: func_089A8D04

- **Behaviour:**
  1. `Heap_Free(address of queue)` (which also sets `queue` to 0).
  2. `fileSystemReady` = 0.

### File_SaveGalleryImage (rootFolder, photoFolder, folder, path, data, size) -> result

Original: func_089A95A4

- **Description:** writes a picture file to the memory stick, creating
  its folders first.
- **Inputs:** three folder paths, outermost first; `path`, the file;
  `data`, `size` (u32) the bytes to write.
- **Output:** s32: the open error if the file could not be created; the
  write error if writing failed; otherwise the result of closing (0).
- **Behaviour:**
  1. Create `rootFolder`. If the result is neither 0 nor "already exists"
     (0x80010011), print `sceIoMkdir szPspDir fail`. Go on either way.
  2. Same for `photoFolder` (`sceIoMkdir szPhotosDir fail`) and `folder`
     (`sceIoMkdir szDirectory fail`).
  3. Open `path` for writing, creating it and truncating it, mode 0777.
     If that fails, print `Gallery image open fail!!` and return the
     error.
  4. Print `Opened FD: <handle>` (`%d`).
  5. Write `size` bytes. If the result is negative: print
     `sceIoWrite fail`; close the file; if the error is "no space left"
     (0x8001001C), delete `path`, printing `sceIoRemove fail` if that
     fails; return the write error.
  6. Close the file. If that fails print `sceIoClose fail`. Return the
     close result.

Each message ends with a newline. On PC the folders and file live in the
engine's save folder; "already exists" is not an error.

### FileQueue_Service () -> idle

Original: func_089A974C

- **Description:** called regularly: finishes the running read (calling
  its callbacks) and starts the next one.
- **Output:** u32: 1 or 0 (see the steps).
- **Reads / changes:** the queue; the file slots; starts reads.
- **Behaviour:**
  1. `FileQueue_Compact()`. `result` = 1.
  2. If `deviceMode` is 2 and the disc drive does not report "ready",
     return 0 (never on PC).
  3. If `queueCount` is not 0 and entry 0's state is 1:
     1. If `File_WaitAll(1)` returns 0 (a read is still running),
        `result` = 0.
     2. Otherwise, if the `lastError` of the slot named by entry 0 is not
        0: call `File_HandleError(slot)` (result ignored), restart the
        read with `File_ReadSectorsAsync(entry.slot, entry.firstSector,
        entry.sectorCount, entry.buffer)` and set entry 0's state to 1.
        `result` stays 1. **[quirk Q-302]**
     3. Otherwise the read is complete: set entry 0's state to 2. Then,
        each time reading the field again from **entry 0 of the queue as
        it is now** **[quirk Q-301]**: if `simpleCallback` is set, call it
        with (`userB`); if `pairCallback` is set, call it with (`userA`,
        `userB`); if `fullCallback` is set, call it with (`userA`,
        `userB`, `buffer`, `sectorCount`).
  4. `FileQueue_Compact()`.
  5. If entry 0's state is 0: `result` = 0, start its read with
     `File_ReadSectorsAsync(slot, firstSector, sectorCount, buffer)` and
     set its state to 1.
  6. Return `result`.

### FileQueue_AddRead (slot, firstSector, sectorCount, buffer, callback, userA, userB) -> added

Original: func_089A9928

- **Description:** queues a background read whose completion calls
  `callback(userA, userB)`.
- **Output:** 1 if queued, 0 if the queue is full.
- **Behaviour:**
  1. `FileQueue_Compact()`.
  2. If `queueCount` is not below `queueCapacity` (unsigned), return 0.
  3. Fill entry `queueCount`: slot, state 0, firstSector, sectorCount,
     buffer, simpleCallback none, pairCallback = `callback`, fullCallback
     none, userA, userB. Add 1 to `queueCount`; return 1. The read starts
     in `FileQueue_Service`.

### FileQueue_AddReadFull (slot, firstSector, sectorCount, buffer, callback, userA, userB) -> added

Original: func_089A9B04

- **Description:** as `FileQueue_AddRead`, but `callback` is stored as
  `fullCallback` (called with `userA`, `userB`, `buffer`, `sectorCount`)
  and `pairCallback` is none.

### FileQueue_Cancel (slot, userA)

Original: func_089A9CE0

- **Description:** cancels the queued reads of a slot with a given key.
- **Behaviour:**
  1. For each entry from 0 while the index is below `queueCount`: if its
     `slot` equals `slot` and its `userA` equals `userA`: if its state is
     0, set it to 3 (cancelled); if its state is 1 (being read), clear all
     three callbacks (the read itself goes on).
  2. `FileQueue_Compact()`.

### Name_HasExtension (name, extension) -> 0 or 1

Original: func_089A9EA8

- **Description:** tells whether a name ends with a three-letter
  extension, ignoring case.
- **Output:** 1 if `Lib_StrCaseCmp(name + Lib_StrLength(name) − 3,
  extension)` is 0, else 0.
- **Behaviour:**
  1. Compare the last three characters of `name` with the whole of
     `extension`. A name shorter than three characters is read from
     before its start. **[quirk Q-303]**

### File_SelectDevice (mode) -> ok

Original: func_089A9EEC

- **Description:** chooses where files are read from (`deviceMode`, see
  [files.md](files.md)); mode 2 is the disc.
- **Inputs:** `mode`, s32.
- **Output:** 1, or 0 if the disc could not be mounted.
- **Behaviour:**
  1. If `mode` equals `deviceMode`, return 1.
  2. If `mode` is 2: if no disc is in the drive, wait until one is; mount
     the disc as `disc0:`; if that fails return 0 (`deviceMode`
     unchanged); otherwise wait until the drive is ready. On PC all of
     this succeeds at once.
  3. Any other value is accepted without any check (including 3 and
     negative values). **[quirk Q-312]**
  4. Set `deviceMode` to `mode` and return 1.

### Heap_Init (size, descriptors, flags)

Original: func_089AA05C

- **Description:** creates the game heap: the descriptor pool and one free
  block covering the managed area.
- **Inputs:** `size`, u32 bytes in total; `descriptors`, u32; `flags`,
  u32 (`heapFlags`).
- **Reads / changes:** every heap global.
- **Behaviour:**
  1. `descriptorCount` = `descriptors`; `heapFlags` = `flags`.
  2. `descriptorPool` = `spareList` = `Lib_Malloc?(descriptors × 0x14)`
     (not checked).
  3. **[exact]** For each index `i` from 0 while below `descriptorCount`
     (re-read): descriptor `i`'s prev = descriptor `i` − 1 (none for
     `i` = 0); next = descriptor `i` + 1 if `i` < `descriptorCount` − 1
     (unsigned), else none; start = user = 0; sizeFlags = 0x80000000
     (spare, size 0).
  4. **[exact]** `heapSize` = ((`size` + 3) with the low 2 bits cleared) −
     `descriptors` × 0x14, u32. The pool's size is taken off although
     the pool is allocated separately. **[quirk Q-304]**
  5. `heapArea` = `Lib_Malloc?(heapSize)` (not checked). If `heapFlags`
     bit 1 is set, fill it with 0xBC bytes (`Lib_MemSet`).
  6. Take a descriptor with `Heap_TakeDescriptor` (this sets
     `descriptorsInUse` and its peak to 1). Make it the only block:
     `firstBlock` = it; start = user = `heapArea`; size = `heapSize`
     (bits 0–27) with the free flag; prev = next = none. `lastBlock` =
     `firstFree` = it.
  7. Set `descriptorsInUse`, `bytesInUse`, `peakDescriptorsInUse` and
     `peakBytesInUse` to 0, in that order. **[quirk Q-304]**

On PC the engine allocates the same sizes, so allocation addresses keep
the same relative layout.

### Heap_Shutdown ()

Original: func_089AA278

- **Behaviour:**
  1. `Lib_Free?(heapArea)`, then `Lib_Free?(descriptorPool)`. No global is
     cleared.

### Mem_Alloc (size) -> address

Original: func_089AA2A4

- **Behaviour:**
  1. Return `Heap_Alloc(4, size)`. (The game's general allocator.)

### Mem_AllocFromEnd (size) -> address

Original: func_089AA678

- **Behaviour:**
  1. Return `Heap_AllocFromEnd(4, size)`.

### Sys_SetUnusedFlagB ()

Original: func_089AB108

- **Behaviour:**
  1. `unusedFlagB` = 1. Nothing reads it.

### Sys_ClearUnusedFlagB ()

Original: func_089AB118

- **Behaviour:**
  1. `unusedFlagB` = 0.

### Input_Update ()

Original: func_089AB124

- **Description:** samples the pad once (called once per frame by other
  pages).
- **Reads / changes:** all input globals.
- **Behaviour:**
  1. `prevStickX`, `prevStickY` = `stickX`, `stickY`; `prevButtons` =
     `buttons`.
  2. Read the pad (the original asks for up to 8 buffered samples and uses
     the first one returned). If at least one sample was read: `buttons`,
     `stickX`, `stickY` = that sample's buttons and stick bytes.
     Otherwise `buttons` = 0 and both stick bytes = 0x80.

### Input_Value (id) -> 0 to 255

Original: func_089AB1C0

- **Description:** the strength (0–255) of a button or stick direction.
- **Inputs:** `id`, s32: a mask of PSP button bits (below 0x10000), or
  0x10000 stick up, 0x20000 stick down, 0x40000 stick left, 0x80000
  stick right.
- **Output:** u8 in a 32-bit word.
- **Behaviour:**
  1. If `id` < 0x10000 (signed): return 0xFF if `buttons` AND `id` is not
     0, else 0.
  2. **[exact]** Up (0x10000): `v` = float32(`stickY`) − 127.5; if `v` is
     not ≤ 0, `v` = 0; return the low 8 bits of truncate(|`v` × 2.0|).
  3. Down (0x20000): `v` = float32(`stickY`) − 127.5; if `v` < 0, `v` =
     0; return the low 8 bits of truncate(`v` × 2.0).
  4. Left (0x40000) and right (0x80000): as up and down, with `stickX`.
  5. Any other `id`: the original returns an undefined value (whatever
     was left in its result register). The engine returns 0.
     **[quirk Q-305]**

At rest (128) the stick reads 0 in one direction and 1 in the other
**[quirk Q-306]**: 128 gives down 1, up 0; 127 gives up 1, down 0.

### Lights_Init ()

Original: func_089AB360

- **Behaviour:**
  1. `lightingOn` = 0, `ambient` = 0xFF404040, `specularPower` = 24.0,
     the four `lightSlots` = none. Nothing is sent to the renderer.

### Lighting_Enable (on)

Original: func_089AB3B0

- **Behaviour:**
  1. `lightingOn` = `on` (u8).
  2. Write the word 0x17000000 + (1 if `on` is non-zero else 0) at the
     list position and advance the position by 4.

### Lights_SetAmbient (colour)

Original: func_089AB3F8

- **Behaviour:**
  1. `ambient` = `colour`; `Gu_Ambient?(colour)`.

### Lights_SetSlot (index, light)

Original: func_089AB418

- **Inputs:** `index`, s32 0–3 (not checked); `light`, a light or none.
- **Behaviour:**
  1. `lightSlots[index]` = `light`. If `light` is not none, set its
     `changed` to 1.

### Lights_Apply ()

Original: func_089AB448

- **Description:** sends the four light slots and the ambient light to
  the renderer.
- **Behaviour:**
  1. For `i` = 0 to 3: if `lightSlots[i]` is set and its `enabled` is
     non-zero, call its apply method with `i` (`Light_Apply(light, i)`),
     then `Gu_Enable(11 + i)` and `lightOn[i]` = 1. Otherwise
     `Gu_Disable(11 + i)` and `lightOn[i]` = 0. The `changed` flag is not
     looked at: every enabled light is sent again.
  2. `Gu_Ambient?(ambient)`; `Gu_Specular?(specularPower)`.
  3. `savedAmbientRGB` = `ambient` AND 0xFFFFFF; `savedAmbientAlpha` =
     `ambient` >> 24.

### Lights_WriteAmbientAlpha (alpha)

Original: func_089AB54C

- **Behaviour:**
  1. Write the word 0x5D000000 + `alpha` (u8) at the list position and
     advance by 4.

### Lights_WriteAllOff (alpha)

Original: func_089AB588

- **Behaviour:**
  1. Write six words at the list position and advance past them:
     0x18000000, 0x19000000, 0x1A000000, 0x1B000000 (lights 0–3 off),
     0x5CFFFFFF (white ambient), 0x5D000000 + `alpha` (u8).
     `lightOn` and the saved ambient are not changed.

### Lights_SetupSingle (direction)

Original: func_089AB604

- **Description:** a fixed set-up with only hardware light 3.
- **Inputs:** `direction`, the address of three f32.
- **Behaviour:**
  1. `Gu_Light?(3, 0, 2, direction)`; `Gu_LightColor?(3, 1, 0xFF202020)`;
     `Gu_LightColor?(3, 2, 0xFFFFFFFF)`.
  2. Write six words and advance: 0x18000000, 0x19000000, 0x1A000000,
     0x1B000001, 0x5C202020, 0x5D0000FF. The light globals are not
     changed.

### Lights_Restore ()

Original: func_089AB6B0

- **Description:** sends again the light switches and ambient of the last
  `Lights_Apply`.
- **Behaviour:**
  1. Write six words and advance: 0x18000000 OR `lightOn[0]`, 0x19… OR
     `lightOn[1]`, 0x1A… OR `lightOn[2]`, 0x1B… OR `lightOn[3]`,
     0x5C000000 OR (`savedAmbientRGB` AND 0xFFFFFF), 0x5D000000 OR
     `savedAmbientAlpha`.

### Light_SetDiffuse, Light_SetSpecular, Light_SetEnabled, Light_SetSpecularOn, Light_SetSeparateSpecular (light, value)

Original: func_089AB764
Original: func_089AB774
Original: func_089AB784
Original: func_089AB794
Original: func_089AB7A4

- **Behaviour:** (one function each)
  1. Store `value` in `diffuse` (u32), `specular` (u32), `enabled` (u8),
     `specularOn` (u8) or `separateSpecular` (u8) respectively, then set
     `changed` to 1.

### Light_Construct (light) -> light

Original: func_089AB7B4

- **Behaviour:**
  1. `methods` = the light method table; field 0x10 = 0.
  2. `Light_SetDirection(light, (0.0, 1.0, 0.0))`.
  3. `diffuse` = 0xFFC8C8C8, `specular` = 0xFF000000, `enabled` = 1,
     `specularOn` = 0, `separateSpecular` = 0, `changed` = 1.
  4. Return `light`. (`index` is not set.)

### Light_SetDirection (light, vector)

Original: func_089AB834

- **Behaviour:**
  1. Copy the three f32 of `vector` into `direction`; `changed` = 1.

### Light_Apply (light, index)

Original: func_089AB858

- **Description:** the light's apply method: programs hardware light
  `index` from the light object.
- **Behaviour:**
  1. `light.index` = `index`.
  2. `Gu_LightColor?(index, 2, light.diffuse)`.
  3. `d` = (−x, −y, −z) of `direction` (sign flips, exact).
  4. If `specularOn` is 0: `Gu_Light?(index, 0, 2, d)`.
  5. Otherwise `Gu_Light?(index, 0, 6, d)`; then if `separateSpecular` is
     non-zero, `Gu_LightColor?(index, 4, light.specular)` and
     `Gu_LightMode?(1)`, else `Gu_LightMode?(0)`.
  6. `changed` = 0.

### Materials_Init ()

Original: func_089AB930

- **Behaviour:**
  1. `Material_Init(defaultMaterial)`; `Material_Compile?(defaultMaterial)`.
  2. `currentMaterial` = none; `materialsReady` = 1; `materialClock` =
     0.0.

### Materials_Shutdown ()

Original: func_089AB984

- **Behaviour:**
  1. `currentMaterial` = none; `Material_Release(defaultMaterial)`;
     `materialsReady` = 0.

### Materials_ForgetCurrent ()

Original: func_089AB9B4

- **Behaviour:**
  1. `currentMaterial` = none (the next material is emitted in full).

### Materials_AdvanceClock (seconds)

Original: func_089AB9C0

- **Behaviour:**
  1. **[exact]** `materialClock` = `materialClock` + `seconds` (f32
     addition).

### Material_Init (material)

Original: func_089AB9D4

- **Behaviour:**
  1. Set: texture none; colour 0xFFFFFFFF; 0x08 = 0xFF000000; 0x0C =
     0xFFFFFFFF; 0x14 = 1; 0x10 = 7; flags = 1; extra = 0;
     specularStrength, shininess, 0x26 = 0; list none; effectMode and the
     six bytes 0x2D–0x32 = 0; blendOp 0, blendSrc 2, blendDst 3;
     blendFixA = blendFixB = 0; 0x27 = `materialByte`.
  2. Bytes 0x12, 0x13 and the two floats 0x34, 0x38 are not touched.

### Material_Release (material)

Original: func_089ABA5C

- **Behaviour:**
  1. If `list` is set, `Heap_Free(address of material.list)` (which
     clears it). `currentMaterial` is not changed.

### Material_Emit (material, position, force) -> position

Original: func_089ABA84

- **Description:** writes the words that set up a material into a command
  list at `position`.
- **Inputs:** `material`; `position`, where the next word goes; `force`,
  u8 (non-zero: emit even if it is the current material).
- **Output:** the position after the last word written.
- **Reads / changes:** `materialsOn`, `currentMaterial`,
  `specularScale`, `texOffsetDirty`.
- **Behaviour:**
  1. If `materialsOn` is 0, return `position` (nothing written).
  2. If `material` is `currentMaterial` and `force` is 0, return
     `position`.
  3. If `list` is set: write 0x10000000 OR ((list >> 24) AND 0xF) << 16,
     then 0x0A000000 OR (list AND 0xFFFFFF): the compiled list is called.
  4. Otherwise write, in order: 0x53000007; 0xDF000000 OR blendSrc OR
     blendDst << 4 OR blendOp << 8; 0xE0000000 OR (blendFixA AND
     0xFFFFFF); 0xE1000000 OR (blendFixB AND 0xFFFFFF); 0x21000001;
     0x55000000 OR (colour AND 0xFFFFFF); 0x56000000 OR (colour AND
     0xFFFFFF); 0x58000000 OR (colour >> 24); 0x1E000000 OR (1 if texture
     is set else 0); 0x5F000000. Then, if texture is set, `position` =
     `Texture_Emit?(texture, position)`.
  5. **[exact]** If flags bit 1 is set, `specularStrength` > 0 and
     `specularScale` > 0: `f` = float32(`shininess` + 1) × 100.0 / 255.0
     (float32, multiply first); `g` = (`specularStrength` ×
     `specularScale`) >> 8 (signed 32-bit product, arithmetic shift).
     Write 0x5F000001, then 0x5B000000 OR (the bits of `f` >> 8), then
     0x57000000 OR ((`g` << 16 OR `g` << 8 OR `g`) AND 0xFFFFFF).
  6. If `effectMode` is non-zero: `position` =
     `Material_EmitTexEffect?(material, position)`. Otherwise, if
     `texOffsetDirty` is non-zero, write 0x4A000000 and 0x4B000000 and set
     `texOffsetDirty` to 0.
  7. `currentMaterial` = `material`. Return `position`.

### Material_Apply (material)

Original: func_089ABD24

- **Behaviour:**
  1. `Gu_SetListPosition(Material_Emit(material, Gu_ListPosition(),
     0))`.

### Material_SetTexture (material, texture)

Original: func_089ABD64

- **Behaviour:**
  1. `texture` field = `texture`.
  2. If `list` is set: `Heap_Free(address of material.list)`, then set
     `list` to none (again). The list is not rebuilt; the material is
     emitted in full from now on.
  3. If `currentMaterial` is `material`, set it to none.

### Material_SetBlendFunc (material, op, src, dst, fixA, fixB)

Original: func_089ABDB8

- **Behaviour:**
  1. Store `op`, `src`, `dst` (u8) and `fixA`, `fixB` (u32).
  2. If `list` is set, rebuild it with `Material_Compile?(material)`.

### Material_SavedSize (material) -> bytes

Original: func_089ABDF4

- **Output:** u32: 0x3C, plus `Material_ListSize?(material)` if `list`
  is set.

### Material_Save (material, destination, base) -> end

Original: func_089ABE24

- **Description:** writes a material (and its compiled list) into a save
  image, converting pointers to offsets.
- **Inputs:** `material`; `destination`, where to write; `base`, the
  start of the image.
- **Output:** the address after the written record.
- **Behaviour:**
  1. `offset` = `destination` − `base`.
  2. If `list` is set: `n` = `Material_ListSize?(material)`; copy `n`
     bytes of the list to `destination` (`Lib_MemCopy`);
     `SaveMap_Add?(list, offset)`; `destination` += `n`; `offset` =
     `destination` − `base`.
  3. `record` = `destination`; copy the 0x3C bytes of `material` there.
  4. If texture is set: `k` = `TextureList_IndexOf?(texture)`; if `k` is
     not −1, `record.texture` = `k` OR 0xFF000000; otherwise
     `record.texture` = `SaveMap_Find?(texture)`.
  5. If `list` is set, `record.list` = `SaveMap_Find?(list)`. The `extra`
     pointer is copied unchanged (the original tests it but both outcomes
     do the same). **[quirk Q-307]**
  6. `SaveMap_Add?(material, offset)`. Return `record` + 0x3C.

### Material_Load (material, base, textureTable)

Original: func_089ABF2C

- **Description:** turns a material read from a file back into a live one.
- **Inputs:** `material`; `base`, the address the file was loaded at;
  `textureTable`, an array of texture pointers or none.
- **Behaviour:**
  1. Let `t` = texture field. If its top byte is 0xFF: if `textureTable`
     is set, texture = `textureTable[t AND 0xFFFFFF]`; otherwise it is left
     as it is. **[quirk Q-310]** Else, if `t` is not 0, texture = `t` +
     `base`.
  2. If `extra` is not 0, add `base` to it.
  3. Byte 0x27 = `materialByte`.
  4. If `list` is not 0: add `base` to it and rebuild it with
     `Material_Compile?(material)`.
  5. Byte 0x10 = 7.

### Material_SetupTexEffect (material, rate)

Original: func_089ABFD8

- **Description:** sets the parameters of the texture effect used by
  `Material_EmitTexEffect?` (outside this page).
- **Inputs:** `rate`, f32.
- **Behaviour:**
  1. If texture is none, return.
  2. `effectMode` = 1 if `rate` < 1.0, else 2 (also for NaN).
  3. Byte 0x2D = 4; 0x2E = 16; 0x2F = 1; 0x32 = 0; 0x30 = 0; 0x31 = 0.
     **[quirk Q-308]**
  4. **[exact]** Byte 0x30 = the number of bits of floor(width / 8)
     (0 for 0; width is the texture's u16 at 0x0C), and byte 0x31 the same
     for the height (u16 at 0x0E).
  5. Float 0x34 = 0.25, float 0x38 = 0.25.

## Quirks

- **Q-300, read queue keeps stale copies.** `FileQueue_Compact` marks
  only every second leftover entry free. When one compaction removes two
  or more entries (for example `FileQueue_Cancel` cancelling several
  waiting reads of the same slot and key), an old copy of a live entry
  stays in state 0 or 1 past the end; the next compaction collects it
  again, so that read is done twice and its callbacks run twice. When
  entries leave one at a time (the normal case) nothing happens.
- **Q-301, callbacks read from the moving queue.** `FileQueue_Service`
  fetches each callback and its arguments from entry 0 just before
  calling it. If a callback adds or cancels a read (both compact the
  queue), the finished entry is gone and the remaining callbacks and
  arguments are taken from the next entry.
- **Q-302, a retried read reports "idle".** After restarting a failed
  read, `FileQueue_Service` returns 1 although a read is running.
- **Q-303, short names.** `Name_HasExtension` on a name of fewer than
  three characters compares bytes before the name.
- **Q-304, heap bookkeeping.** `Heap_Init` subtracts the descriptor
  pool's size from the heap although the pool is allocated separately
  (20,480 bytes less heap), and zeroes `descriptorsInUse` and its peak
  after taking the first block's descriptor, so both count one less than
  the real number from then on.
- **Q-305, unknown input ids.** `Input_Value` returns an undefined value
  for ids 0x10000 and up other than the four stick directions. The engine
  returns 0.
- **Q-306, no stick dead zone.** A stick at 128 reads 1 down (or right);
  at 127, 1 up (or left). Callers see a non-zero value at rest.
- **Q-307, saved materials keep a raw pointer.** `Material_Save` does not
  convert the `extra` pointer, but `Material_Load` adds the load address
  to it, so a saved non-zero `extra` comes back wrong.
- **Q-308, texture effect rate ignored.** `Material_SetupTexEffect` uses
  its rate only to choose mode 1 or 2; the other parameters are always 4,
  16, 0.25 and 0.25.
- **Q-309, no camera.** `Render_SetCamera(none, …)` uses the default
  camera for the viewport but calls `Camera_Apply?` with none (to verify
  what that does; not seen to happen).
- **Q-310, tagged texture left in place.** `Material_Load` without a
  texture table leaves a 0xFF…-tagged index in the texture field, which
  is then used as a pointer.
- **Q-311, fixed screen size.** `Render_Init` ignores its width and height
  arguments and always sets up 480 × 272.
- **Q-312, device modes not checked.** `File_SelectDevice` accepts any
  mode other than 2 without a check; mode 3's prefix is none, so building
  a path afterwards would copy from address 0.

## Open questions

- Functions called here but outside this page, named provisionally:
  `Camera_Init?`, `Camera_Apply?`, `Render_EndFrame?`,
  `Platform_SetVblankHandler?`, `Lib_Malloc?`, `Lib_Free?` (the C
  library's allocator), `Material_Compile?`, `Material_ListSize?`
  (13, 25 or 29 words), `Material_EmitTexEffect?`, `Texture_Emit?`,
  `SaveMap_Add?`, `SaveMap_Find?`, `TextureList_IndexOf?`, and the
  graphics library `Gu_…?` operations.
- What the material bytes 0x10, 0x14, 0x26, 0x27 and words 0x08, 0x0C,
  0x20 mean, and what the texture effect (`effectMode`) looks like.
- Which buttons-and-stick sample `Input_Update` really gets from the
  8-sample read (oldest or newest), and whether it matters at 60 Hz.
- `Gu_Enable(21)` doubles every fragment colour: confirm on the running
  game that the PC renderer must do the same (textures authored at half
  brightness).
- The depth set-up (range 0x7FFF to 0, test "greater or equal", clear
  depth 0) assumes the PSP's reversed depth; check the PC mapping.
- Who calls `Sys_ClearUnusedFlagA` (no direct caller found).

## Derived from

The functions named on each entry; the start-up function that calls
`Heap_Init`, `File_Init` and `Render_Init` (read for their arguments);
the PSP SDK's documented graphics-library and system-call behaviour; the
light method table and the initial values of the globals in the
executable's data; the module names passed to `Module_Load`.
