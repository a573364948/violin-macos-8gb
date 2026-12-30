// Host-only equality test. The caller supplies a pure per-pixel function
// and an immutable, already readable band. No sampling outside the band.
#pragma once
#include <cstdint>
#include <cstddef>
#include <cstring>
namespace blocks {
using U=std::uint64_t;
inline U read(const unsigned char *p){U x;std::memcpy(&x,p,sizeof x);return x;}
template<unsigned K> inline bool same(const unsigned char *p){
    U a=read(p),delta=0;
    for(unsigned i=1;i<K;i++)delta|=read(p+8*i)^a;
    return delta==0;
}
template<unsigned K> unsigned estimate(const unsigned char *src,unsigned stride,unsigned w,unsigned h){
    static_assert(K==4||K==8||K==16);
    U cols=w/K,n=cols*h;
    if(!n)return 0;
    unsigned samples=n<256?unsigned(n):256,flat=0;
    for(unsigned i=0;i<samples;i++){
        U j=(n/samples)*i+(n%samples*i)/samples;
        flat+=same<K>(src+j/cols*stride+(j%cols)*K*8);
    }
    return flat*256/samples;
}
template<unsigned K,class Pixel> void convert(unsigned char *dst,unsigned ds,const unsigned char *src,unsigned ss,unsigned w,unsigned h,Pixel pixel){
    static_assert(K==4||K==8||K==16);
    for(unsigned y=0;y<h;y++){
        auto s=src+std::size_t(y)*ss;
        auto d=dst+std::size_t(y)*ds;
        auto put=[&](unsigned i,std::uint32_t value){std::memcpy(d+4*i,&value,4);};
        unsigned x=0;
        for(;w-x>=K;x+=K){
            auto p=s+8*x;
            if(same<K>(p)){
                auto v=pixel(p);
                for(unsigned k=0;k<K;k++)put(x+k,v);
            }else for(unsigned k=0;k<K;k++)put(x+k,pixel(p+8*k));
        }
        for(;x<w;x++)put(x,pixel(s+8*x));
    }
}
}
