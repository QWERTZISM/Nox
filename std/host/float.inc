int nx_py_format_g(double value,int precision){
    if(precision<1)precision=1;
    if(precision>17)precision=17;
    int n=snprintf(result,sizeof(result),"%.*g",precision,value);
    return n<0||n>=(int)sizeof(result)?-1:n;
}
/* Shortest round-trip %g, exact fallback: binary-search the
   smallest precision in [1,max_precision] whose candidate
   parses back to the same value, then leave that candidate
   in result[] for nx_byte(). Round-trip is monotone in
   precision: the (p+1)-digit candidate is at least as close
   to value as the p-digit one (which is also a (p+1)-digit
   decimal), so if the p-digit form lands in value's
   rounding interval the (p+1)-digit form does too. That
   makes the binary search exact -- same output string as
   the old linear 1..17 probe loop in pyi_double_text --
   with ~5 snprintf+strtod probes instead of up to 17
   (float_format measured 1347 ms vs Rust Ryu 49.8; this is
   a major speedup, not Ryu-class, and is labelled so).
   as_float checks round-trip through float (format_f32,
   max_precision 9). If no precision round-trips (not
   expected for binary64/17 or binary32/9 with a correct
   libc), the max-precision candidate is returned, matching
   the old loop's break-at-max. */
static int format_g_roundtrips(double value,int precision,
                               int as_float){
    char buf[64];
    int n=snprintf(buf,sizeof(buf),"%.*g",precision,value);
    if(n<0||n>=(int)sizeof(buf))return 0;
    double back=strtod(buf,NULL);
    if(as_float)return (float)back==(float)value;
    return back==value;
}

/* Shortest round-trip fast path (Ryu/Grisu-class interval
   method, derived here; no third-party code or tables):
   extract the correctly rounded P-digit decimal (P=17 for
   binary64, 9 for binary32) by scaling in long double
   (>=64-bit mantissa: x87 80-bit or quad), then binary-
   search the smallest length L whose correctly rounded
   L-digit candidate lies inside value's rounding interval
   ((prev+value)/2, (value+next)/2), evaluated in long
   double. The output string is byte-identical to the
   snprintf/strtod binary search below, which remains the
   fallback for every case the fast path cannot decide
   with a wide safety margin:
   - scaled fraction within 0.04 of 1/2 (P-digit rounding
     ambiguous at long-double precision; the scaled
     value's error is <2^-62 relative, i.e. <0.025
     absolute at 1e17): resolved with double-double
     long-double arithmetic (~2^-109 relative, no
     soft-float libcalls), else fallback;
   - candidate within 2^-58 relative of an interval
     boundary (candidate evaluation error is <2^-62
     relative; boundaries are exact in long double):
     resolved double-double, else fallback; exact
     boundary ties always fall back, so
     tie-to-even is decided by the exact path;
   - remainder exactly half when rounding P digits down
     to L: decided by the sign of (scaled - D), itself
     resolved double-double when the fraction is within
     0.02 of 0/1, else fallback. (Where long double is
     quad, the margins shrink instead and the ambiguous
     cases simply fall back; they are then vanishingly
     rare.)
   Powers of ten are computed lazily per exponent
   (strtold) and cached thread-locally, like result[]; a
   program that formats one float pays for only the
   exponents it uses. Platforms where long double is
   just double (Windows, macOS arm64) compile only the
   exact fallback. */
#if LDBL_MANT_DIG>=64
#define NX_POW10_OFF 350
#if defined(__GNUC__)||defined(__clang__)
#define NX_ALWAYS_INLINE static inline __attribute__((always_inline))
#else
#define NX_ALWAYS_INLINE static inline
#endif
/* Inline cache lookups: the out-of-line versions returned
   long double / NxDD through stack memory and cost ~25 ns
   of the ~220 ns format (gprof: nx_pow10 3.5 calls and
   nx_round_digits 3.2 calls per format). The fill paths
   stay out of line; a hit is one TLS byte test and load. */
static _Thread_local long double nx_pow10_ld[701];
static _Thread_local unsigned char nx_pow10_ld_ready[701];
static long double nx_pow10_fill(int k){
    int at=k+NX_POW10_OFF;
    char buf[16];
    snprintf(buf,sizeof(buf),"1e%d",k);
    nx_pow10_ld[at]=strtold(buf,NULL);
    nx_pow10_ld_ready[at]=1;
    return nx_pow10_ld[at];
}
NX_ALWAYS_INLINE long double nx_pow10(int k){
    int at=k+NX_POW10_OFF;
    return nx_pow10_ld_ready[at]?nx_pow10_ld[at]
                                :nx_pow10_fill(k);
}
/* Truncating long double -> u64 for the scaled values here
   (0 <= x < 1e18). The plain cast makes gcc bracket
   fistpll with fnstcw/fldcw rounding-mode changes, which
   serialise the x87 pipeline; reading the 80-bit fields
   directly is a few integer ops. Other long double
   formats keep the cast. */
NX_ALWAYS_INLINE unsigned long long nx_ld_trunc_u64(
        long double x){
#if LDBL_MANT_DIG==64 && (defined(__x86_64__) || \
        defined(__i386__))
    unsigned char bytes[16];
    unsigned long long mant;
    unsigned short exp;
    memcpy(bytes,&x,10);
    memcpy(&mant,bytes,8);
    memcpy(&exp,bytes+8,2);
    exp&=0x7fff;
    if(exp<16383)return 0;
    int shift=(int)exp-16383-63;
    return shift>=0?mant<<(unsigned)shift
                   :mant>>(unsigned)(-shift);
#else
    return (unsigned long long)x;
#endif
}
#if LDBL_MANT_DIG==64
#define NX_HAVE_DD 1
/* Double-double long double (hi+lo, ~128-bit mantissa)
   for the ambiguous cases above. Dekker splitting with
   factor 2^32+1 is exact for a 64-bit mantissa; measured
   worst relative error 2^-109 over 10^-340..10^340
   against __float128 in testing (the shipped code has
   no __float128 dependency, so no soft-float routines
   are linked into float-formatting programs). */
typedef struct{long double hi,lo;} NxDD;
NX_ALWAYS_INLINE NxDD nx_dd_norm(long double hi,
                                 long double lo){
    long double s=hi+lo;
    NxDD r;r.hi=s;r.lo=lo-(s-hi);return r;
}
NX_ALWAYS_INLINE NxDD nx_dd_two_prod(long double x,
                                     long double y){
    const long double split=4294967297.0L; /* 2^32+1 */
    long double xs=x*split,xh=xs-(xs-x),xl=x-xh;
    long double ys=y*split,yh=ys-(ys-y),yl=y-yh;
    long double pr=x*y;
    long double e=((xh*yh-pr)+xh*yl+xl*yh)+xl*yl;
    return nx_dd_norm(pr,e);
}
NX_ALWAYS_INLINE NxDD nx_dd_mul_d(NxDD a,long double x){
    NxDD pr=nx_dd_two_prod(x,a.hi);
    return nx_dd_norm(pr.hi,pr.lo+x*a.lo);
}
static _Thread_local NxDD nx_pow10_dd[701];
static _Thread_local unsigned char nx_pow10_dd_ready[701];
static NxDD nx_pow10_dd_fill(int k){
    int at=k+NX_POW10_OFF;
    NxDD r;r.hi=1.0L;r.lo=0.0L;
    if(k>=0){
        for(int i=0;i<k;i++){
            NxDD pr=nx_dd_two_prod(r.hi,10.0L);
            r=nx_dd_norm(pr.hi,pr.lo+r.lo*10.0L);
        }
    }else{
        for(int i=0;i<-k;i++){
            long double q1=r.hi/10.0L;
            NxDD pr=nx_dd_two_prod(q1,10.0L);
            long double rem=(r.hi-pr.hi)+(r.lo-pr.lo);
            r=nx_dd_norm(q1,rem/10.0L);
        }
    }
    nx_pow10_dd[at]=r;
    nx_pow10_dd_ready[at]=1;
    return r;
}
NX_ALWAYS_INLINE NxDD nx_pow10_double_double(int k){
    int at=k+NX_POW10_OFF;
    return nx_pow10_dd_ready[at]?nx_pow10_dd[at]
                                :nx_pow10_dd_fill(k);
}
#endif /* LDBL_MANT_DIG==64 */
static const unsigned long long nx_pow10_u64[19]={
    1ULL,10ULL,100ULL,1000ULL,10000ULL,100000ULL,1000000ULL,
    10000000ULL,100000000ULL,1000000000ULL,10000000000ULL,
    100000000000ULL,1000000000000ULL,10000000000000ULL,
    100000000000000ULL,1000000000000000ULL,
    10000000000000000ULL,100000000000000000ULL,
    1000000000000000000ULL};
/* Round the P-digit integer D (true scaled value is
   D+delta, |delta|<1/2) to L digits. delta_sign is the
   sign of delta as resolved by the caller from the
   scaled fraction, 0 if unresolved (resolved here
   double-double when needed). Returns 0, or -1 to fall
   back. *out_e10 adjusts if rounding carries to 10^L. */
NX_ALWAYS_INLINE int nx_round_digits(double a,int P,int e10,
        unsigned long long D,
        int *delta_sign,int L,
        unsigned long long *out_c,int *out_e10){
    int drop=P-L;
    unsigned long long div=nx_pow10_u64[drop];
    unsigned long long c,rem;
    /* Literal divisors: the compiler turns each into a
       multiply-high sequence instead of a div instruction
       (this runs ~3 times per format). */
    switch(drop){
    case 0:c=D;rem=0;break;
    case 1:c=D/10ULL;rem=D%10ULL;break;
    case 2:c=D/100ULL;rem=D%100ULL;break;
    case 3:c=D/1000ULL;rem=D%1000ULL;break;
    case 4:c=D/10000ULL;rem=D%10000ULL;break;
    case 5:c=D/100000ULL;rem=D%100000ULL;break;
    case 6:c=D/1000000ULL;rem=D%1000000ULL;break;
    case 7:c=D/10000000ULL;rem=D%10000000ULL;break;
    case 8:c=D/100000000ULL;rem=D%100000000ULL;break;
    case 9:c=D/1000000000ULL;rem=D%1000000000ULL;break;
    case 10:c=D/10000000000ULL;rem=D%10000000000ULL;break;
    case 11:c=D/100000000000ULL;rem=D%100000000000ULL;break;
    case 12:c=D/1000000000000ULL;rem=D%1000000000000ULL;break;
    case 13:c=D/10000000000000ULL;rem=D%10000000000000ULL;break;
    case 14:c=D/100000000000000ULL;rem=D%100000000000000ULL;break;
    case 15:c=D/1000000000000000ULL;rem=D%1000000000000000ULL;break;
    default:c=D/10000000000000000ULL;rem=D%10000000000000000ULL;break;
    }
    if(drop>0&&rem==div/2){
        if(!*delta_sign){
#ifdef NX_HAVE_DD
            NxDD qs=nx_dd_mul_d(
                nx_pow10_double_double(P-1-e10),
                (long double)a);
            long double diff=(qs.hi-(long double)D)+qs.lo;
            if(diff>1e-7L)*delta_sign=1;
            else if(diff<-1e-7L)*delta_sign=-1;
            else return -1;
#else
            return -1;
#endif
        }
        if(*delta_sign>0)c++;
    }else if(rem>div/2)c++;
    int ce=e10;
    if(c>=nx_pow10_u64[L]){c/=10;ce++;}
    *out_c=c;*out_e10=ce;
    return 0;
}
/* Fixed-width decimal digits: cand has exactly L digits
   (L<=17). Split into 8-digit chunks and write two digits
   at a time from the pair table; the old t%10 loop was a
   dependent multiply-high chain of L steps. */
