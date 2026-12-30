// Standalone host test. Synthetic function only, no platform code.
#include "blocks6i.hpp"
#include <cassert>
#include <cstdio>
#include <vector>
using Byte=unsigned char;
using Bytes=std::vector<Byte>;
static std::uint32_t mix(const Byte *s){
    std::uint32_t v=31;
    for(int i=0;i<8;i++)v=33*v+s[i];
    return v;
}
template<unsigned K> unsigned test(){
    unsigned count=0;
    for(unsigned width:{1u,3u,4u,7u,8u,9u,15u,16u,17u,63u,65u,3200u})
    for(unsigned height:{1u,5u,31u})for(unsigned align=0;align<8;align++)
    for(unsigned shape=0;shape<5;shape++){
        unsigned ss=width*8+align,ds=4*width+7-align;
        Bytes source(ss*height+align),ref(ds*height+32,77);
        for(unsigned y=0;y<height;++y)for(unsigned x=0;x<width;++x){
            auto p=source.data()+align+y*ss+x*8;
            for(unsigned b=0;b<8;++b)p[b]=Byte(shape==0?0:shape==1?y:
                shape==2?x*19+y+b:shape==3?x/64:(x%K==K-1&&b==align));
            auto v=mix(p);
            std::memcpy(ref.data()+align+y*ds+x*4,&v,4);
        }
        unsigned estimate=blocks::estimate<K>(source.data()+align,ss,width,height);
        assert(estimate<=256);
        if(width<K)assert(!estimate);
        else if(shape<=1)assert(estimate==256);
        else if(shape!=3)assert(!estimate);
        Bytes dst(ref.size(),77);
        auto before=source;
        blocks::convert<K>(dst.data()+align,ds,source.data()+align,ss,width,height,mix);
        assert(dst==ref && before==source);
        ++count;
    }
    return count;
}
int main(){
    unsigned n=test<4>()+test<8>()+test<16>();
    assert(n==4320);
    std::printf("BLOCK6I_PASS %u synthetic band tests\n",n);
}
