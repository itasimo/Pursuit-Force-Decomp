#ifndef FUNCTIONS_H
#define FUNCTIONS_H

/*
 * Prototypes of game functions that are still assembly but are called from C.
 * Rename them here (and in config/symbol_addrs.txt) once their purpose is known.
 */
#include "common.h"

/* vector math (VFPU) */
void func_089ACB48(f32 *out, const f32 *a, const f32 *b);    /* out.xyz = a.xyz - b.xyz */
f32 func_089ACBD4(const f32 *v);                              /* dot(v.xyz, v.xyz) */

/* entities */
void func_088076B8(s32 entity, f32 *outPos);                  /* entity position (x, y, z, w) */
void *func_08832FCC(s32 entity);                              /* entity object */

/* levels */
void *func_0899DDDC(u32 *level, s32 chunkType);               /* find a chunk, NULL if absent */

#endif