static const char nx_digit_pairs[] =
    "00010203040506070809" "10111213141516171819"
    "20212223242526272829" "30313233343536373839"
    "40414243444546474849" "50515253545556575859"
    "60616263646566676869" "70717273747576777879"
    "80818283848586878889" "90919293949596979899";
NX_ALWAYS_INLINE void nx_write8(char *out,unsigned int x){
    unsigned int a=x/10000,b=x-a*10000;
    unsigned int a1=a/100,b1=b/100;
    memcpy(out,nx_digit_pairs+(a1<<1),2);
    memcpy(out+2,nx_digit_pairs+((a-a1*100)<<1),2);
    memcpy(out+4,nx_digit_pairs+(b1<<1),2);
    memcpy(out+6,nx_digit_pairs+((b-b1*100)<<1),2);
}
NX_ALWAYS_INLINE void nx_write_digits(char *out,
        unsigned long long cand,int L){
    char tmp[17];
    unsigned int lo=(unsigned int)(cand%100000000ULL);
    unsigned long long t=cand/100000000ULL;
    unsigned int mid=(unsigned int)(t%100000000ULL);
    tmp[0]=(char)('0'+(unsigned int)(t/100000000ULL));
    nx_write8(tmp+1,mid);
    nx_write8(tmp+9,lo);
    memcpy(out,tmp+(17-L),(size_t)L);
}
/* Shared probe/format tail for the long double and
   integer digit extractions. Returns the length in
   result[], -1 to fall back to snprintf/strtod, or -2
   (integer path only) to retry through long double. */
struct NxFmt {
    int P,neg,e10,as_float,int_path,delta_sign;
    int blo_decisive,bhi_decisive;
    unsigned long long D,blo_i,bhi_i;
    double a;
    long double la,prev,next;
};
static int format_from_digits(struct NxFmt *f){
    int P=f->P,e10=f->e10;
    int loL=1,hiL=P;
    {   /* Trailing zeros of D lower the search ceiling:
           that candidate is the same decimal as D. */
        unsigned long long t=f->D;
        int tz=0;
        while(t%10==0){t/=10;tz++;}
        if(P-tz<hiL)hiL=P-tz;
        if(hiL<1)hiL=1;
    }
    /* Probe order: P-2 first (most values need P-1 or P
       digits, or P-2), then the adjacent length on the
       side the first probe left open -- P-3 when P-2
       round-tripped, P-1 when it did not -- which settles
       the common cases in two probes; anything shorter
       falls back to binary search below. */
    int stage=0;
    while(loL<hiL){
        int L;
        if(stage==0&&hiL-loL>=2){
            L=P-2;
            if(L>=hiL)L=hiL-1;
            if(L<=loL)L=loL+(hiL-loL)/2;
            stage=1;
        }else if(stage==1&&hiL-loL>=2){
            L=hiL<=P-2?hiL-1:loL;
            if(L<=loL||L>=hiL)L=loL+(hiL-loL)/2;
            stage=2;
        }else L=loL+(hiL-loL)/2;
        unsigned long long c;
        int ce;
        if(nx_round_digits(f->a,P,e10,f->D,&f->delta_sign,
                           L,&c,&ce))
            return f->int_path?-2:-1;
        unsigned long long C=c*nx_pow10_u64[P-L+(ce-e10)];
        int ok;
        if((!f->blo_decisive&&
            (C==f->blo_i||C==f->blo_i+1))||
           (!f->bhi_decisive&&
            (C==f->bhi_i||C==f->bhi_i-1))){
            if(f->int_path)return -2;
            if(f->as_float)return -1;
#ifdef NX_HAVE_DD
            long double bound_lo=(f->prev+f->la)*0.5L;
            long double bound_hi=isinf((double)f->next)
                ?f->la+(f->la-f->prev)*0.5L
                :(f->next+f->la)*0.5L;
            NxDD qcv=nx_dd_mul_d(
                nx_pow10_double_double(ce-L+1),
                (long double)c);
            long double dlo=(qcv.hi-bound_lo)+qcv.lo;
            long double dhi=(qcv.hi-bound_hi)+qcv.lo;
            long double qm=f->la*0x1p-90L;
            if(dlo>qm&&dhi<-qm)ok=1;
            else if(dlo<-qm||dhi>qm)ok=0;
            else return -1;
#else
            return -1;
#endif
        }else ok=C>f->blo_i&&C<f->bhi_i;
        if(ok)hiL=L;else loL=L+1;
    }
    int L=loL;
    unsigned long long cand;
    int cand_e10;
    if(nx_round_digits(f->a,P,e10,f->D,&f->delta_sign,L,
                       &cand,&cand_e10))
        return f->int_path?-2:-1;
    if(cand<nx_pow10_u64[L-1])return f->int_path?-2:-1;
    /* Format with %g notation rules at precision L. */
    char digits[20];
    nx_write_digits(digits,cand,L);
    int nd=L;
    char *o=result;
    if(f->neg)*o++='-';
    if(cand_e10<-4||cand_e10>=L){
        *o++=digits[0];
        if(nd>1){
            *o++='.';
            memcpy(o,digits+1,(size_t)(nd-1));
            o+=nd-1;
        }
        *o++='e';
        *o++=cand_e10<0?'-':'+';
        int ae=cand_e10<0?-cand_e10:cand_e10;
        if(ae>=100)*o++=(char)('0'+ae/100);
        if(ae>=10)*o++=(char)('0'+(ae/10)%10);
        else *o++='0';
        *o++=(char)('0'+ae%10);
    }else if(cand_e10>=0){
        int intd=cand_e10+1;
        if(nd<=intd){
            memcpy(o,digits,(size_t)nd);o+=nd;
            for(int i=nd;i<intd;i++)*o++='0';
        }else{
            memcpy(o,digits,(size_t)intd);o+=intd;
            *o++='.';
            memcpy(o,digits+intd,(size_t)(nd-intd));
            o+=nd-intd;
        }
    }else{
        *o++='0';*o++='.';
        for(int i=0;i<-cand_e10-1;i++)*o++='0';
        memcpy(o,digits,(size_t)nd);o+=nd;
    }
    *o=0;
    return (int)(o-result);
}
/* Long double digit extraction. Returns the length
   written to result[], or -1 to fall back to the exact
   snprintf/strtod search. */
static int format_shortest_ld(double value,int max_precision,
                              int as_float){
    if(!isfinite(value)||value==0.0)return -1;
    if(as_float){
        if(max_precision!=9||(double)(float)value!=value)
            return -1;
    }else if(max_precision!=17)return -1;
    int P=max_precision;
    int neg=value<0;
    double a=neg?-value:value;
    unsigned long long bits;
    memcpy(&bits,&a,sizeof(bits));
    int bexp=(int)(bits>>52)&0x7ff;
    int e10;
    if(bexp==0){ /* subnormal: exact scale by 2^64 first */
        double s=a*18446744073709551616.0;
        unsigned long long sb;
        memcpy(&sb,&s,sizeof(sb));
        e10=(int)(((int)(sb>>52)&0x7ff)-1023-64)
            *0.3010299956639812-1;
    }else{
        e10=(int)((bexp-1023)*0.3010299956639812);
        if(bexp<1023)e10--;
    }
    long double la=(long double)a;
    long double lo_bound=P==17?1e16L:1e8L;
    long double hi_bound=P==17?1e17L:1e9L;
    long double pow10k=nx_pow10(P-1-e10);
    long double scaled=la*pow10k;
    int guard=0;
    while(scaled>=hi_bound||scaled<lo_bound){
        e10+=scaled>=hi_bound?1:-1;
        if(++guard>4)return -1;
        /* Recompute rather than divide/multiply by 10, so
           scaled carries only one product rounding. */
        pow10k=nx_pow10(P-1-e10);
        scaled=la*pow10k;
    }
    unsigned long long D=nx_ld_trunc_u64(scaled);
    long double frac=scaled-(long double)(long long)D;
#if LDBL_MANT_DIG>64
    if(frac>0.499999999L&&frac<0.500000001L)return -1;
    else if(frac>0.5L)D++;
#else
    if(frac>0.46L&&frac<0.54L){
#ifdef NX_HAVE_DD
        NxDD qs=nx_dd_mul_d(nx_pow10_double_double(P-1-e10),
                            (long double)a);
        unsigned long long qd=nx_ld_trunc_u64(qs.hi);
        long double qf=(qs.hi-(long double)(long long)qd)
            +qs.lo;
        if(qf<0.0L){qd--;qf+=1.0L;}
        if(qf>=1.0L){qd++;qf-=1.0L;}
        if(qf>0.499999999L&&qf<0.500000001L)return -1;
        D=qd;frac=qf;
        if(qf>0.5L)D++;
#else
        return -1;
#endif
    }else if(frac>0.5L)D++;
#endif
    if(D>=nx_pow10_u64[P]){
        D/=10;e10++;
        pow10k=nx_pow10(P-1-e10);
    }
    if(D<nx_pow10_u64[P-1])return -1;
    /* Rounding interval boundaries, exact in long double. */
    double prev,next;
    unsigned int fb=0;
    if(as_float){
        float f=(float)a;
        unsigned int pb,nb;
        float pf,nf;
        memcpy(&fb,&f,sizeof(fb));
        pb=fb-1;nb=fb+1;
        memcpy(&pf,&pb,sizeof(pf));
        memcpy(&nf,&nb,sizeof(nf));
        prev=(double)pf;next=(double)nf;
    }else{
        unsigned long long pb=bits-1,nb=bits+1;
        memcpy(&prev,&pb,sizeof(prev));
        memcpy(&next,&nb,sizeof(next));
    }
    /* Half-widths of the interval in scaled units: the
       spacing to prev/next is a power of two, equal on
       both sides except at a binade boundary (mantissa
       zero), where the lower spacing halves. The exact
       unscaled bounds are only needed by the rare
       double-double branch below and are formed there. */
    double ulp=isinf(next)?a-prev:next-a;
    /* ulp*0.5 in double would underflow for subnormal
       spacings; halve in long double instead. */
    long double w_hi=(long double)ulp*0.5L*pow10k;
    int binade=as_float
        ?((fb&0x7fffffu)==0&&((fb>>23)&0xff)>=1)
        :((bits&0xfffffffffffffULL)==0&&bexp>=1);
    long double w_lo=binade?w_hi*0.5L:w_hi;
    /* Integer form of the interval in scaled units
       (candidate C at L digits is the integer
       c*10^(P-L) here, up to the carry digit): C lies
       inside (bound_lo,bound_hi) exactly when
       blo_i < C < bhi_i, with blo_i=floor of the scaled
       lower bound and bhi_i=ceil of the scaled upper
       bound. The scaled bounds carry <0.013 absolute
       error (scaled's pow10 and product roundings at
       1e17; the half-widths are exact powers of two
       times the same pow10), so when a bound's fraction is
       clear of 0/1 by 0.02 its floor/ceil is exact and
       the integer compare decides; an adjacent candidate
       next to an unclear bound is resolved double-double
       (or falls back for as_float, whose exact path
       checks (float)strtod(candidate), a double rounding
       that can differ from direct float-interval
       rounding within half a binary64 ulp of a float
       midpoint -- far inside one scaled unit, so only
       the adjacent-candidate case can be affected).
       This replaces a long double multiply and two
       compares per probe with one u64 multiply. */
    long double blo_scaled=scaled-w_lo;
    long double bhi_scaled=scaled+w_hi;
    unsigned long long blo_i=nx_ld_trunc_u64(blo_scaled);
    unsigned long long bhi_floor=nx_ld_trunc_u64(bhi_scaled);
    long double blo_frac=blo_scaled
        -(long double)(long long)blo_i;
    long double bhi_frac=bhi_scaled
        -(long double)(long long)bhi_floor;
    unsigned long long bhi_i=bhi_floor+(bhi_frac>0.0L);
    int blo_decisive=blo_frac>0.02L&&blo_frac<0.98L;
    int bhi_decisive=bhi_frac>0.02L&&bhi_frac<0.98L;
    struct NxFmt f;
    f.P=P;f.neg=neg;f.e10=e10;f.as_float=as_float;
    f.int_path=0;f.D=D;f.blo_i=blo_i;f.bhi_i=bhi_i;
    f.blo_decisive=blo_decisive;
    f.bhi_decisive=bhi_decisive;
    f.a=a;f.la=la;f.prev=(long double)prev;
    f.next=(long double)next;
    /* delta sign from the scaled fraction, as the old
       in-probe resolution did: clear of 0/1/2 by the
       scaled error margin, else unresolved. */
    f.delta_sign=frac>0.02L&&frac<0.5L?1
        :frac>0.5L&&frac<0.98L?-1:0;
    return format_from_digits(&f);
}
#if defined(__SIZEOF_INT128__)
/* 10^k as 128-bit fixed point: T*2^shift, T in
   [2^127,2^128), k=-300..348. Generated with exact
   rational arithmetic (round to nearest); no
   third-party table. */
