// Evaluate all three write outcomes together. Only original success can retire.
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif
typedef unsigned U;
static U high(U a,U b){return a>b?a:b;}
API void grid(U n,const U *policies,U nd,const U *due,U nl,const U *delivery,U nj,const U *jitter,U *out){
    for(U k=0;k<n;k++,policies+=3,out+=5){
        const U notify=policies[0],period=policies[1],count=policies[2];
        U recovered=0,attempts=0,calls=0,worst=0,delivered=0;
        for(U i=0;i<nd;i++)for(U j=0;j<nj;j++){
            U d=due[i],offset=jitter[j];
            U before=(count && d>offset)?(d-offset)/period:0;
            if(before>count)before=count;
            U next=before<count?(before+1)*period+offset-d:0;
            for(U m=0;m<nl;m++){
                U extra=notify?delivery[m]:0;
                U lag=extra && (!next || extra<next)?extra:next;
                // Rewritten writer cannot retire. A coincident delivery is one call.
                U same=extra && count && d+extra>offset &&
                       d+extra<=offset+period*count && (d+extra-offset)%period==0;
                U rewrite=count+(extra && !same);
                calls=high(calls,rewrite);
                attempts+=count+rewrite+before+(lag!=0);
                recovered+=lag!=0;
                worst=high(worst,lag);
                if(delivery[m])delivered=high(delivered,lag);
            }
        }
        out[0]=recovered;out[1]=attempts;out[2]=calls;out[3]=worst;out[4]=delivered;
    }
}
