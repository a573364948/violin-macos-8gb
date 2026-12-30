// CPU host experiment only. Includes thread creation, not staging or physical scanout.
#include "../experiments/stage6b/ViolinHalfFb.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>
#include <random>

int main() {
    constexpr unsigned w=3200,h=2136,ss=w*8,ds=w*4;
    std::vector<uint8_t> src(ss*h), ref(ds*h), dst(ds*h);
    uint8_t codes[65536];
    violin6a::initCodes(codes);
    std::mt19937 rng(6041);
    for(auto &v:src) v=uint8_t(rng());
    auto convert=[&](uint8_t* out, unsigned y, unsigned rows){
        if(!violin6a::band(out,ds,ref.size(),src.data(),ss,src.size(),w,h,y,rows,codes))
            std::abort();
    };
    convert(ref.data(),0,h);
    struct Config {unsigned workers,rows,policy;};
    std::vector<Config> configs;
    for(unsigned n:{2u,4u}) {
        configs.push_back({n,h/n,0});
        for(unsigned b:{32u,64u,128u,256u})
            for(unsigned p:{0u,1u}) configs.push_back({n,b,p});
    }
    for(int r=0;r<6;r++){
        std::shuffle(configs.begin(),configs.end(),rng);
        for(auto c:configs){
            std::fill(dst.begin(),dst.end(),0);
            std::atomic<unsigned> next{0};
            std::vector<std::thread> pool;
            pool.reserve(c.workers);
            auto start=std::chrono::steady_clock::now();
            for(unsigned i=0;i<c.workers;i++) pool.emplace_back([&,i]{
                for(unsigned j=i;;j+=c.workers){
                    unsigned y=c.rows*(c.policy?next.fetch_add(1,std::memory_order_relaxed):j);
                    if(y>=h) break;
                    convert(dst.data(),y,std::min(c.rows,h-y));
                }
            });
            for(auto &t:pool)t.join();
            auto elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start);
            if(dst!=ref) return 1;
            if(r)std::printf("%u %u %u %d %.6f\n",c.workers,c.rows,c.policy,r,elapsed.count());
        }
    }
}
