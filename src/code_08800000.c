/*
 * Zones: the first source file of the game code (0x08800000-0x08800420).
 *
 * A level resource (chunk type 0x22) holds a table of 0x30-byte zones: a
 * position and squared radius, a flag mask, an optional entity the zone
 * follows, and a list of objects (each with virtual functions) that the zone
 * switches on and off.
 *
 * Non-matching C: behaves like the original, not compiled to the same bytes.
 */
#include "common.h"
#include "functions.h"

typedef struct Zone {
    f32 pos[4];         /* 0x00 */
    s32 disabled;       /* 0x10 */
    f32 radiusSq;       /* 0x14 */
    u32 mask;           /* 0x18 0 = any */
    void **objects;     /* 0x1C file offset until fixed up by Zones_Load */
    u32 objectCount;    /* 0x20 */
    s32 followEntity;   /* 0x24 -1 = fixed position */
    u8 active;          /* 0x28 */
    u8 pad29[7];
} Zone;

typedef struct LevelChunk {
    u32 offset;         /* 0x00 data offset from the level base */
    u8 pad04[8];
    s32 version;        /* 0x0C */
} LevelChunk;

extern Zone *D_089DEEA0;   /* zone table */
extern u32 D_089DEEA4;     /* number of zones */
extern u32 D_089DEEA8;
extern u8 *D_08A15D98;     /* object array, 0xA0 bytes per object */

/* Object virtual functions used here (table pointer at offset 4). */
static inline void OBJ_SET_STATE(void *obj, int on)
{
    VtblEntry *e = VTBL_ENTRY(obj, 4, 0x8);
    ((void (*)(void *, int))e->func)(VTHIS(obj, e), on);
}

static inline int OBJ_IS_ON(void *obj)
{
    VtblEntry *e = VTBL_ENTRY(obj, 4, 0x10);
    return ((int (*)(void *))e->func)(VTHIS(obj, e));
}

void func_08800000(Zone *zone)
{
    zone->objects = NULL;
    zone->objectCount = 0;
}

/* Activate: switch on every object of the zone that is not already on. */
void func_0880000C(Zone *zone)
{
    u32 i;

    zone->active = 1;
    for (i = 0; i < zone->objectCount; i++) {
        if (!OBJ_IS_ON(zone->objects[i]))
            OBJ_SET_STATE(zone->objects[i], 1);
    }
}

/* Deactivate: switch every object of the zone off. */
void func_088000C0(Zone *zone)
{
    u32 i;

    zone->active = 0;
    for (i = 0; i < zone->objectCount; i++)
        OBJ_SET_STATE(zone->objects[i], 0);
}

/* Is `pos` inside the zone? A zone that follows an entity uses the entity's
 * position instead of `pos`. Disabled zones and zones whose mask does not
 * share a bit with `mask` never contain anything. */
int func_08800144(Zone *zone, f32 *pos, u32 mask)
{
    f32 diff[4] __attribute__((aligned(16)));
    f32 entityPos[4] __attribute__((aligned(16)));

    if (zone->disabled != 0)
        return 0;
    if (zone->mask != 0 && (zone->mask & mask) == 0)
        return 0;

    if (zone->followEntity >= 0) {
        func_088076B8(zone->followEntity, entityPos);
        func_089ACB48(diff, entityPos, zone->pos);
    } else {
        func_089ACB48(diff, pos, zone->pos);
    }
    return func_089ACBD4(diff) <= zone->radiusSq;
}

void func_08800200(void)
{
    D_089DEEA0 = NULL;
    D_089DEEA4 = 0;
    D_089DEEA8 = 0;
}

void func_0880021C(void)
{
}

/* Load the zone table from a level: find chunk 0x22 (version 1), point the
 * table at its data and turn the stored object references into pointers.
 * A reference with the top bit set is an entity number, otherwise an index
 * into the object array. */
void func_08800224(u32 *level)
{
    LevelChunk *chunk = func_0899DDDC(level, 0x22);
    u8 *base;
    u32 i, j;

    if (chunk != NULL && chunk->version != 1)
        chunk = NULL;
    if (chunk == NULL)
        return;

    base = (u8 *)level[0] + chunk->offset;
    D_089DEEA4 = *(u32 *)base;
    D_089DEEA0 = (Zone *)(base + 0x10);

    for (i = 0; i < D_089DEEA4; i++) {
        u32 *refs = (u32 *)(base + (u32)D_089DEEA0[i].objects);

        D_089DEEA0[i].objects = (void **)refs;
        for (j = 0; j < D_089DEEA0[i].objectCount; j++, refs++) {
            u32 ref = *refs;
            u32 index = ref & 0x7FFFFFFF;

            if (ref & 0x80000000)
                *refs = (u32)func_08832FCC(index);
            else
                *refs = (u32)(D_08A15D98 + index * 0xA0);
        }
    }
}

/* Unload: clear every zone and empty the table. */
void func_088003A4(void)
{
    u32 i;

    if (D_089DEEA4 == 0)
        return;
    for (i = 0; i < D_089DEEA4; i++)
        func_08800000(&D_089DEEA0[i]);
    D_089DEEA4 = 0;
}
