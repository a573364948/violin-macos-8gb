// SPDX-License-Identifier: BSD-2-Clause-Patent
// Host oracle for Stage-6B. The original Stage-5M fb-half=2 conversion used
// a 32768-byte table with a separate sign test, including for negative NaNs.
#include "ViolinHalfFb.h"
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>

namespace {
using Bytes = std::vector<uint8_t>;
uint8_t oldTable[32768], codes[65536];
char sequence[96]; // Set before starting workers, unchanged until all join.

#define CHECK(expr) do { if (!(expr)) { \
    std::fprintf(stderr, "FAIL %s:%d: %s%s\n", __FILE__, __LINE__, #expr, sequence); \
    std::abort(); \
} } while (0)

void initOldTable() {
    unsigned code = 0;
    for (unsigned bits = 0; bits < 32768; ++bits) {
        while (code < 255 && bits >= native_half::kEncoded[code]) ++code;
        oldTable[bits] = bits >= 0x7c00 ? (bits == 0x7c00 ? 255 : 0) : uint8_t(code);
    }
}

uint32_t oldChannel(uint16_t v) {
    return (v & 0x8000) ? 0 : oldTable[v];
}

// Same channel extraction and opaque BGRA packing as convertHalfRows.
// memcpy also permits the deliberately unaligned views in the host cases.
void oldRows(uint8_t *dst, size_t ds, const uint8_t *src, size_t ss,
             uint32_t w, uint32_t h) {
    for (uint32_t y = 0; y < h; ++y) {
        for (uint32_t x = 0; x < w; ++x) {
            uint64_t p;
            std::memcpy(&p, src + y*ss + x*8u, sizeof(p));
            const uint32_t r = oldChannel(uint16_t(p));
            const uint32_t g = oldChannel(uint16_t(p >> 16));
            const uint32_t b = oldChannel(uint16_t(p >> 32));
            const uint32_t out = 0xff000000u | (r << 16) | (g << 8) | b;
            std::memcpy(dst + y*ds + x*4u, &out, sizeof(out));
        }
    }
}

void tableCases() {
    initOldTable();
    violin6a::initCodes(codes);
    for (uint32_t i = 0; i < 65536; ++i) CHECK(codes[i] == oldChannel(uint16_t(i)));
    CHECK(codes[0] == 0 && codes[0x8000] == 0 && codes[0x3c00] == 255);
    CHECK(codes[0x7bff] == 255 && codes[0x7c00] == 255 && codes[0x7c01] == 0);
    CHECK(codes[0x7fff] == 0 && codes[0xfc00] == 0 && codes[0xffff] == 0);
    const uint16_t rgba[4] = {0x3c00, 0x0000, 0x3800, 0x0000};
    CHECK(violin6a::pixel(reinterpret_cast<const uint8_t *>(rgba), codes) ==
          (0xffff0000u | oldChannel(0x3800)));
}

size_t alignedOffset(const Bytes &v) {
    return 32u + ((16u - (uintptr_t(v.data()) & 15u)) & 15u);
}

