// Compact batch kernel. Inputs are validated, contiguous uint32 arrays from sweep6e.py.
#ifdef _WIN32
int _fltused=0;
#define API __declspec(dllexport)
#else
#define API
#endif
typedef unsigned U;
typedef unsigned long long Wide;

static U cumulative(const U **rows,U i) {
    return rows[0][i]+rows[1][i]+rows[2][i]+rows[3][i]+rows[4][i]+rows[5][i]+rows[6][i];
}

static U rank_index(const U **rows,U high,U rank) {
    U low=0;
    while(low<high) {
        U mid=(high+low)/2;
        if(cumulative(rows,mid)<rank) low=mid+1;
        else high=mid;
    }
    return low;
}

static U rate(U count,U total) {
    Wide numerator=10000ULL*count;
    if(2*(numerator%total)==total) return 10001+count;
    return (U)((numerator+total/2)/total);
}

API int batch(U n,U width,const U *axis,const U *cdf,const U *words,
              U below100,U below1000,U *out) {
    if(!n || n>256 || !width || width>262144 || below100>width || below1000>width)
        return 1;
    for(U trial=0;trial<500;trial++) {
        const U *rows[7];
        U total=0;
        for(U j=0;j<7;j++) {
            // Same 27+26 bits used by CPython Random.random for equal weights.
            Wide sample=((Wide)(words[0]>>5)<<26)+(words[1]>>6);
            words+=2;
            U id=(U)(((double)sample/9007199254740992.0)*n);
            if(id>=n) return 2;
            rows[j]=cdf+id*width;
            total+=rows[j][width-1];
        }
        if(!total || total>458752) return 3;
        U mid=rank_index(rows,width-1,(total+1)/2);
        U right=mid;
        if(!(total%2) && cumulative(rows,mid)==total/2)
            right=rank_index(rows,width-1,total/2+1);
        *out++=axis[mid]+axis[right];
        *out++=axis[rank_index(rows,width-1,(total*95+99)/100)];
        *out++=rate(total-(below100?cumulative(rows,below100-1):0),total);
        *out++=rate(total-(below1000?cumulative(rows,below1000-1):0),total);
        *out++=total;
    }
    return 0;
}
// In-place three-way selection. Duplicate keys share a rank interval.
static U select_value(U *a,U k) {
    U l=0,r=500;
    while(r-l>1) {
        U pivot=a[l+(r-l)/2],i=l,lo=l,hi=r;
        while(i<hi) {
            U v=a[i];
            if(v<pivot) { a[i++]=a[lo]; a[lo++]=v; }
            else if(v>pivot) { a[i]=a[--hi]; a[hi]=v; }
            else i++;
        }
        if(k<lo) r=lo;
        else if(k>=hi) l=hi;
        else return pivot;
    }
    return a[k];
}

// Input rates must be rounded first. Preserve original row order for median type ties.
API void summary(const U *data,U *scratch,U *out) {
    const U ranks[4]={24,249,250,474};
    for(U c=0;c<4;c++) {
        for(U i=0;i<500;i++) scratch[i]=data[i*5+c];
        for(U j=0;j<4;j++) {
            U v=select_value(scratch,ranks[j]);
            *out++=v;
            if(!c && (j==0 || j==3)) {
                U offset=ranks[j];
                for(U i=0;i<500;i++) offset-=scratch[i]<v;
                for(U i=0;i<500;i++) {
                    if(data[i*5]==v && !offset--) { *out++=data[i*5+4]%2; break; }
                }
            }
        }
    }
}
