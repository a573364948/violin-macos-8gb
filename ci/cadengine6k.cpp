// Fixed public workload, time unit us. No device I/O.
#include <algorithm>
#include <array>
#include <chrono>
#include <iostream>
#include <thread>
#include <vector>
#include <stdexcept>
using namespace std;
struct Task { int prep, copy; };
struct Result { int elapsed=0, late=0; };
using Work = array<vector<Task>,4>;
array<Work,24> work;
array<Work,8> base;
array<vector<int>,4> periods;
array<Result,1152> results;
int number(int lo,int hi){
    int x;
    if(!(cin>>x) || x<lo || x>hi) throw runtime_error("invalid input");
    return x;
}
void read_data(){
    for(auto& seq:periods){
        seq.resize(number(1,4096));
        for(auto& v:seq)v=number(6500,21000);
    }
    for(auto& w:work){
        int total=0;
        long long duration=0;
        for(auto& g:w){
            g.resize(number(1,1769));
            total+=int(g.size());
            for(auto& t:g){
                t={number(0,500000)*10,number(0,500000)*10};
                duration+=t.prep+t.copy;
            }
        }
        if(total!=1769 || duration>500000000)throw runtime_error("invalid load");
    }
}
void read_base(){
    for(auto& w:base){
        int total=0;
        long long duration=0;
        for(auto& g:w){
            g.resize(number(1,1769));
            total+=int(g.size());
            for(auto& t:g){
                t={number(0,192000000),number(0,192000000)};
                duration+=t.prep+t.copy;
            }
        }
        if(total!=1769 || duration>15000000000LL)throw runtime_error("invalid raw load");
    }
}
void scale(){
    if(base[0][0].empty())throw runtime_error("missing raw load");
    for(int k=0;k<3;++k){
        int denom=384*number(1000,10000);
        for(int i=0;i<8;++i){
            auto& w=work[i*3+k];
            w=base[i];
            for(auto& g:w)for(auto& t:g){
                t.prep=int((t.prep*1000LL+denom-1)/denom)*10;
                t.copy=(t.copy+383)/384*10;
            }
        }
    }
}
template<int mode>
Result run(const Work& w,const vector<int>& seq,size_t offset){
    Result r;
    for(const auto& tasks:w){
        int now=0,freed=0,edge=0;
        size_t i=offset;
        for(auto t:tasks){
            int ready=now+t.prep;
            if(mode!=2)ready=max(ready,freed);
            int submit=max(ready+t.copy,freed);
            while(edge<=submit){
                edge+=seq[i];
                if(++i==seq.size())i=0;
            }
            freed=(edge+seq[i]+9)/10*10;
            r.late+=edge-now>33333;
            now=mode==0?freed:submit;
        }
        r.elapsed+=freed;
    }
    return r;
}
void chunk(int first,int last){
    for(int k=first;k<last;++k){
        auto& w=work[k/16];
        auto& s=periods[(k/4)%4];
        size_t i=(k%4)*s.size()/4;
        results[k*3]=run<0>(w,s,i);
        results[k*3+1]=run<1>(w,s,i);
        results[k*3+2]=run<2>(w,s,i);
    }
}
int main(){
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    try {
        read_data();
        for(int count;cin>>count;){
            if(count==0){read_data();continue;}
            if(count==-1){read_base();continue;}
            if(count==-2){scale();continue;}
            if(count!=1 && count!=4)return 2;
            auto start=chrono::steady_clock::now();
            vector<thread> threads;
            for(int i=1;i<count;++i)threads.emplace_back(chunk,i*384/count,(i+1)*384/count);
            chunk(0,384/count);
            for(auto& t:threads)t.join();
            cout<<chrono::duration_cast<chrono::nanoseconds>(chrono::steady_clock::now()-start).count();
            for(auto r:results)cout<<' '<<r.elapsed<<' '<<r.late;
            cout<<endl;
        }
    } catch(const exception&){return 1;}
}
