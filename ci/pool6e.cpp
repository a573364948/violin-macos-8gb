// Reuse four workers across all rounds. No device or privileged interfaces.
#include "../experiments/stage6b/ViolinHalfFb.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <random>
#include <thread>
#include <vector>
using Clock = std::chrono::steady_clock;
using Stamp = Clock::time_point;
static double us(Stamp a, Stamp b) {
    return std::chrono::duration<double,std::micro>(b-a).count();
}

static void trial(unsigned height, bool pattern) {
    constexpr unsigned width=3200, ss=width*8, ds=width*4;
    std::vector<uint8_t> src(ss*height), dst(ds*height), ref(ds*height);
    uint8_t codes[65536];
    violin6a::initCodes(codes);
    std::mt19937 rng(6041);
    if(pattern) {
        for(unsigned i=0;i<width*height;++i){
            uint64_t p=(i&1)?0x3c00000000003c00ULL:0x3c003c0000000000ULL;
            uint32_t out=(i&1)?0xffff0000u:0xff0000ffu;
            std::memcpy(src.data()+8*i,&p,8);
            std::memcpy(ref.data()+4*i,&out,4);
        }
    } else {
        for(auto &v:src) v=uint8_t(rng());
        if(!violin6a::band(ref.data(),ds,ref.size(),src.data(),ss,src.size(),
                           width,height,0,height,codes)) std::abort();
    }
    std::mutex lock;
    std::condition_variable start,done;
    unsigned epoch=0, ready=0, remaining=0, block=0;
    bool stop=false;
    std::atomic<unsigned> next{0};
    struct alignas(64) Stats {Stamp begin,end; unsigned tiles;};
    Stats stats[4]{};
    std::vector<std::thread> pool;
    for(unsigned i=0;i<4;++i) pool.emplace_back([&,i]{
        unsigned seen=0;
        std::unique_lock<std::mutex> guard(lock);
        ++ready;
        done.notify_one();
        for(;;){
            start.wait(guard,[&]{return stop || epoch!=seen;});
            if(stop) return;
            seen=epoch;
            unsigned chunk=block;
            guard.unlock();
            auto &s=stats[i];
            s.tiles=0;
            s.begin=Clock::now();
            for(;;){
                unsigned rows=chunk?chunk:height/4;
                unsigned y=rows*(chunk?next.fetch_add(1,std::memory_order_relaxed):i);
                if(y>=height)break;
                if(!violin6a::band(dst.data(),ds,dst.size(),src.data(),ss,src.size(),
                                   width,height,y,std::min(rows,height-y),codes))std::abort();
                ++s.tiles;
                if(!chunk)break;
            }
            s.end=Clock::now();
            guard.lock();
            if(!--remaining)done.notify_one();
        }
    });
    std::unique_lock<std::mutex> guard(lock);
    done.wait(guard,[&]{return ready==4;});
    // Each block contains both directions of the A/B comparison.
    for(unsigned r=0;r<=4;++r){
        unsigned candidates[]={16,32,64};
        std::shuffle(candidates,candidates+3,rng);
        for(auto c:candidates)for(unsigned pos=0;pos<4;++pos){
            block=(((pos==1||pos==2) != bool(r%2)))?c:0;
            std::fill(dst.begin(),dst.end(),0);
            next.store(0,std::memory_order_relaxed);
            remaining=4;
            auto begin=Clock::now();
            ++epoch;
            start.notify_all();
            done.wait(guard,[&]{return !remaining;});
            auto end=Clock::now();
            if(dst!=ref)std::abort();
            Stamp first=end,last=begin;
            unsigned count=0,busy=0;
            double longest=0;
            for(auto &s:stats){
                first=std::min(first,s.begin);
                last=std::max(last,s.end);
                count+=s.tiles;
                busy+=s.tiles>0;
                longest=std::max(longest,us(s.begin,s.end));
            }
            if(count!=(block?(height+block-1)/block:4))std::abort();
            if(r)std::printf("%u %u %u %u %u %u %u %.3f %.3f %.3f %.3f %.3f\n",
                height,unsigned(pattern),r,c,pos,block,busy,us(begin,first),us(first,last),
                us(last,end),longest,us(begin,end));
        }
    }
    stop=true;
    guard.unlock();
    start.notify_all();
    for(auto &t:pool)t.join();
}
int main(){
    trial(256,true);
    trial(256,false);
    trial(2136,false);
}
