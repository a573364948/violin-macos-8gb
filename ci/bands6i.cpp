// Host only. Same-frame exact equality, no dependence on previous content.
#include "../experiments/stage6b/ViolinHalfFb.h"
#include "blocks6i.hpp"
#include <vector>
#include <algorithm>
#include <chrono>
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace std;
constexpr unsigned W=3200,H=2136,N=W*H;
static uint8_t codes[65536];
static uint64_t state=9987;
uint64_t gen(){state^=state<<13;state^=state>>7;state^=state<<17;return state;}
template<int K> __attribute__((noinline)) void work(uint32_t* out,const uint64_t* in){
 auto src=(const uint8_t*)in;
 if constexpr(!K){
    bool ok=violin6a::band((uint8_t*)out,4*W,4*N,src,8*W,8*N,W,H,0,H,codes);
    assert(ok);
 }else{
    if constexpr(K<0){
        for(unsigned y=0;y<H;y+=534){
            auto base=src+8*y*W;
            if(blocks::estimate<8>(base,8*W,W,534)<96){
                assert(violin6a::band((uint8_t*)out,4*W,4*N,src,8*W,8*N,W,H,y,534,codes));
            }else blocks::convert<8>((uint8_t*)(out+y*W),4*W,base,8*W,W,534,[](auto p){return violin6a::pixel(p,codes);});
        }
    }else blocks::convert<K>((uint8_t*)out,4*W,src,8*W,W,H,[](auto p){return violin6a::pixel(p,codes);});
 }
}
int main(){
 violin6a::initCodes(codes);
 vector<uint64_t> src(N);
 vector<uint32_t> dest(N),ref(N);
 auto funcs={work<0>,work<4>,work<8>,work<16>,work<-1>};
 using Fn=void(*)(uint32_t*,const uint64_t*);
 vector<Fn> f(funcs);
 for(int pct:{0,25,50,75,90,100,-1,-2}){
    for(unsigned i=0;i<N;++i){
        if(pct==-2)src[i]=(i%16==15?1ull<<(i/16%64):0);
        else if(pct==-1)src[i]=uint64_t(i&65535)*0x0001000100010001ull;
        else if(i%64==0 || int(i/64%100)>=pct)src[i]=gen();
        else src[i]=src[i-1];
    }
    work<0>(ref.data(),src.data());
    vector<double> ms[5];
    for(int r=0;r<10;++r)for(int z=0;z<5;++z){
        int i=(z+r)%5;
        for(unsigned x=0;x<N;++x)dest[x]=~ref[x];
        auto t=chrono::steady_clock::now();
        f[i](dest.data(),src.data());
        ms[i].push_back(chrono::duration<double,milli>(chrono::steady_clock::now()-t).count());
        assert(dest==ref);
    }
    printf("BAND6I profile=%d",pct);
    for(auto& v:ms){sort(v.begin(),v.end());printf(" %.3f",(v[4]+v[5])/2);}
    puts("");
 }
 puts("BAND6I_PASS 400 full frames, host only");
}
