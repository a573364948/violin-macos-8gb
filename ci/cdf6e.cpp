// Exact order statistics from pooled per-session histograms. No external libraries.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstddef>
#include <vector>

extern "C" int replay(unsigned n, unsigned r, const unsigned* lengths, const unsigned* data,
                      size_t data_size, const unsigned char* draws, unsigned* output) {
    if(!n||n>256||!r||r>100000)return 2;
    std::vector<std::vector<unsigned>> samples(n);
    std::vector<unsigned> axis;
    unsigned index=0;
    for(auto &s:samples) {
        unsigned size=lengths[index++];
        if(axis.size()+size>data_size||!size||size>65536||axis.size()+size>262144)return 2;
        s.resize(size);
        for(auto &t:s) {
            t=data[axis.size()];
            if(t>3600000)return 2;
            axis.push_back(t);
        }
        std::sort(s.begin(),s.end());
    }
    if(axis.size()!=data_size)return 2;
    std::sort(axis.begin(),axis.end());
    axis.erase(std::unique(axis.begin(),axis.end()),axis.end());
    if(axis.size()*n>8000000)return 2;
    std::vector<std::vector<unsigned>> cdf(n);
    for(unsigned i=0;i<n;++i) {
        auto &s=samples[i];
        unsigned j=0;
        cdf[i].reserve(axis.size());
        for(auto t:axis) {
            while(j<s.size() && s[j]<=t)++j;
            cdf[i].push_back(j);
        }
    }
    for(unsigned trial=0;trial<r;++trial) {
        std::array<unsigned,7> ids{};
        unsigned total=0;
        for(auto &i:ids) {
            i=*draws++;
            if(i>=n)return 2;
            total+=samples[i].size();
        }
        auto upto=[&](size_t idx){
            unsigned result=0;
            for(auto i:ids)result+=cdf[i][idx];
            return result;
        };
        auto select=[&](unsigned rank){
            size_t lo=0,hi=axis.size()-1;
            while(lo<hi) {
                size_t mid=lo+(hi-lo)/2;
                if(upto(mid)<rank)lo=mid+1;
                else hi=mid;
            }
            return axis[lo];
        };
        auto count=[&](unsigned threshold){
            auto i=std::lower_bound(axis.begin(),axis.end(),threshold)-axis.begin();
            return i?total-upto(i-1):total;
        };
        *output++=select((total+1)/2)+select(total/2+1);
        *output++=select((total*95+99)/100);
        // Exact centipercent rounding except ties: delegate binary64 ties to Python.
        auto rate=[&](unsigned k){
            const uint64_t numerator=10000ULL*k;
            if(2*(numerator%total)==total)return 10001u+k;
            return unsigned((numerator+total/2)/total);
        };
        *output++=rate(count(100));
        *output++=rate(count(1000));
        *output++=total;
    }
    return 0;
}