void frame(uint32_t w, uint32_t h, size_t srcPad, size_t dstPad,
           size_t srcOff, size_t dstOff, uint32_t workers, bool threaded = false) {
    const size_t ss = w*8u + srcPad, ds = w*4u + dstPad;
    // No trailing padding is required by the API after the last actual pixel.
    const size_t sl = (h-1u)*ss + w*8u, dl = (h-1u)*ds + w*4u;
    Bytes src(sl+128u, 0x69), dst(dl+128u, 0xa5), expected(dst);
    const size_t so = alignedOffset(src) + srcOff, d = alignedOffset(dst) + dstOff;
    for (uint32_t y = 0; y < h; ++y) {
        for (uint32_t x = 0; x < w; ++x) {
            const uint32_t i = w*y + x;
            // Each channel is a permutation of all 65536 patterns in the 256x256 case.
            const uint16_t rgba[4] = {uint16_t(i), uint16_t(40503u*i + 7u),
                                      uint16_t(0xffffu-i), uint16_t(25173u*i + 13u)};
            std::memcpy(src.data()+so+y*ss+x*8u, rgba, sizeof(rgba));
        }
    }
    const Bytes pristine(src);
    oldRows(expected.data()+d, ds, src.data()+so, ss, w, h);
    CHECK(violin6a::valid(w,h,ss,sl,ds,dl));
    CHECK(!violin6a::valid(w,h,ss,sl-1u,ds,dl));
    CHECK(!violin6a::valid(w,h,ss,sl,ds,dl-1u));
    ViolinFbBand parts[VIOLIN_FASTFB_MAX_WORKERS] = {};
    const uint32_t count = violin_fastfb_split_bands(h,workers,parts);
    CHECK(count == (h < workers ? h : workers));
    uint32_t end = 0;
    for (uint32_t i = 0; i < count; ++i) {
        CHECK(parts[i].y_start == end && parts[i].y_count > 0);
        end += parts[i].y_count;
    }
    CHECK(end == h);
    auto run = [&](uint32_t i) {
        CHECK(violin6a::band(dst.data()+d,ds,dl,src.data()+so,ss,sl,w,h,
                             parts[i].y_start,parts[i].y_count,codes));
#if defined(__aarch64__)
        __asm__ volatile("dsb oshst" ::: "memory");
#endif
    };
    if (threaded) {
        CHECK((count == 4 && parts[0].y_count == 534 && parts[3].y_start == 1602) ||
              (count == 2 && parts[0].y_count == 1068 && parts[1].y_start == 1068));
        std::atomic<unsigned> ready{0};
        std::atomic<bool> go{false};
        std::vector<std::thread> pool(count);
        for (uint32_t i = 0; i < count; ++i) {
            pool[i] = std::thread([&,i]() {
                ready.fetch_add(1);
                while (!go.load()) std::this_thread::yield();
                run(i);
            });
        }
        while (ready.load() != count) std::this_thread::yield();
        go.store(true);
        for (auto &worker : pool) worker.join();
    } else {
        // Reverse order catches a worker using the first row for each source band.
        for (uint32_t i = count; i > 0; --i) run(i-1);
    }
    CHECK(src == pristine);
    CHECK(dst == expected); // includes both guards and every byte of row padding
}

void invalidCases() {
    using violin6a::valid;
    using violin6a::band;
    CHECK(!valid(0,1,8,8,4,4) && !valid(1,0,8,8,4,4));
    CHECK(!valid(2,2,8,32,8,16)); // an 8-bit source stride must not pass for half
    CHECK(!valid(2,2,15,32,8,16) && !valid(2,2,16,32,7,16));
    CHECK(!valid(1,2,UINT64_MAX,UINT64_MAX,4,8));
    CHECK(!valid(1,2,8,16,UINT64_MAX,UINT64_MAX));
    const uint64_t dim = VIOLIN_FASTFB_MAX_DIM;
    CHECK(valid(uint32_t(dim),uint32_t(dim),dim*8,dim*dim*8,dim*4,dim*dim*4));
    CHECK(!valid(uint32_t(dim+1),1,dim*16,dim*16,dim*8,dim*8));
    CHECK(!valid(1,uint32_t(dim+1),8,dim*16,4,dim*8));
    uint8_t src[32] = {}, dst[16] = {};
    CHECK(!band(nullptr,8,16,src,16,32,2,2,0,2,codes));
    CHECK(!band(dst,8,16,nullptr,16,32,2,2,0,2,codes));
    CHECK(!band(dst,8,16,src,16,32,2,2,0,2,nullptr));
    CHECK(!band(dst,8,16,src,16,32,2,2,0,0,codes));
    CHECK(!band(dst,8,16,src,16,32,2,2,2,1,codes));
    CHECK(!band(dst,8,16,src,16,32,2,2,1,2,codes));
    CHECK(!band(dst,8,16,src,16,32,2,2,1,UINT32_MAX,codes));
    CHECK(!band(dst,8,16,src,16,32,2,2,UINT32_MAX,1,codes));
    CHECK(!band(dst,8,16,src,16,31,2,2,0,1,codes));
    CHECK(!band(dst,8,15,src,16,32,2,2,0,1,codes));
    for (uint8_t v : dst) CHECK(v == 0);
    CHECK(band(dst,8,16,src,16,32,2,2,1,1,codes));
    for (unsigned i = 0; i < 16; ++i) CHECK(dst[i] == ((i == 11 || i == 15) ? 255 : 0));
}

