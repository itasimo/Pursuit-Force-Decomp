#ifndef COMMON_H
#define COMMON_H

/* Basic types for the decompiled game code (PSP: 32-bit, little-endian). */
typedef signed char s8;
typedef unsigned char u8;
typedef signed short s16;
typedef unsigned short u16;
typedef signed int s32;
typedef unsigned int u32;
typedef signed long long s64;
typedef unsigned long long u64;
typedef float f32;

#ifndef NULL
#define NULL ((void *)0)
#endif

/*
 * The game is C++ compiled with SN Systems SNC, which uses cfront-style
 * virtual tables: each entry is { s16 this-adjustment; s16 unused; function }.
 * Entry 0 is unused, so the first virtual function is at byte offset 8.
 * VCALL(obj, vptr_offset, entry_offset, return type, extra arg types...)(obj, args)
 * reproduces what the compiled code does: load the table pointer from the
 * object, add the entry's adjustment to `this`, call the function.
 */
typedef struct VtblEntry {
    s16 delta;
    s16 index;
    void *func;
} VtblEntry;

#define VTBL_ENTRY(obj, vptr_off, entry_off) \
    ((VtblEntry *)(*(u8 **)((u8 *)(obj) + (vptr_off)) + (entry_off)))
#define VTHIS(obj, e) ((void *)((u8 *)(obj) + (e)->delta))

/* Field access by offset, for structures not worked out yet. */
#define FIELD(obj, off, type) (*(type *)((u8 *)(obj) + (off)))

#endif