static const unsigned long long nx_pow10_i128_hi[649]={
    0xab70fe17c79ac6caULL,0xd64d3d9db981787dULL,0x85f0468293f0eb4eULL,0xa76c582338ed2621ULL,0xd1476e2c07286faaULL,0x82cca4db847945caULL,0xa37fce126597973cULL,0xcc5fc196fefd7d0cULL,0xff77b1fcbebcdc4fULL,0x9faacf3df73609b1ULL,0xc795830d75038c1dULL,0xf97ae3d0d2446f25ULL,
    0x9becce62836ac577ULL,0xc2e801fb244576d5ULL,0xf3a20279ed56d48aULL,0x9845418c345644d6ULL,0xbe5691ef416bd60cULL,0xedec366b11c6cb8fULL,0x94b3a202eb1c3f39ULL,0xb9e08a83a5e34f07ULL,0xe858ad248f5c22c9ULL,0x91376c36d99995beULL,0xb58547448ffffb2dULL,0xe2e69915b3fff9f9ULL,
    0x8dd01fad907ffc3bULL,0xb1442798f49ffb4aULL,0xdd95317f31c7fa1dULL,0x8a7d3eef7f1cfc52ULL,0xad1c8eab5ee43b66ULL,0xd863b256369d4a40ULL,0x873e4f75e2224e68ULL,0xa90de3535aaae202ULL,0xd3515c2831559a83ULL,0x8412d9991ed58091ULL,0xa5178fff668ae0b6ULL,0xce5d73ff402d98e3ULL,
    0x80fa687f881c7f8eULL,0xa139029f6a239f72ULL,0xc987434744ac874eULL,0xfbe9141915d7a922ULL,0x9d71ac8fada6c9b5ULL,0xc4ce17b399107c22ULL,0xf6019da07f549b2bULL,0x99c102844f94e0fbULL,0xc0314325637a1939ULL,0xf03d93eebc589f88ULL,0x96267c7535b763b5ULL,0xbbb01b9283253ca2ULL,
    0xea9c227723ee8bcbULL,0x92a1958a7675175fULL,0xb749faed14125d36ULL,0xe51c79a85916f484ULL,0x8f31cc0937ae58d2ULL,0xb2fe3f0b8599ef07ULL,0xdfbdcece67006ac9ULL,0x8bd6a141006042bdULL,0xaecc49914078536dULL,0xda7f5bf590966848ULL,0x888f99797a5e012dULL,0xaab37fd7d8f58178ULL,
    0xd5605fcdcf32e1d6ULL,0x855c3be0a17fcd26ULL,0xa6b34ad8c9dfc06fULL,0xd0601d8efc57b08bULL,0x823c12795db6ce57ULL,0xa2cb1717b52481edULL,0xcb7ddcdda26da268ULL,0xfe5d54150b090b02ULL,0x9efa548d26e5a6e1ULL,0xc6b8e9b0709f109aULL,0xf867241c8cc6d4c0ULL,0x9b407691d7fc44f8ULL,
    0xc21094364dfb5636ULL,0xf294b943e17a2bc4ULL,0x979cf3ca6cec5b5aULL,0xbd8430bd08277231ULL,0xece53cec4a314ebdULL,0x940f4613ae5ed136ULL,0xb913179899f68584ULL,0xe757dd7ec07426e5ULL,0x9096ea6f3848984fULL,0xb4bca50b065abe63ULL,0xe1ebce4dc7f16dfbULL,0x8d3360f09cf6e4bdULL,
    0xb080392cc4349decULL,0xdca04777f541c567ULL,0x89e42caaf9491b60ULL,0xac5d37d5b79b6239ULL,0xd77485cb25823ac7ULL,0x86a8d39ef77164bcULL,0xa8530886b54dbdebULL,0xd267caa862a12d66ULL,0x8380dea93da4bc60ULL,0xa46116538d0deb78ULL,0xcd795be870516656ULL,0x806bd9714632dff6ULL,
    0xa086cfcd97bf97f3ULL,0xc8a883c0fdaf7df0ULL,0xfad2a4b13d1b5d6cULL,0x9cc3a6eec6311a63ULL,0xc3f490aa77bd60fcULL,0xf4f1b4d515acb93bULL,0x991711052d8bf3c5ULL,0xbf5cd54678eef0b6ULL,0xef340a98172aace4ULL,0x9580869f0e7aac0eULL,0xbae0a846d2195712ULL,0xe998d258869facd7ULL,
    0x91ff83775423cc06ULL,0xb67f6455292cbf08ULL,0xe41f3d6a7377eecaULL,0x8e938662882af53eULL,0xb23867fb2a35b28dULL,0xdec681f9f4c31f31ULL,0x8b3c113c38f9f37eULL,0xae0b158b4738705eULL,0xd98ddaee19068c76ULL,0x87f8a8d4cfa417c9ULL,0xa9f6d30a038d1dbcULL,0xd47487cc8470652bULL,
    0x84c8d4dfd2c63f3bULL,0xa5fb0a17c777cf09ULL,0xcf79cc9db955c2ccULL,0x81ac1fe293d599bfULL,0xa21727db38cb002fULL,0xca9cf1d206fdc03bULL,0xfd442e4688bd304aULL,0x9e4a9cec15763e2eULL,0xc5dd44271ad3cdbaULL,0xf7549530e188c128ULL,0x9a94dd3e8cf578b9ULL,0xc13a148e3032d6e7ULL,
    0xf18899b1bc3f8ca1ULL,0x96f5600f15a7b7e5ULL,0xbcb2b812db11a5deULL,0xebdf661791d60f56ULL,0x936b9fcebb25c995ULL,0xb84687c269ef3bfbULL,0xe65829b3046b0afaULL,0x8ff71a0fe2c2e6dcULL,0xb3f4e093db73a093ULL,0xe0f218b8d25088b8ULL,0x8c974f7383725573ULL,0xafbd2350644eeacfULL,
    0xdbac6c247d62a583ULL,0x894bc396ce5da772ULL,0xab9eb47c81f5114fULL,0xd686619ba27255a2ULL,0x8613fd0145877585ULL,0xa798fc4196e952e7ULL,0xd17f3b51fca3a7a0ULL,0x82ef85133de648c4ULL,0xa3ab66580d5fdaf5ULL,0xcc963fee10b7d1b3ULL,0xffbbcfe994e5c61fULL,0x9fd561f1fd0f9bd3ULL,
    0xc7caba6e7c5382c8ULL,0xf9bd690a1b68637bULL,0x9c1661a651213e2dULL,0xc31bfa0fe5698db8ULL,0xf3e2f893dec3f126ULL,0x986ddb5c6b3a76b7ULL,0xbe89523386091465ULL,0xee2ba6c0678b597fULL,0x94db483840b717efULL,0xba121a4650e4ddebULL,0xe896a0d7e51e1566ULL,0x915e2486ef32cd60ULL,
    0xb5b5ada8aaff80b8ULL,0xe3231912d5bf60e6ULL,0x8df5efabc5979c8fULL,0xb1736b96b6fd83b3ULL,0xddd0467c64bce4a0ULL,0x8aa22c0dbef60ee4ULL,0xad4ab7112eb3929dULL,0xd89d64d57a607744ULL,0x87625f056c7c4a8bULL,0xa93af6c6c79b5d2dULL,0xd389b47879823479ULL,0x843610cb4bf160cbULL,
    0xa54394fe1eedb8feULL,0xce947a3da6a9273eULL,0x811ccc668829b887ULL,0xa163ff802a3426a8ULL,0xc9bcff6034c13052ULL,0xfc2c3f3841f17c67ULL,0x9d9ba7832936edc0ULL,0xc5029163f384a931ULL,0xf64335bcf065d37dULL,0x99ea0196163fa42eULL,0xc06481fb9bcf8d39ULL,0xf07da27a82c37088ULL,
    0x964e858c91ba2655ULL,0xbbe226efb628afeaULL,0xeadab0aba3b2dbe5ULL,0x92c8ae6b464fc96fULL,0xb77ada0617e3bbcbULL,0xe55990879ddcaabdULL,0x8f57fa54c2a9eab6ULL,0xb32df8e9f3546564ULL,0xdff9772470297ebdULL,0x8bfbea76c619ef36ULL,0xaefae51477a06b03ULL,0xdab99e59958885c4ULL,
    0x88b402f7fd75539bULL,0xaae103b5fcd2a881ULL,0xd59944a37c0752a2ULL,0x857fcae62d8493a5ULL,0xa6dfbd9fb8e5b88eULL,0xd097ad07a71f26b2ULL,0x825ecc24c873782fULL,0xa2f67f2dfa90563bULL,0xcbb41ef979346bcaULL,0xfea126b7d78186bcULL,0x9f24b832e6b0f436ULL,0xc6ede63fa05d3143ULL,
    0xf8a95fcf88747d94ULL,0x9b69dbe1b548ce7cULL,0xc24452da229b021bULL,0xf2d56790ab41c2a2ULL,0x97c560ba6b0919a5ULL,0xbdb6b8e905cb600fULL,0xed246723473e3813ULL,0x9436c0760c86e30bULL,0xb94470938fa89bceULL,0xe7958cb87392c2c2ULL,0x90bd77f3483bb9b9ULL,0xb4ecd5f01a4aa828ULL,
    0xe2280b6c20dd5232ULL,0x8d590723948a535fULL,0xb0af48ec79ace837ULL,0xdcdb1b2798182244ULL,0x8a08f0f8bf0f156bULL,0xac8b2d36eed2dac5ULL,0xd7adf884aa879177ULL,0x86ccbb52ea94baeaULL,0xa87fea27a539e9a5ULL,0xd29fe4b18e88640eULL,0x83a3eeeef9153e89ULL,0xa48ceaaab75a8e2bULL,
    0xcdb02555653131b6ULL,0x808e17555f3ebf11ULL,0xa0b19d2ab70e6ed6ULL,0xc8de047564d20a8bULL,0xfb158592be068d2eULL,0x9ced737bb6c4183dULL,0xc428d05aa4751e4cULL,0xf53304714d9265dfULL,0x993fe2c6d07b7fabULL,0xbf8fdb78849a5f96ULL,0xef73d256a5c0f77cULL,0x95a8637627989aadULL,
    0xbb127c53b17ec159ULL,0xe9d71b689dde71afULL,0x9226712162ab070dULL,0xb6b00d69bb55c8d1ULL,0xe45c10c42a2b3b05ULL,0x8eb98a7a9a5b04e3ULL,0xb267ed1940f1c61cULL,0xdf01e85f912e37a3ULL,0x8b61313bbabce2c6ULL,0xae397d8aa96c1b77ULL,0xd9c7dced53c72255ULL,0x881cea14545c7575ULL,
    0xaa242499697392d2ULL,0xd4ad2dbfc3d07787ULL,0x84ec3c97da624ab4ULL,0xa6274bbdd0fadd61ULL,0xcfb11ead453994baULL,0x81ceb32c4b43fcf4ULL,0xa2425ff75e14fc31ULL,0xcad2f7f5359a3b3eULL,0xfd87b5f28300ca0dULL,0x9e74d1b791e07e48ULL,0xc612062576589ddaULL,0xf79687aed3eec551ULL,
    0x9abe14cd44753b52ULL,0xc16d9a0095928a27ULL,0xf1c90080baf72cb1ULL,0x971da05074da7beeULL,0xbce5086492111aeaULL,0xec1e4a7db69561a5ULL,0x9392ee8e921d5d07ULL,0xb877aa3236a4b449ULL,0xe69594bec44de15bULL,0x901d7cf73ab0acd9ULL,0xb424dc35095cd80fULL,0xe12e13424bb40e13ULL,
    0x8cbccc096f5088cbULL,0xafebff0bcb24aafeULL,0xdbe6fecebdedd5beULL,0x89705f4136b4a597ULL,0xabcc77118461cefcULL,0xd6bf94d5e57a42bcULL,0x8637bd05af6c69b5ULL,0xa7c5ac471b478423ULL,0xd1b71758e219652bULL,0x83126e978d4fdf3bULL,0xa3d70a3d70a3d70aULL,0xccccccccccccccccULL,
    0x8000000000000000ULL,0xa000000000000000ULL,0xc800000000000000ULL,0xfa00000000000000ULL,0x9c40000000000000ULL,0xc350000000000000ULL,0xf424000000000000ULL,0x9896800000000000ULL,0xbebc200000000000ULL,0xee6b280000000000ULL,0x9502f90000000000ULL,0xba43b74000000000ULL,
    0xe8d4a51000000000ULL,0x9184e72a00000000ULL,0xb5e620f480000000ULL,0xe35fa931a0000000ULL,0x8e1bc9bf04000000ULL,0xb1a2bc2ec5000000ULL,0xde0b6b3a76400000ULL,0x8ac7230489e80000ULL,0xad78ebc5ac620000ULL,0xd8d726b7177a8000ULL,0x878678326eac9000ULL,0xa968163f0a57b400ULL,
    0xd3c21bcecceda100ULL,0x84595161401484a0ULL,0xa56fa5b99019a5c8ULL,0xcecb8f27f4200f3aULL,0x813f3978f8940984ULL,0xa18f07d736b90be5ULL,0xc9f2c9cd04674edeULL,0xfc6f7c4045812296ULL,0x9dc5ada82b70b59dULL,0xc5371912364ce305ULL,0xf684df56c3e01bc6ULL,0x9a130b963a6c115cULL,
    0xc097ce7bc90715b3ULL,0xf0bdc21abb48db20ULL,0x96769950b50d88f4ULL,0xbc143fa4e250eb31ULL,0xeb194f8e1ae525fdULL,0x92efd1b8d0cf37beULL,0xb7abc627050305adULL,0xe596b7b0c643c719ULL,0x8f7e32ce7bea5c6fULL,0xb35dbf821ae4f38bULL,0xe0352f62a19e306eULL,0x8c213d9da502de45ULL,
    0xaf298d050e4395d6ULL,0xdaf3f04651d47b4cULL,0x88d8762bf324cd0fULL,0xab0e93b6efee0053ULL,0xd5d238a4abe98068ULL,0x85a36366eb71f041ULL,0xa70c3c40a64e6c51ULL,0xd0cf4b50cfe20765ULL,0x82818f1281ed449fULL,0xa321f2d7226895c7ULL,0xcbea6f8ceb02bb39ULL,0xfee50b7025c36a08ULL,
    0x9f4f2726179a2245ULL,0xc722f0ef9d80aad6ULL,0xf8ebad2b84e0d58bULL,0x9b934c3b330c8577ULL,0xc2781f49ffcfa6d5ULL,0xf316271c7fc3908aULL,0x97edd871cfda3a56ULL,0xbde94e8e43d0c8ecULL,0xed63a231d4c4fb27ULL,0x945e455f24fb1cf8ULL,0xb975d6b6ee39e436ULL,0xe7d34c64a9c85d44ULL,
    0x90e40fbeea1d3a4aULL,0xb51d13aea4a488ddULL,0xe264589a4dcdab14ULL,0x8d7eb76070a08aecULL,0xb0de65388cc8ada8ULL,0xdd15fe86affad912ULL,0x8a2dbf142dfcc7abULL,0xacb92ed9397bf996ULL,0xd7e77a8f87daf7fbULL,0x86f0ac99b4e8dafdULL,0xa8acd7c0222311bcULL,0xd2d80db02aabd62bULL,
    0x83c7088e1aab65dbULL,0xa4b8cab1a1563f52ULL,0xcde6fd5e09abcf26ULL,0x80b05e5ac60b6178ULL,0xa0dc75f1778e39d6ULL,0xc913936dd571c84cULL,0xfb5878494ace3a5fULL,0x9d174b2dcec0e47bULL,0xc45d1df942711d9aULL,0xf5746577930d6500ULL,0x9968bf6abbe85f20ULL,0xbfc2ef456ae276e8ULL,
    0xefb3ab16c59b14a2ULL,0x95d04aee3b80ece5ULL,0xbb445da9ca61281fULL,0xea1575143cf97226ULL,0x924d692ca61be758ULL,0xb6e0c377cfa2e12eULL,0xe498f455c38b997aULL,0x8edf98b59a373fecULL,0xb2977ee300c50fe7ULL,0xdf3d5e9bc0f653e1ULL,0x8b865b215899f46cULL,0xae67f1e9aec07187ULL,
    0xda01ee641a708de9ULL,0x884134fe908658b2ULL,0xaa51823e34a7eedeULL,0xd4e5e2cdc1d1ea96ULL,0x850fadc09923329eULL,0xa6539930bf6bff45ULL,0xcfe87f7cef46ff16ULL,0x81f14fae158c5f6eULL,0xa26da3999aef7749ULL,0xcb090c8001ab551cULL,0xfdcb4fa002162a63ULL,0x9e9f11c4014dda7eULL,
    0xc646d63501a1511dULL,0xf7d88bc24209a565ULL,0x9ae757596946075fULL,0xc1a12d2fc3978937ULL,0xf209787bb47d6b84ULL,0x9745eb4d50ce6332ULL,0xbd176620a501fbffULL,0xec5d3fa8ce427affULL,0x93ba47c980e98cdfULL,0xb8a8d9bbe123f017ULL,0xe6d3102ad96cec1dULL,0x9043ea1ac7e41392ULL,
    0xb454e4a179dd1877ULL,0xe16a1dc9d8545e94ULL,0x8ce2529e2734bb1dULL,0xb01ae745b101e9e4ULL,0xdc21a1171d42645dULL,0x899504ae72497ebaULL,0xabfa45da0edbde69ULL,0xd6f8d7509292d603ULL,0x865b86925b9bc5c2ULL,0xa7f26836f282b732ULL,0xd1ef0244af2364ffULL,0x8335616aed761f1fULL,
    0xa402b9c5a8d3a6e7ULL,0xcd036837130890a1ULL,0x802221226be55a64ULL,0xa02aa96b06deb0fdULL,0xc83553c5c8965d3dULL,0xfa42a8b73abbf48cULL,0x9c69a97284b578d7ULL,0xc38413cf25e2d70dULL,0xf46518c2ef5b8cd1ULL,0x98bf2f79d5993802ULL,0xbeeefb584aff8603ULL,0xeeaaba2e5dbf6784ULL,
    0x952ab45cfa97a0b2ULL,0xba756174393d88dfULL,0xe912b9d1478ceb17ULL,0x91abb422ccb812eeULL,0xb616a12b7fe617aaULL,0xe39c49765fdf9d94ULL,0x8e41ade9fbebc27dULL,0xb1d219647ae6b31cULL,0xde469fbd99a05fe3ULL,0x8aec23d680043beeULL,0xada72ccc20054ae9ULL,0xd910f7ff28069da4ULL,
    0x87aa9aff79042286ULL,0xa99541bf57452b28ULL,0xd3fa922f2d1675f2ULL,0x847c9b5d7c2e09b7ULL,0xa59bc234db398c25ULL,0xcf02b2c21207ef2eULL,0x8161afb94b44f57dULL,0xa1ba1ba79e1632dcULL,0xca28a291859bbf93ULL,0xfcb2cb35e702af78ULL,0x9defbf01b061adabULL,0xc56baec21c7a1916ULL,
    0xf6c69a72a3989f5bULL,0x9a3c2087a63f6399ULL,0xc0cb28a98fcf3c7fULL,0xf0fdf2d3f3c30b9fULL,0x969eb7c47859e743ULL,0xbc4665b596706114ULL,0xeb57ff22fc0c7959ULL,0x9316ff75dd87cbd8ULL,0xb7dcbf5354e9beceULL,0xe5d3ef282a242e81ULL,0x8fa475791a569d10ULL,0xb38d92d760ec4455ULL,
    0xe070f78d3927556aULL,0x8c469ab843b89562ULL,0xaf58416654a6babbULL,0xdb2e51bfe9d0696aULL,0x88fcf317f22241e2ULL,0xab3c2fddeeaad25aULL,0xd60b3bd56a5586f1ULL,0x85c7056562757456ULL,0xa738c6bebb12d16cULL,0xd106f86e69d785c7ULL,0x82a45b450226b39cULL,0xa34d721642b06084ULL,
    0xcc20ce9bd35c78a5ULL,0xff290242c83396ceULL,0x9f79a169bd203e41ULL,0xc75809c42c684dd1ULL,0xf92e0c3537826145ULL,0x9bbcc7a142b17ccbULL,0xc2abf989935ddbfeULL,0xf356f7ebf83552feULL,0x98165af37b2153deULL,0xbe1bf1b059e9a8d6ULL,0xeda2ee1c7064130cULL,0x9485d4d1c63e8be7ULL,
    0xb9a74a0637ce2ee1ULL,0xe8111c87c5c1ba99ULL,0x910ab1d4db9914a0ULL,0xb54d5e4a127f59c8ULL,0xe2a0b5dc971f303aULL,0x8da471a9de737e24ULL,0xb10d8e1456105dadULL,0xdd50f1996b947518ULL,0x8a5296ffe33cc92fULL,0xace73cbfdc0bfb7bULL,0xd8210befd30efa5aULL,0x8714a775e3e95c78ULL,
    0xa8d9d1535ce3b396ULL,0xd31045a8341ca07cULL,0x83ea2b892091e44dULL,0xa4e4b66b68b65d60ULL,0xce1de40642e3f4b9ULL,0x80d2ae83e9ce78f3ULL,0xa1075a24e4421730ULL,0xc94930ae1d529cfcULL,0xfb9b7cd9a4a7443cULL,0x9d412e0806e88aa5ULL,0xc491798a08a2ad4eULL,0xf5b5d7ec8acb58a2ULL,
    0x9991a6f3d6bf1765ULL,0xbff610b0cc6edd3fULL,0xeff394dcff8a948eULL,0x95f83d0a1fb69cd9ULL,0xbb764c4ca7a4440fULL,0xea53df5fd18d5513ULL,0x92746b9be2f8552cULL,0xb7118682dbb66a77ULL,0xe4d5e82392a40515ULL,0x8f05b1163ba6832dULL,0xb2c71d5bca9023f8ULL,0xdf78e4b2bd342cf6ULL,
    0x8bab8eefb6409c1aULL,0xae9672aba3d0c320ULL,0xda3c0f568cc4f3e8ULL,0x8865899617fb1871ULL,0xaa7eebfb9df9de8dULL,0xd51ea6fa85785631ULL,0x8533285c936b35deULL,0xa67ff273b8460356ULL,0xd01fef10a657842cULL,0x8213f56a67f6b29bULL,0xa298f2c501f45f42ULL,0xcb3f2f7642717713ULL,
    0xfe0efb53d30dd4d7ULL,0x9ec95d1463e8a506ULL,0xc67bb4597ce2ce48ULL,0xf81aa16fdc1b81daULL,0x9b10a4e5e9913128ULL,0xc1d4ce1f63f57d72ULL,0xf24a01a73cf2dccfULL,0x976e41088617ca01ULL,0xbd49d14aa79dbc82ULL,0xec9c459d51852ba2ULL,0x93e1ab8252f33b45ULL,0xb8da1662e7b00a17ULL,
    0xe7109bfba19c0c9dULL,0x906a617d450187e2ULL,0xb484f9dc9641e9daULL,0xe1a63853bbd26451ULL,0x8d07e33455637eb2ULL,0xb049dc016abc5e5fULL,0xdc5c5301c56b75f7ULL,0x89b9b3e11b6329baULL,0xac2820d9623bf429ULL,0xd732290fbacaf133ULL,0x867f59a9d4bed6c0ULL,0xa81f301449ee8c70ULL,
    0xd226fc195c6a2f8cULL,0x83585d8fd9c25db7ULL,0xa42e74f3d032f525ULL,0xcd3a1230c43fb26fULL,0x80444b5e7aa7cf85ULL,0xa0555e361951c366ULL,0xc86ab5c39fa63440ULL,0xfa856334878fc150ULL,0x9c935e00d4b9d8d2ULL,0xc3b8358109e84f07ULL,0xf4a642e14c6262c8ULL,0x98e7e9cccfbd7dbdULL,
    0xbf21e44003acdd2cULL,0xeeea5d5004981478ULL,0x95527a5202df0ccbULL,0xbaa718e68396cffdULL,0xe950df20247c83fdULL,0x91d28b7416cdd27eULL,0xb6472e511c81471dULL,0xe3d8f9e563a198e5ULL,0x8e679c2f5e44ff8fULL,0xb201833b35d63f73ULL,0xde81e40a034bcf4fULL,0x8b112e86420f6191ULL,
    0xadd57a27d29339f6ULL,0xd94ad8b1c7380874ULL,0x87cec76f1c830548ULL,0xa9c2794ae3a3c69aULL,0xd433179d9c8cb841ULL,0x849feec281d7f328ULL,0xa5c7ea73224deff3ULL,0xcf39e50feae16befULL,0x81842f29f2cce375ULL,0xa1e53af46f801c53ULL,0xca5e89b18b602368ULL,0xfcf62c1dee382c42ULL,
    0x9e19db92b4e31ba9ULL,0xc5a05277621be293ULL,0xf70867153aa2db38ULL,0x9a65406d44a5c903ULL,0xc0fe908895cf3b44ULL,0xf13e34aabb430a15ULL,0x96c6e0eab509e64dULL,0xbc789925624c5fe0ULL,0xeb96bf6ebadf77d8ULL,0x933e37a534cbaae7ULL,0xb80dc58e81fe95a1ULL,0xe61136f2227e3b09ULL,
    0x8fcac257558ee4e6ULL,0xb3bd72ed2af29e1fULL,0xe0accfa875af45a7ULL,0x8c6c01c9498d8b88ULL,0xaf87023b9bf0ee6aULL,0xdb68c2ca82ed2a05ULL,0x892179be91d43a43ULL,0xab69d82e364948d4ULL,0xd6444e39c3db9b09ULL,0x85eab0e41a6940e5ULL,0xa7655d1d2103911fULL,0xd13eb46469447567ULL,
    0x82c730bec1cac960ULL,
};
static const unsigned long long nx_pow10_i128_lo[649]={
    0x6dbd630a48aaf407ULL,0x92cbbccdad5b108ULL,0x25bbf56008c58ea5ULL,0xaf2af2b80af6f24eULL,0x1af5af660db4aee2ULL,0x50d98d9fc890ed4dULL,0xe50ff107bab528a1ULL,0x1e53ed49a96272c9ULL,0x25e8e89c13bb0f7bULL,0x77b191618c54e9adULL,0xd59df5b9ef6a2418ULL,0x4b0573286b44ad1eULL,
    0x4ee367f9430aec33ULL,0x229c41f793cda73fULL,0x6b43527578c1110fULL,0x830a13896b78aaaaULL,0x23cc986bc656d554ULL,0x2cbfbe86b7ec8aa9ULL,0x7bf7d71432f3d6aaULL,0xdaf5ccd93fb0cc54ULL,0xd1b3400f8f9cff69ULL,0x23100809b9c21fa2ULL,0xabd40a0c2832a78aULL,0x16c90c8f323f516dULL,
    0xae3da7d97f6792e4ULL,0x99cd11cfdf41779dULL,0x40405643d711d584ULL,0x482835ea666b2572ULL,0xda3243650005eecfULL,0x90bed43e40076a83ULL,0x5a7744a6e804a292ULL,0x711515d0a205cb36ULL,0xd5a5b44ca873e04ULL,0xe858790afe9486c2ULL,0x626e974dbe39a873ULL,0xfb0a3d212dc81290ULL,
    0x7ce66634bc9d0b9aULL,0x1c1fffc1ebc44e80ULL,0xa327ffb266b56220ULL,0x4bf1ff9f0062baa8ULL,0x6f773fc3603db4a9ULL,0xcb550fb4384d21d4ULL,0x7e2a53a146606a48ULL,0x2eda7444cbfc426dULL,0xfa911155fefb5309ULL,0x793555ab7eba27cbULL,0x4bc1558b2f3458dfULL,0x9eb1aaedfb016f16ULL,
    0x465e15a979c1cadcULL,0xbfacd89ec191ecaULL,0xcef980ec671f667cULL,0x82b7e12780e7401bULL,0xd1b2ecb8b0908811ULL,0x861fa7e6dcb4aa15ULL,0x67a791e093e1d49aULL,0xe0c8bb2c5c6d24e0ULL,0x58fae9f773886e19ULL,0xaf39a475506a899fULL,0x6d8406c952429603ULL,0xc8e5087ba6d33b84ULL,
    0xfb1e4a9a90880a65ULL,0x5cf2eea09a55067fULL,0xf42faa48c0ea481fULL,0xf13b94daf124da27ULL,0x76c53d08d6b70858ULL,0x54768c4b0c64ca6eULL,0xa9942f5dcf7dfd0aULL,0xd3f93b35435d7c4cULL,0xc47bc5014a1a6db0ULL,0x359ab6419ca1091bULL,0xc30163d203c94b62ULL,0x79e0de63425dcf1dULL,
    0x985915fc12f542e5ULL,0x3e6f5b7b17b2939eULL,0xa705992ceecf9c43ULL,0x50c6ff782a838353ULL,0xa4f8bf5635246428ULL,0x871b7795e136be99ULL,0x28e2557b59846e3fULL,0x331aeada2fe589cfULL,0x3ff0d2c85def7622ULL,0xfed077a756b53aaULL,0xd3e8495912c62894ULL,0x64712dd7abbbd95dULL,
    0xbd8d794d96aacfb4ULL,0xecf0d7a0fc5583a1ULL,0xf41686c49db57245ULL,0x311c2875c522ced6ULL,0x7d633293366b828bULL,0xae5dff9c02033197ULL,0xd9f57f830283fdfdULL,0xd072df63c324fd7cULL,0x4247cb9e59f71e6dULL,0x52d9be85f074e609ULL,0x67902e276c921f8bULL,0xba1cd8a3db53b7ULL,
    0x80e8a40eccd228a5ULL,0x6122cd128006b2ceULL,0x796b805720085f81ULL,0xcbe3303674053bb1ULL,0xbedbfc4411068a9dULL,0xee92fb5515482d44ULL,0x751bdd152d4d1c4bULL,0xd262d45a78a0635dULL,0x86fb897116c87c35ULL,0xd45d35e6ae3d4da1ULL,0x8974836059cca109ULL,0x2bd1a438703fc94bULL,
    0x7b6306a34627ddcfULL,0x1a3bc84c17b1d543ULL,0x20caba5f1d9e4a94ULL,0x547eb47b7282ee9cULL,0xe99e619a4f23aa43ULL,0x6405fa00e2ec94d4ULL,0xde83bc408dd3dd05ULL,0x9624ab50b148d446ULL,0x3badd624dd9b0957ULL,0xe54ca5d70a80e5d6ULL,0x5e9fcf4ccd211f4cULL,0x7647c3200069671fULL,
    0x29ecd9f40041e073ULL,0xf468107100525890ULL,0x7182148d4066eeb4ULL,0xc6f14cd848405531ULL,0xb8ada00e5a506a7dULL,0xa6d90811f0e4851cULL,0x908f4a166d1da663ULL,0x9a598e4e043287feULL,0x40eff1e1853f29feULL,0xd12bee59e68ef47dULL,0x82bb74f8301958ceULL,0xe36a52363c1faf02ULL,
    0xdc44e6c3cb279ac2ULL,0x29ab103a5ef8c0b9ULL,0x7415d448f6b6f0e8ULL,0x111b495b3464ad21ULL,0xcab10dd900beec35ULL,0x3d5d514f40eea742ULL,0xcb4a5a3112a5113ULL,0x47f0e785eaba72acULL,0x59ed216765690f57ULL,0x306869c13ec3532cULL,0x1e414218c73a13fcULL,0xe5d1929ef90898fbULL,
    0xdf45f746b74abf39ULL,0x6b8bba8c328eb784ULL,0x66ea92f3f326565ULL,0xc80a537b0efefebeULL,0xbd06742ce95f5f37ULL,0x2c48113823b73704ULL,0xf75a15862ca504c5ULL,0x9a984d73dbe722fbULL,0xc13e60d0d2e0ebbaULL,0x318df905079926a9ULL,0xfdf17746497f7053ULL,0xfeb6ea8bedefa634ULL,
    0xfe64a52ee96b8fc1ULL,0x3dfdce7aa3c673b1ULL,0x6bea10ca65c084fULL,0x486e494fcff30a62ULL,0x5a89dba3c3efccfbULL,0xf89629465a75e01dULL,0xf6bbb397f1135824ULL,0x746aa07ded582e2dULL,0xa8c2a44eb4571cdcULL,0x92f34d62616ce413ULL,0x77b020baf9c81d18ULL,0xace1474dc1d122fULL,
    0xd819992132456bbULL,0x10e1fff697ed6c69ULL,0xca8d3ffa1ef463c2ULL,0xbd308ff8a6b17cb2ULL,0xac7cb3f6d05ddbdfULL,0x6bcdf07a423aa96bULL,0x86c16c98d2c953c6ULL,0xe871c7bf077ba8b8ULL,0x11471cd764ad4973ULL,0xd598e40d3dd89bcfULL,0x4aff1d108d4ec2c3ULL,0xcedf722a585139baULL,
    0xc2974eb4ee658829ULL,0x733d226229feea33ULL,0x806357d5a3f5260ULL,0xca07c2dcb0cf26f8ULL,0xfc89b393dd02f0b6ULL,0xbbac2078d443ace3ULL,0xd54b944b84aa4c0eULL,0xa9e795e65d4df11ULL,0x4d4617b5ff4a16d6ULL,0x504bced1bf8e4e46ULL,0xe45ec2862f71e1d7ULL,0x5d767327bb4e5a4dULL,
    0x3a6a07f8d510f870ULL,0x890489f70a55368cULL,0x2b45ac74ccea842fULL,0x3b0b8bc90012929dULL,0x9ce6ebb40173745ULL,0xcc420a6a101d0516ULL,0x9fa946824a12232eULL,0x47939822dc96abf9ULL,0x59787e2b93bc56f7ULL,0x57eb4edb3c55b65bULL,0xede622920b6b23f1ULL,0xe95fab368e45ecedULL,
    0x11dbcb0218ebb414ULL,0xd652bdc29f26a11aULL,0x4be76d3346f04960ULL,0x6f70a4400c562ddcULL,0xcb4ccd500f6bb953ULL,0x7e2000a41346a7a8ULL,0x8ed400668c0c28c9ULL,0x728900802f0f32fbULL,0x4f2b40a03ad2ffbaULL,0xe2f610c84987bfa8ULL,0xdd9ca7d2df4d7c9ULL,0x91503d1c79720dbbULL,
    0x75a44c6397ce912aULL,0xc986afbe3ee11abaULL,0xfbe85badce996169ULL,0xfae27299423fb9c3ULL,0xdccd879fc967d41aULL,0x5400e987bbc1c921ULL,0x290123e9aab23b69ULL,0xf9a0b6720aaf6521ULL,0xf808e40e8d5b3e6aULL,0xb60b1d1230b20e04ULL,0xb1c6f22b5e6f48c3ULL,0x1e38aeb6360b1af3ULL,
    0x25c6da63c38de1b0ULL,0x579c487e5a38ad0eULL,0x2d835a9df0c6d852ULL,0xf8e431456cf88e66ULL,0x1b8e9ecb641b5900ULL,0xe272467e3d222f40ULL,0x5b0ed81dcc6abb10ULL,0x98e947129fc2b4eaULL,0x3f2398d747b36224ULL,0x8eec7f0d19a03aadULL,0x1953cf68300424acULL,0x5fa8c3423c052dd7ULL,
    0x3792f412cb06794dULL,0xe2bbd88bbee40bd0ULL,0x5b6aceaeae9d0ec4ULL,0xf245825a5a445275ULL,0xeed6e2f0f0d56713ULL,0x55464dd69685606cULL,0xaa97e14c3c26b887ULL,0xd53dd99f4b3066a8ULL,0xe546a8038efe4029ULL,0xde98520472bdd033ULL,0x963e66858f6d4440ULL,0xdde7001379a44aa8ULL,
    0x5560c018580d5d52ULL,0xaab8f01e6e10b4a7ULL,0xcab3961304ca70e8ULL,0x3d607b97c5fd0d22ULL,0x8cb89a7db77c506bULL,0x77f3608e92adb243ULL,0x55f038b237591ed3ULL,0x6b6c46dec52f6688ULL,0x2323ac4b3b3da015ULL,0xabec975e0a0d081bULL,0x96e7bd358c904a21ULL,0x7e50d64177da2e55ULL,
    0xdde50bd1d5d0b9eaULL,0x955e4ec64b44e864ULL,0xbd5af13bef0b113fULL,0xecb1ad8aeacdd58eULL,0x67de18eda5814af2ULL,0x80eacf948770ced7ULL,0xa1258379a94d028dULL,0x96ee45813a04330ULL,0x8bca9d6e188853fcULL,0x775ea264cf55347eULL,0x95364afe032a819dULL,0x3a83ddbd83f52205ULL,
    0xc4926a9672793543ULL,0x75b7053c0f178294ULL,0x5324c68b12dd6338ULL,0xd3f6fc16ebca5e03ULL,0x88f4bb1ca6bcf584ULL,0x2b31e9e3d06c32e5ULL,0x3aff322e62439fcfULL,0x9befeb9fad487c3ULL,0x4c2ebe687989a9b4ULL,0xf9d37014bf60a10ULL,0x538484c19ef38c94ULL,0x2865a5f206b06fbaULL,
    0xf93f87b7442e45d4ULL,0xf78f69a51539d749ULL,0xb573440e5a884d1bULL,0x31680a88f8953031ULL,0xfdc20d2b36ba7c3dULL,0x3d32907604691b4dULL,0xa63f9a49c2c1b110ULL,0xfcf80dc33721d54ULL,0xd3c36113404ea4a9ULL,0x645a1cac083126e9ULL,0x3d70a3d70a3d70a4ULL,0xcccccccccccccccdULL,
    0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,
    0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x0ULL,
    0x0ULL,0x0ULL,0x0ULL,0x0ULL,0x4000000000000000ULL,0x5000000000000000ULL,0xa400000000000000ULL,0x4d00000000000000ULL,0xf020000000000000ULL,0x6c28000000000000ULL,0xc732000000000000ULL,0x3c7f400000000000ULL,
    0x4b9f100000000000ULL,0x1e86d40000000000ULL,0x1314448000000000ULL,0x17d955a000000000ULL,0x5dcfab0800000000ULL,0x5aa1cae500000000ULL,0xf14a3d9e40000000ULL,0x6d9ccd05d0000000ULL,0xe4820023a2000000ULL,0xdda2802c8a800000ULL,0xd50b2037ad200000ULL,0x4526f422cc340000ULL,
    0x9670b12b7f410000ULL,0x3c0cdd765f114000ULL,0xa5880a69fb6ac800ULL,0x8eea0d047a457a00ULL,0x72a4904598d6d880ULL,0x47a6da2b7f864750ULL,0x999090b65f67d924ULL,0xfff4b4e3f741cf6dULL,0xbff8f10e7a8921a4ULL,0xaff72d52192b6a0dULL,0x9bf4f8a69f764490ULL,0x2f236d04753d5b5ULL,
    0x1d762422c946591ULL,0x424d3ad2b7b97ef5ULL,0xd2e0898765a7deb2ULL,0x63cc55f49f88eb2fULL,0x3cbf6b71c76b25fbULL,0x8bef464e3945ef7aULL,0x97758bf0e3cbb5acULL,0x3d52eeed1cbea317ULL,0x4ca7aaa863ee4bddULL,0x8fe8caa93e74ef6aULL,0xb3e2fd538e122b45ULL,0x60dbbca87196b616ULL,
    0xbc8955e946fe31ceULL,0x6babab6398bdbe41ULL,0xc696963c7eed2dd2ULL,0xfc1e1de5cf543ca3ULL,0x3b25a55f43294bccULL,0x49ef0eb713f39ebfULL,0x6e3569326c784337ULL,0x49c2c37f07965405ULL,0xdc33745ec97be906ULL,0x69a028bb3ded71a4ULL,0xc40832ea0d68ce0dULL,0xf50a3fa490c30190ULL,
    0x792667c6da79e0faULL,0x577001b891185939ULL,0xed4c0226b55e6f87ULL,0x544f8158315b05b4ULL,0x696361ae3db1c721ULL,0x3bc3a19cd1e38eaULL,0x4ab48a04065c724ULL,0x62eb0d64283f9c76ULL,0x3ba5d0bd324f8394ULL,0xca8f44ec7ee36479ULL,0x7e998b13cf4e1eccULL,0x9e3fedd8c321a67fULL,
    0xc5cfe94ef3ea101eULL,0xbba1f1d158724a13ULL,0x2a8a6e45ae8edc98ULL,0xf52d09d71a3293beULL,0x593c2626705f9c56ULL,0x6f8b2fb00c77836cULL,0xb6dfb9c0f956447ULL,0x4724bd4189bd5eacULL,0x58edec91ec2cb658ULL,0x2f2967b66737e3edULL,0xbd79e0d20082ee74ULL,0xecd8590680a3aa11ULL,
    0xe80e6f4820cc9496ULL,0x3109058d147fdcdeULL,0xbd4b46f0599fd415ULL,0x6c9e18ac7007c91aULL,0x3e2cf6bc604ddb0ULL,0x84db8346b786151dULL,0xe612641865679a64ULL,0x4fcb7e8f3f60c07eULL,0xe3be5e330f38f09eULL,0x5cadf5bfd3072cc5ULL,0x73d9732fc7c8f7f7ULL,0x2867e7fddcdd9afaULL,
    0xb281e1fd541501b9ULL,0x1f225a7ca91a4227ULL,0x3375788de9b06958ULL,0x52d6b1641c83aeULL,0xc0678c5dbd23a49aULL,0xf840b7ba963646e0ULL,0xb650e5a93bc3d898ULL,0xa3e51f138ab4cebeULL,0xc66f336c36b10137ULL,0xb80b0047445d4185ULL,0xa60dc059157491e6ULL,0x87c89837ad68db30ULL,
    0x29babe4598c311fcULL,0xf4296dd6fef3d67bULL,0x1899e4a65f58660dULL,0x5ec05dcff72e7f90ULL,0x76707543f4fa1f74ULL,0x6a06494a791c53a8ULL,0x487db9d17636892ULL,0x45a9d2845d3c42b7ULL,0xb8a2392ba45a9b2ULL,0x8e6cac7768d7141fULL,0x3207d795430cd927ULL,0x7f44e6bd49e807b8ULL,
    0x5f16206c9c6209a6ULL,0x36dba887c37a8c10ULL,0xc2494954da2c978aULL,0xf2db9baa10b7bd6cULL,0x6f92829494e5acc7ULL,0xcb772339ba1f17f9ULL,0xff2a760414536efcULL,0xfef5138519684abbULL,0x7eb258665fc25d69ULL,0xef2f773ffbd97a62ULL,0xaafb550ffacfd8faULL,0x95ba2a53f983cf39ULL,
    0xdd945a747bf26184ULL,0x94f971119aeef9e4ULL,0x7a37cd5601aab85eULL,0xac62e055c10ab33bULL,0x577b986b314d6009ULL,0xed5a7e85fda0b80bULL,0x14588f13be847307ULL,0x596eb2d8ae258fc9ULL,0x6fca5f8ed9aef3bbULL,0x25de7bb9480d5855ULL,0xaf561aa79a10ae6aULL,0x1b2ba1518094da05ULL,
    0x90fb44d2f05d0843ULL,0x353a1607ac744a54ULL,0x42889b8997915ce9ULL,0x69956135febada11ULL,0x43fab9837e699096ULL,0x94f967e45e03f4bbULL,0x1d1be0eebac278f5ULL,0x6462d92a69731732ULL,0x7d7b8f7503cfdcffULL,0x5cda735244c3d43fULL,0x3a0888136afa64a7ULL,0x88aaa1845b8fdd1ULL,
    0x8aad549e57273d45ULL,0x36ac54e2f678864bULL,0x84576a1bb416a7deULL,0x656d44a2a11c51d5ULL,0x9f644ae5a4b1b325ULL,0x873d5d9f0dde1fefULL,0xa90cb506d155a7eaULL,0x9a7f12442d588f3ULL,0xc11ed6d538aeb2fULL,0x8f1668c8a86da5fbULL,0xf96e017d694487bdULL,0x37c981dcc395a9acULL,
    0x85bbe253f47b1417ULL,0x93956d7478ccec8eULL,0x387ac8d1970027b2ULL,0x6997b05fcc0319fULL,0x441fece3bdf81f03ULL,0xd527e81cad7626c4ULL,0x8a71e223d8d3b075ULL,0xf6872d5667844e49ULL,0xb428f8ac016561dbULL,0xe13336d701beba52ULL,0xecc0024661173473ULL,0x27f002d7f95d0190ULL,
    0x31ec038df7b441f4ULL,0x7e67047175a15271ULL,0xf0062c6e984d387ULL,0x52c07b78a3e60868ULL,0xa7709a56ccdf8a83ULL,0x88a66076400bb692ULL,0x6acff893d00ea436ULL,0x583f6b8c4124d43ULL,0xc3727a337a8b704aULL,0x744f18c0592e4c5dULL,0x1162def06f79df74ULL,0x8addcb5645ac2ba8ULL,
    0x6d953e2bd7173693ULL,0xc8fa8db6ccdd0437ULL,0x1d9c9892400a22a2ULL,0x2503beb6d00cab4bULL,0x2e44ae64840fd61eULL,0x5ceaecfed289e5d3ULL,0x7425a83e872c5f47ULL,0xd12f124e28f77719ULL,0x82bd6b70d99aaa70ULL,0x636cc64d1001550cULL,0x3c47f7e05401aa4fULL,0x65acfaec34810a71ULL,
    0x7f1839a741a14d0dULL,0x1ede48111209a051ULL,0x934aed0aab460432ULL,0xf81da84d5617853fULL,0x36251260ab9d668fULL,0xc1d72b7c6b426019ULL,0xb24cf65b8612f820ULL,0xdee033f26797b628ULL,0x169840ef017da3b1ULL,0x8e1f289560ee864fULL,0xf1a6f2bab92a27e3ULL,0xae10af696774b1dbULL,
    0xacca6da1e0a8ef29ULL,0x17fd090a58d32af3ULL,0xddfc4b4cef07f5b0ULL,0x4abdaf101564f98eULL,0x9d6d1ad41abe37f2ULL,0x84c86189216dc5eeULL,0x32fd3cf5b4e49bb5ULL,0x3fbc8c33221dc2a2ULL,0xfabaf3feaa5334aULL,0x29cb4d87f2a7400eULL,0x743e20e9ef511012ULL,0x914da9246b255417ULL,
    0x1ad089b6c2f7548eULL,0xa184ac2473b529b2ULL,0xc9e5d72d90a2741eULL,0x7e2fa67c7a658893ULL,0xddbb901b98feeab8ULL,0x552a74227f3ea565ULL,0xd53a88958f87275fULL,0x8a892abaf368f137ULL,0x2d2b7569b0432d85ULL,0x9c3b29620e29fc73ULL,0x8349f3ba91b47b90ULL,0x241c70a936219a74ULL,
    0xed238cd383aa0111ULL,0xf4363804324a40abULL,0xb143c6053edcd0d5ULL,0xdd94b7868e94050aULL,0xca7cf2b4191c8327ULL,0xfd1c2f611f63a3f0ULL,0xbc633b39673c8cecULL,0xd5be0503e085d814ULL,0x4b2d8644d8a74e19ULL,0xddf8e7d60ed1219fULL,0xcabb90e5c942b503ULL,0x3d6a751f3b936244ULL,
    0xcc512670a783ad5ULL,0x27fb2b80668b24c5ULL,0xb1f9f660802dedf6ULL,0x5e7873f8a0396974ULL,0xdb0b487b6423e1e8ULL,0x91ce1a9a3d2cda63ULL,0x7641a140cc7810fbULL,0xa9e904c87fcb0a9dULL,0x546345fa9fbdcd44ULL,0xa97c177947ad4095ULL,0x49ed8eabcccc485dULL,0x5c68f256bfff5a75ULL,
    0x73832eec6fff3112ULL,0xc831fd53c5ff7eabULL,0xba3e7ca8b77f5e56ULL,0x28ce1bd2e55f35ebULL,0x7980d163cf5b81b3ULL,0xd7e105bcc3326220ULL,0x8dd9472bf3fefaa8ULL,0xb14f98f6f0feb952ULL,0x6ed1bf9a569f33d3ULL,0xa862f80ec4700c8ULL,0xcd27bb612758c0faULL,0x8038d51cb897789cULL,
    0xe0470a63e6bd56c3ULL,0x1858ccfce06cac74ULL,0xf37801e0c43ebc9ULL,0xd30560258f54e6bbULL,0x47c6b82ef32a2069ULL,0x4cdc331d57fa5442ULL,0xe0133fe4adf8e952ULL,0x58180fddd97723a7ULL,0x570f09eaa7ea7648ULL,0x2cd2cc6551e513daULL,0xf8077f7ea65e58d1ULL,0xfb04afaf27faf783ULL,
    0x79c5db9af1f9b563ULL,0x18375281ae7822bcULL,0x8f2293910d0b15b6ULL,0xb2eb3875504ddb23ULL,0x5fa60692a46151ecULL,0xdbc7c41ba6bcd333ULL,0x12b9b522906c0800ULL,0xd768226b34870a00ULL,0xe6a1158300d46640ULL,0x60495ae3c1097fd0ULL,0x385bb19cb14bdfc4ULL,0x46729e03dd9ed7b5ULL,
    0x6c07a2c26a8346d1ULL,0xc7098b7305241886ULL,0xb8cbee4fc66d1ea7ULL,0x737f74f1dc043328ULL,0x505f522e53053ff2ULL,0x647726b9e7c68fefULL,0x5eca783430dc19f5ULL,0xb67d16413d132073ULL,0xe41c5bd18c57e88fULL,0x8e91b962f7b6f15aULL,0x723627bbb5a4adb0ULL,0xcec3b1aaa30dd91cULL,
    0x213a4f0aa5e8a7b2ULL,0xa988e2cd4f62d19eULL,0x93eb1b80a33b8605ULL,0xbc72f130660533c3ULL,0xeb8fad7c7f8680b4ULL,0xa67398db9f6820e1ULL,0x88083f8943a1148dULL,0x6a0a4f6b948959b0ULL,0x848ce34679abb01cULL,0xf2d80e0c0c0b4e12ULL,0x6f8e118f0f0e2196ULL,0x4b7195f2d2d1a9fbULL,
    0x8f26fdb7c3c30a3dULL,
};
static const short nx_pow10_i128_shift[649]={
    -1124,-1121,-1117,-1114,-1111,-1107,-1104,-1101,
    -1098,-1094,-1091,-1088,-1084,-1081,-1078,-1074,
    -1071,-1068,-1064,-1061,-1058,-1054,-1051,-1048,
    -1044,-1041,-1038,-1034,-1031,-1028,-1024,-1021,
    -1018,-1014,-1011,-1008,-1004,-1001,-998,-995,
    -991,-988,-985,-981,-978,-975,-971,-968,
    -965,-961,-958,-955,-951,-948,-945,-941,
    -938,-935,-931,-928,-925,-921,-918,-915,
    -911,-908,-905,-902,-898,-895,-892,-888,
    -885,-882,-878,-875,-872,-868,-865,-862,
    -858,-855,-852,-848,-845,-842,-838,-835,
    -832,-828,-825,-822,-818,-815,-812,-808,
    -805,-802,-799,-795,-792,-789,-785,-782,
    -779,-775,-772,-769,-765,-762,-759,-755,
    -752,-749,-745,-742,-739,-735,-732,-729,
    -725,-722,-719,-715,-712,-709,-706,-702,
    -699,-696,-692,-689,-686,-682,-679,-676,
    -672,-669,-666,-662,-659,-656,-652,-649,
    -646,-642,-639,-636,-632,-629,-626,-622,
    -619,-616,-613,-609,-606,-603,-599,-596,
    -593,-589,-586,-583,-579,-576,-573,-569,
    -566,-563,-559,-556,-553,-549,-546,-543,
    -539,-536,-533,-529,-526,-523,-519,-516,
    -513,-510,-506,-503,-500,-496,-493,-490,
    -486,-483,-480,-476,-473,-470,-466,-463,
    -460,-456,-453,-450,-446,-443,-440,-436,
    -433,-430,-426,-423,-420,-417,-413,-410,
    -407,-403,-400,-397,-393,-390,-387,-383,
    -380,-377,-373,-370,-367,-363,-360,-357,
    -353,-350,-347,-343,-340,-337,-333,-330,
    -327,-323,-320,-317,-314,-310,-307,-304,
    -300,-297,-294,-290,-287,-284,-280,-277,
    -274,-270,-267,-264,-260,-257,-254,-250,
    -247,-244,-240,-237,-234,-230,-227,-224,
    -221,-217,-214,-211,-207,-204,-201,-197,
    -194,-191,-187,-184,-181,-177,-174,-171,
    -167,-164,-161,-157,-154,-151,-147,-144,
    -141,-137,-134,-131,-127,-124,-121,-118,
    -114,-111,-108,-104,-101,-98,-94,-91,
    -88,-84,-81,-78,-74,-71,-68,-64,
    -61,-58,-54,-51,-48,-44,-41,-38,
    -34,-31,-28,-25,-21,-18,-15,-11,
    -8,-5,-1,2,5,9,12,15,
    19,22,25,29,32,35,39,42,
    45,49,52,55,59,62,65,68,
    72,75,78,82,85,88,92,95,
    98,102,105,108,112,115,118,122,
    125,128,132,135,138,142,145,148,
    152,155,158,162,165,168,171,175,
    178,181,185,188,191,195,198,201,
    205,208,211,215,218,221,225,228,
    231,235,238,241,245,248,251,255,
    258,261,264,268,271,274,278,281,
    284,288,291,294,298,301,304,308,
    311,314,318,321,324,328,331,334,
    338,341,344,348,351,354,358,361,
    364,367,371,374,377,381,384,387,
    391,394,397,401,404,407,411,414,
    417,421,424,427,431,434,437,441,
    444,447,451,454,457,460,464,467,
    470,474,477,480,484,487,490,494,
    497,500,504,507,510,514,517,520,
    524,527,530,534,537,540,544,547,
    550,553,557,560,563,567,570,573,
    577,580,583,587,590,593,597,600,
    603,607,610,613,617,620,623,627,
    630,633,637,640,643,647,650,653,
    656,660,663,666,670,673,676,680,
    683,686,690,693,696,700,703,706,
    710,713,716,720,723,726,730,733,
    736,740,743,746,749,753,756,759,
    763,766,769,773,776,779,783,786,
    789,793,796,799,803,806,809,813,
    816,819,823,826,829,833,836,839,
    843,846,849,852,856,859,862,866,
    869,872,876,879,882,886,889,892,
    896,899,902,906,909,912,916,919,
    922,926,929,932,936,939,942,945,
    949,952,955,959,962,965,969,972,
    975,979,982,985,989,992,995,999,
    1002,1005,1009,1012,1015,1019,1022,1025,
    1029,
};
#endif
#if defined(__SIZEOF_INT128__)
__extension__ typedef unsigned __int128 NxU128;
/* Integer digit extraction for binary64 (the x87 long
   double path measured ~190 ns; this is the same
   interval method in 128-bit fixed point). With
   a=m*2^e2 and k=16-e10, the scaled value
   S=a*10^k is formed at 2^20 fixed point from the
   128-bit pow10 table: m*T truncated to 128 bits
   carries <2^-110 relative error, the fixed-point
   shift <1 unit (2^-20 scaled), so D, the interval
   bounds and every margin decision below are exact
   unless a fraction sits within a few fixed units of
   a decision boundary, in which case we return -2 and
   the long double path decides. Generic ISA: __int128
   multiply/shift lower to mul and shift sequences, no
   AVX2/FMA, no division. */
