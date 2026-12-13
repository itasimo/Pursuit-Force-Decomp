/* Macros used by m2c drafts (tools/m2c_auto.py). Hand-cleaned code in src/
 * should replace these with real types and struct fields over time. */
#ifndef M2C_MACROS_H
#define M2C_MACROS_H

#include "common.h"

typedef s32 M2C_UNK;
typedef s8 M2C_UNK8;
typedef s16 M2C_UNK16;
typedef s32 M2C_UNK32;
typedef s64 M2C_UNK64;

/* *(type)((char *)expr + offset), e.g. M2C_FIELD(obj, s32 *, 0x1C) */
#define M2C_FIELD(expr, type, offset) (*(type)((u8 *)(expr) + (offset)))

/* Reinterpret the bits of expr as type (e.g. a float held in an int register). */
#define M2C_BITWISE(type, expr) (((union { __typeof__(expr) in; type out; }){ (expr) }).out)

/* m2c's pointer + n is n BYTES (tools/m2c_run.py prints it with these):
 * add as 32-bit numbers, then give the result the type C gives a + b. */
#define M2C_ADD(a, b) ((__typeof__((a) + (b)))((u32)(a) + (u32)(b)))
#define M2C_SUB(a, b) ((__typeof__((a) - (b)))((u32)(a) - (u32)(b)))

/* m2c writes the FPU's abs.s / sqrt.s as fabsf() / sqrtf(); keep them one
 * instruction (there is no libm in the game). */
static inline f32 m2c_fabsf(f32 x) { f32 r; __asm__("abs.s %0, %1" : "=f"(r) : "f"(x)); return r; }
static inline f32 m2c_sqrtf(f32 x) { f32 r; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x)); return r; }
#define fabsf m2c_fabsf
#define sqrtf m2c_sqrtf

/* A read the compiler must redo every time: globals tested by an empty wait
 * loop (another thread sets them; the original code reloads each pass). */
#define M2C_VOLATILE(x) (*(volatile __typeof__(x) *)&(x))

#endif