// Model the last-worker handoff with the same acquire/release countdown as the
// presenter. Hold one chosen worker back so we can examine the live framebuffer
// after exactly three arrivals, including when the failed band arrives last.
void stagedCases() {
    using violin6b::present;
    constexpr uint32_t w = 3200, h = 2136, workers = 4;
    constexpr size_t row = 12800, bytes = row * h, ss = 2 * row, sl = ss * h;
    constexpr size_t pad = 64, guard = 64;
    Bytes src(sl), stage(bytes + 2*guard), reference(bytes + 2*guard, 0x69);
    Bytes screen(bytes + pad*h + 2*guard, 0xa5), expected(screen);
    uint8_t *const tmp = stage.data() + guard;
    uint8_t *const dst = screen.data() + guard;
    for (uint32_t y = 0; y < h; ++y) {
        for (uint32_t x = 0; x < w; ++x) {
            const uint32_t i = w*y + x;
            const uint16_t rgba[4] = {uint16_t(i), uint16_t(y*7u),
                                      uint16_t(x*3u), uint16_t(0x3c00)};
            std::memcpy(src.data()+y*ss+x*8u, rgba, sizeof(rgba));
        }
    }
    ViolinFbBand parts[VIOLIN_FASTFB_MAX_WORKERS] = {};
    CHECK(violin_fastfb_split_bands(h,workers,parts) == workers);
    for (uint32_t i = 0; i < workers; ++i)
        CHECK(parts[i].y_start == 534u*i && parts[i].y_count == 534u);

    auto run = [&](size_t ds, uint32_t held, uint32_t bad, bool reset = true) {
        const bool good = bad == workers;
        const size_t dl = (h-1u)*ds + row;
        if (reset) {
            std::memset(stage.data(),0x69,stage.size());
            std::memset(reference.data(),0x69,reference.size());
            std::memset(screen.data(),0xa5,screen.size());
            std::memset(expected.data(),0xa5,expected.size());
        }
        // A rejected band must retain its previous pixels, including on a reused stage.
        for (uint32_t i = 0; i < workers; ++i) {
            if (i == bad) continue;
            const size_t y = parts[i].y_start;
            oldRows(reference.data()+guard+y*row,row,src.data()+y*ss,ss,w,parts[i].y_count);
        }
        std::atomic<unsigned> remaining{workers}, decisions{0}, published{0};
        std::atomic<bool> failed{false}, releaseHeld{false};
        std::thread pool[workers];
        for (uint32_t i = 0; i < workers; ++i) {
            pool[i] = std::thread([&,i]() {
                if (i == held) {
                    while (!releaseHeld.load(std::memory_order_acquire))
                        std::this_thread::yield();
                }
                // Shorten the declared source for exactly one worker. Its band
                // must fail validation, even when all other bands succeeded.
                const bool ok = violin6a::band(tmp,row,bytes,src.data(),ss,
                    i == bad ? sl-1u : sl,w,h,parts[i].y_start,parts[i].y_count,codes);
                CHECK(ok == (i != bad));
                if (!ok) failed.store(true,std::memory_order_release);
                if (remaining.fetch_sub(1,std::memory_order_acq_rel) != 1) return;
                CHECK(i == held);
                decisions.fetch_add(1);
                const bool ready = !failed.load(std::memory_order_acquire);
                CHECK(ready == good);
                const bool sent = present(dst,ds,dl,tmp,bytes,w,h,ready);
                CHECK(sent == good);
                if (sent) published.fetch_add(1);
            });
        }
        while (remaining.load(std::memory_order_acquire) != 1)
            std::this_thread::yield();
        CHECK(decisions.load() == 0 && published.load() == 0);
        CHECK(screen == expected);
        releaseHeld.store(true,std::memory_order_release);
        for (auto &worker : pool) worker.join();
        CHECK(remaining.load() == 0 && decisions.load() == 1);
        CHECK(published.load() == unsigned(good));
        CHECK(stage == reference);
        if (good) {
            for (uint32_t y = 0; y < h; ++y)
                std::memcpy(expected.data()+guard+y*ds,reference.data()+guard+y*row,row);
        }
        CHECK(screen == expected); // both guards, padding and all bytes beyond dl
    };
    run(row,3,workers);
    run(row+pad,0,workers);
    for (uint32_t bad = 0; bad < workers; ++bad)
        run(row, bad == 0 ? bad : bad-1u, bad);

    // A publishes, B loses one band, C recovers. Change red at every pixel,
    // retaining the original row and column patterns in green and blue.
    constexpr uint16_t red[] = {0x0000, 0x3800, 0x3c00};
    for (uint32_t bad = 0; bad < workers; ++bad) {
        for (uint32_t last = 0; last < workers; ++last) {
            for (size_t ds : {row, row+pad}) {
                for (uint32_t f = 0; f < 3; ++f) {
                    const uint32_t held = (last + f + workers - 1) % workers;
                    std::snprintf(sequence,sizeof(sequence),
                        " [frame=%c badB=%u lastB=%u held=%u stride=%zu]",
                        'A'+int(f),bad,last,held,ds);
                    for (size_t k = 0; k < sl; k += 8)
                        std::memcpy(src.data()+k,&red[f],sizeof(red[f]));
                    run(ds,held,f == 1 ? bad : workers,f == 0);
                }
            }
        }
    }
    sequence[0] = '\0';

    // Reject even a fully converted but uncommitted frame. Neither buffer may
    // change on any error. Overlap in either direction also covers aliasing
    // where the two pointers differ but one starts within the other's extent.
    std::memcpy(stage.data(),reference.data(),stage.size());
    CHECK(!present(dst,row,bytes,tmp,bytes,w,h,false));
    CHECK(!present(nullptr,row,bytes,tmp,bytes,w,h,true));
    CHECK(!present(dst,row,bytes,nullptr,bytes,w,h,true));
    CHECK(!present(dst,row,bytes,tmp,bytes,w-1u,h,true));
    CHECK(!present(dst,row,bytes,tmp,bytes,w,h-1u,true));
    CHECK(!present(dst,row-1u,bytes,tmp,bytes,w,h,true));
    CHECK(!present(dst,row,bytes-1u,tmp,bytes,w,h,true));
    CHECK(!present(dst,row+pad,bytes+pad*(h-1u)-1u,tmp,bytes,w,h,true));
    CHECK(!present(dst,row,bytes,tmp,bytes-1u,w,h,true));
    CHECK(!present(dst,UINT64_MAX,UINT64_MAX,tmp,bytes,w,h,true));
    CHECK(!present(tmp,row,bytes,tmp,bytes,w,h,true));
    CHECK(!present(tmp+guard,row,bytes,tmp,bytes,w,h,true));
    CHECK(!present(tmp-guard,row,bytes,tmp,bytes,w,h,true));
    CHECK(stage == reference);
    CHECK(screen == expected);
}
} // namespace

int main() {
    tableCases();
    invalidCases();
    frame(256,256,0,0,0,0,4);
    for (uint32_t w = 1; w <= 19; ++w) {
        frame(w,1,0,0,0,0,4);
        frame(w,13,5,7,1,3,4);
        frame(w,17,8,16,0,0,8);
    }
    frame(3200,2136,0,0,0,0,2,true);
    frame(3200,2136,0,0,0,0,4,true);
    stagedCases();
    std::puts("PASS_HALF_FB_6B codes=65536 reference=5M padded_tail_cases=57 "
              "negative=pass full=3200x2136 threads=4 byte_exact=1 "
              "staged=1 publish_once=1 padded_dst=1 failed_bands=4 overlap=reject two_worker_exact=1");
    return 0;
}
