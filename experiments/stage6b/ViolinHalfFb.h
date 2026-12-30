// SPDX-License-Identifier: BSD-2-Clause-Patent
// Stage-6B. Workers store to normal memory, the last worker publishes. Only the encoded RGBA16F full-frame path is eligible.
// All operations on pixel data are integer operations. No kernel FP state.
#pragma once
#include <stdint.h>
#include "ViolinFastFbCore.h"
#include "NativeHalfCodes.h"

namespace violin6a {
static inline void initCodes(uint8_t (&codes)[65536]) {
    unsigned code = 0;
    for (unsigned bits = 0; bits != 65536; ++bits) {
        while (code < 255 && bits >= native_half::kEncoded[code]) ++code;
        // Identical to halfTable + negative clamp. Includes +infinity, excludes NaNs.
        codes[bits] = bits > 0x7c00 ? 0 : uint8_t(code);
    }
}

static inline bool valid(uint32_t w, uint32_t h, uint64_t ss, uint64_t sl,
                         uint64_t ds, uint64_t dl) {
    if (!violin_fastfb_validate(w, h, ss, sl, ds, dl)) return false;
    const uint64_t row = uint64_t(w) * 8u;
    // fastfb_validate already bounds ss*h, ds*h and validates the destination.
    return ss >= row && sl >= ss * (h - 1u) + row;
}

static inline uint32_t pixel(const uint8_t *src, const uint8_t *codes) {
    uint64_t p;
    __builtin_memcpy(&p, src, 8);
    return 0xff000000u | (uint32_t(codes[uint16_t(p)]) << 16)
                       | (uint32_t(codes[uint16_t(p >> 16)]) << 8)
                       | uint32_t(codes[uint16_t(p >> 32)]);
}

static inline bool band(uint8_t *dst, uint64_t ds, uint64_t dl,
                        const uint8_t *src, uint64_t ss, uint64_t sl,
                        uint32_t w, uint32_t h, uint32_t y, uint32_t n,
                        const uint8_t *codes) {
    if (!src || !dst || !codes || !n || y >= h || n > h-y ||
        !valid(w,h,ss,sl,ds,dl)) return false;
    for (uint32_t end = y+n; y < end; ++y) {
        const uint8_t *s = src + uint64_t(y)*ss;
        uint8_t *d = dst + uint64_t(y)*ds;
        uint32_t x = 0;
        if (!(uintptr_t(d) & 15u)) {
            for (; x + 4u <= w; x += 4u, s += 32, d += 16) {
                uint64_t lo = pixel(s,codes) | (uint64_t(pixel(s+8,codes)) << 32);
                uint64_t hi = pixel(s+16,codes) | (uint64_t(pixel(s+24,codes)) << 32);
                __builtin_memcpy(d, &lo, 8);
                __builtin_memcpy(d+8, &hi, 8);
            }
        }
        for (; x < w; ++x, d += 4, s += 8) {
            uint32_t p = pixel(s,codes);
            __builtin_memcpy(d, &p, 4);
        }
    }
    return true;
}
} // namespace violin6a

// The only writer to the visible framebuffer on the 6B full-frame path.
// This narrows the visible update interval. It does not provide an atomic page flip.
namespace violin6b {
constexpr uint64_t row = 3200u * 4u;
constexpr uint64_t bytes = row * 2136u;
static inline bool present(uint8_t *dst, uint64_t ds, uint64_t dl,
                           const uint8_t *stage, uint64_t stageLen,
                           uint32_t w, uint32_t h, bool ready) {
    if (!ready || !dst || !stage || w != 3200u || h != 2136u ||
        !violin_fastfb_validate(w,h,row,stageLen,ds,dl)) return false;
    const uintptr_t a = uintptr_t(dst), b = uintptr_t(stage);
    const uint64_t used = ds * (h - 1u) + row;
    if (used > UINTPTR_MAX-a || bytes > UINTPTR_MAX-b ||
        (a < b+bytes && b < a+used)) return false;
    if (!violin_fastfb_copy_band(dst,ds,stage,row,w,0u,h)) return false;
#if defined(__aarch64__)
    __asm__ volatile("dsb oshst" ::: "memory");
#endif
    return true;
}
} // namespace violin6b