static int format_shortest_int(double value){
    int neg=value<0;
    double a=neg?-value:value;
    unsigned long long bits;
    memcpy(&bits,&a,sizeof(bits));
    int bexp=(int)(bits>>52)&0x7ff;
    unsigned long long m;
    int e2;
    if(bexp==0){
        m=bits&0xfffffffffffffULL;
        e2=-1074;
    }else{
        m=(1ULL<<52)|(bits&0xfffffffffffffULL);
        e2=bexp-1023-52;
    }
    int e10;
    if(bexp==0){
        double s=a*18446744073709551616.0;
        unsigned long long sb;
        memcpy(&sb,&s,sizeof(sb));
        e10=(int)(((int)(sb>>52)&0x7ff)-1023-64)
            *0.3010299956639812-1;
    }else{
        e10=(int)((bexp-1023)*0.3010299956639812);
        if(bexp<1023)e10--;
    }
    const int F=20;
    NxU128 scaled=0;
    unsigned long long D=0;
    unsigned int frac_fixed=0;
    int k=0,guard=0;
    for(;;){
        k=16-e10;
        if(k<-300||k>348)return -2;
        int at=k+300;
        NxU128 p=(NxU128)m
            *nx_pow10_i128_hi[at]
            +(((NxU128)m
               *nx_pow10_i128_lo[at])>>64);
        int shift=e2+nx_pow10_i128_shift[at]+64+F;
        if(shift>=0||shift<-127)return -2;
        scaled=p>>(unsigned)(-shift);
        unsigned long long d_floor=
            (unsigned long long)(scaled>>F);
        frac_fixed=(unsigned int)scaled
            &((1u<<F)-1);
        if(frac_fixed>(1u<<(F-1))-8&&
           frac_fixed<(1u<<(F-1))+8)
            return -2; /* D rounding ambiguous here */
        D=d_floor+(frac_fixed>(1u<<(F-1)));
        if(D>=10000000000000000ULL&&
           D<100000000000000000ULL)break;
        e10+=D>=100000000000000000ULL?1:-1;
        if(++guard>4)return -2;
    }
    int at=k+300;
    /* Half interval width in fixed point:
       2^(e2-1)*10^k*2^F = T*2^(shift+e2-1+F). */
    int wshift=nx_pow10_i128_shift[at]+e2-1+F;
    if(wshift>=-64)return -2;
    int r=-wshift;
    if(r>=128)return -2;
    unsigned long long w_hi=r>=64
        ?nx_pow10_i128_hi[at]>>(unsigned)(r-64)
        :0;
    if(!w_hi)return -2;
    int binade=m==(1ULL<<52)&&bexp>=1;
    unsigned long long w_lo=binade?w_hi/2:w_hi;
    NxU128 blo=scaled-w_lo;
    NxU128 bhi=scaled+w_hi;
    struct NxFmt f;
    f.P=17;f.neg=neg;f.e10=e10;f.as_float=0;
    f.int_path=1;f.D=D;
    f.blo_i=(unsigned long long)(blo>>F);
    f.bhi_i=(unsigned long long)(bhi>>F)
        +(((unsigned int)bhi&((1u<<F)-1))>0);
    unsigned int blo_frac=(unsigned int)blo&((1u<<F)-1);
    unsigned int bhi_frac=(unsigned int)bhi&((1u<<F)-1);
    f.blo_decisive=blo_frac>(1u<<F)/50&&
        blo_frac<(1u<<F)*49/50;
    f.bhi_decisive=bhi_frac>(1u<<F)/50&&
        bhi_frac<(1u<<F)*49/50;
    f.a=a;f.la=0;f.prev=0;f.next=0;
    f.delta_sign=frac_fixed<=8||
            frac_fixed>=(1u<<F)-8?0
        :frac_fixed<(1u<<(F-1))?1:-1;
    return format_from_digits(&f);
}
#endif /* __SIZEOF_INT128__ */
static int format_shortest_fast(double value,
                                int max_precision,
                                int as_float){
#if defined(__SIZEOF_INT128__)
    if(!as_float&&max_precision==17&&isfinite(value)&&
       value!=0.0){
        int r=format_shortest_int(value);
        if(r!=-2)return r;
    }
#endif
    return format_shortest_ld(value,max_precision,
                              as_float);
}
#endif /* LDBL_MANT_DIG>=64 */
