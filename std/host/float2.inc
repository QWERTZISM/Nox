int nx_py_format_shortest(double value,int max_precision,
                          int as_float){
    if(max_precision<1)max_precision=1;
    if(max_precision>17)max_precision=17;
#if LDBL_MANT_DIG>=64
    {
        int fast=format_shortest_fast(value,max_precision,
                                      as_float);
        if(fast>=0)return fast;
    }
#endif
    int lo=1,hi=max_precision;
    while(lo<hi){
        int mid=lo+(hi-lo)/2;
        if(format_g_roundtrips(value,mid,as_float))hi=mid;
        else lo=mid+1;
    }
    return nx_py_format_g(value,lo);
}
/* Fast plain-decimal parse (float_format's parse-back half
   was glibc strtod at ~137 ns; Rust's parser is
   Eisel-Lemire class). Scan [space][sign]digits[.digits]
   or .digits, with optional exponent, collecting at most
   19 significant digits into w so value = w*10^exp10
   exactly; then one long double product (w exact in the
   64-bit mantissa, pow10 correctly rounded by strtold,
   product rounding: total relative error <2^-63) and a
   midpoint-margin check: if the product is within
   2^-60 relative of either neighbouring-double midpoint,
   the rounding decision could differ from the true
   value's and we fall back to strtod, as we do for
   >19 significant digits, overflow, underflow to
   subnormal/zero (strtod's errno contract), hex, inf/nan
   and anything not plain decimal. Consumed length
   matches strtod for plain tokens, including a bare
   trailing 'e'/'e+' not being consumed. Assumes '.'
   decimal point, as does the %g formatting above (the
   locale module only accepts C/en_US). Platforms where
   long double is just double keep strtod. */
#if LDBL_MANT_DIG>=64
static int nx_parse_decimal_fast(const char *text,
                                 double *out,int *consumed){
    const unsigned char *p=(const unsigned char *)text;
    while(*p==' '||*p=='\t'||*p=='\n'||*p=='\v'||
          *p=='\f'||*p=='\r')p++;
    int neg=0;
    if(*p=='+'||*p=='-'){neg=*p=='-';p++;}
    if(p[0]=='0'&&(p[1]=='x'||p[1]=='X'))return 0;
    unsigned long long w=0;
    int wdigits=0,seen_digit=0,big=0;
    long exp10=0;
    /* Significant digits two at a time: the w=w*10+d
       dependency chain is half the parse cost at 17
       digits. Leading zeros are skipped first so the
       pair loop needs no zero case. */
    while(*p=='0'){seen_digit=1;p++;}
    while(wdigits<=17&&p[0]>='0'&&p[0]<='9'&&
          p[1]>='0'&&p[1]<='9'){
        seen_digit=1;
        w=w*100+(unsigned)(p[0]-'0')*10+(unsigned)(p[1]-'0');
        wdigits+=2;p+=2;
    }
    while(*p>='0'&&*p<='9'){
        int d=*p++-'0';
        seen_digit=1;
        if(wdigits<19){w=w*10+(unsigned)d;wdigits++;}
        else if(!d)exp10++;
        else big=1;
    }
    if(*p=='.'){
        p++;
        if(!w){
            while(*p=='0'){seen_digit=1;exp10--;p++;}
        }
        while(wdigits<=17&&p[0]>='0'&&p[0]<='9'&&
              p[1]>='0'&&p[1]<='9'){
            seen_digit=1;
            w=w*100+(unsigned)(p[0]-'0')*10
                +(unsigned)(p[1]-'0');
            wdigits+=2;exp10-=2;p+=2;
        }
        while(*p>='0'&&*p<='9'){
            int d=*p++-'0';
            seen_digit=1;
            if(wdigits<19){
                w=w*10+(unsigned)d;wdigits++;exp10--;
            }else if(d)big=1;
        }
    }
    if(!seen_digit)return 0;
    if(*p=='e'||*p=='E'){
        const unsigned char *q=p+1;
        int eneg=0;
        if(*q=='+'||*q=='-'){eneg=*q=='-';q++;}
        if(*q>='0'&&*q<='9'){
            long e=0;
            while(*q>='0'&&*q<='9'){
                if(e<100000)e=e*10+(*q-'0');
                q++;
            }
            exp10+=eneg?-e:e;
            p=q;
        }
    }
    *consumed=(int)(p-(const unsigned char *)text);
    if(!w){*out=neg?-0.0:0.0;return 1;}
    if(big)return 0;
    while(w%10==0){w/=10;exp10++;}
    if(exp10>350||exp10<-350)return 0;
#if defined(__SIZEOF_INT128__)
    /* Integer rounding via the pow10 table: P below is
       w*10^exp10 scaled by 2^-(shift+64) with <2 units
       of error (table rounding plus truncation), so
       the round-to-nearest-even decision from the top
       55 bits is exact unless the dropped field sits
       within 8 units of a midpoint, which falls back
       to strtod like overflow/subnormal results. */
    if(exp10>=-300&&exp10<=348){
        int at=(int)exp10+300;
        NxU128 p=(NxU128)w*nx_pow10_i128_hi[at]
            +(((NxU128)w*nx_pow10_i128_lo[at])>>64);
        unsigned long long phi=(unsigned long long)(p>>64);
        int bitlen=phi?128-__builtin_clzll(phi)
            :64-__builtin_clzll((unsigned long long)p);
        int e=bitlen-1+nx_pow10_i128_shift[at]+64;
        if(e>1022||e<-1022)return 0;
        int shift=bitlen-55;
        unsigned long long kept=
            (unsigned long long)(p>>(unsigned)shift);
        NxU128 dropped=p-((NxU128)kept<<(unsigned)shift);
        unsigned long long guard=kept&3;
        int round_up;
        if(guard<2){
            if(guard==1&&dropped>
                    (((NxU128)1<<(unsigned)shift)-8))
                return 0;
            round_up=0;
        }else if(guard==2){
            if(dropped<=8)return 0;
            round_up=1;
        }else round_up=1;
        unsigned long long mant=kept>>2;
        if(round_up)mant++;
        if(mant>=(1ULL<<53)){mant>>=1;e++;}
        if(e>1023)return 0;
        unsigned long long dbits=
            ((unsigned long long)(e+1023)<<52)|
            (mant&0xfffffffffffffULL);
        double d;
        memcpy(&d,&dbits,sizeof(d));
        *out=neg?-d:d;
        return 1;
    }
#endif
    long double lw=w<9223372036854775808ULL
        ?(long double)(long long)w
        :(long double)(long long)(w>>1)*2.0L
            +(long double)(long long)(w&1);
    long double v=lw*nx_pow10((int)exp10);
    double d=(double)v;
    if(!isfinite(d)||d==0.0||
       d<2.2250738585072014e-308)return 0;
    unsigned long long db,pb,nb;
    double prev,next;
    memcpy(&db,&d,sizeof(db));
    pb=db-1;nb=db+1;
    memcpy(&prev,&pb,sizeof(prev));
    memcpy(&next,&nb,sizeof(next));
    long double mid_lo=((long double)prev+(long double)d)
        *0.5L;
    long double mid_hi=isinf(next)
        ?(long double)d+((long double)d-(long double)prev)
            *0.5L
        :((long double)next+(long double)d)*0.5L;
    long double margin=(long double)d*0x1p-60L;
    if(v-mid_lo<=margin||mid_hi-v<=margin)return 0;
    *out=neg?-d:d;
    return 1;
}
#endif
double nx_py_parse_double(const char *text){
#if LDBL_MANT_DIG>=64
    double fast;
    int consumed;
    if(nx_parse_decimal_fast(text,&fast,&consumed)){
        py_consumed=consumed;
        return fast;
    }
#endif
    char *end=NULL;
    double value=strtod(text,&end);
    py_consumed=end?(int)(end-text):0;
    return value;
}
int nx_py_parse_consumed(void){return py_consumed;}
/* Parse the nx_py_format_g result buffer in place (Phase 3:
   shortest-round-trip search previously copied the candidate
   into an owned String plus a legacy arena copy per precision
   tried, up to 17 times per value). */
double nx_py_parse_result(void){
    return nx_py_parse_double(result);
}
/* Eight result-buffer bytes at once, little-endian, for
   pyi_host_text: an extern cannot return a string, and
   the byte-at-a-time nx_byte copy cost an extern call
   per byte. Out-of-range bytes read as zero; the caller
   only appends the first n. */
unsigned long long nx_py_result_word(int at){
    unsigned long long word=0;
    if(at<0||at>=(int)sizeof(result))return 0;
    int count=(int)sizeof(result)-at;
    if(count>8)count=8;
    memcpy(&word,result+at,(size_t)count);
    return word;
}
/* Python repr() shape in one host call: the exact
   transform pyi_double_text used to do in Nox over the
   %g text (inf/nan/signed zero, exponent form only
   outside [1e-4,1e16), integral values keep '.0',
   exponent at least two digits), leaving the finished
   text in result[] for pyi_host_text. Byte-identical
   output; the Nox side is now one call plus the copy. */
int nx_py_format_python(double value){
    const char *special=NULL;
    if(isnan(value))special="nan";
    else if(isinf(value))special=value<0?"-inf":"inf";
    else if(value==0.0)special=signbit(value)?"-0.0":"0.0";
    if(special){
        size_t n=strlen(special);
        memcpy(result,special,n+1);
        return (int)n;
    }
    int n=nx_py_format_shortest(value,17,0);
    if(n<0)return n;
    char buf[64];
    memcpy(buf,result,(size_t)n+1);
    char *e=strchr(buf,'e');
    if(!e){
        if(!strchr(buf,'.')){
            memcpy(result+n,".0",3);
            return n+2;
        }
        return n;
    }
    int exp=atoi(e+1);
    if(exp<-4||exp>=16){
        /* %g already pads the exponent to two digits;
           keep the old Nox guard for other libcs. */
        if((int)strlen(e+1)-1>=2)return n;
        char *o=result;
        size_t head=(size_t)(e-buf)+2; /* through sign */
        memcpy(o,buf,head);o+=head;
        *o++='0';
        size_t tail=strlen(e+2);
        memcpy(o,e+2,tail+1);
        return (int)(o+tail-result);
    }
    /* Expand to fixed notation: digits of the mantissa
       with the point at exp+1. */
    char digits[20];
    int nd=0,neg=buf[0]=='-';
    for(char *p=buf;p<e;p++)
        if(*p>='0'&&*p<='9')digits[nd++]=*p;
    char *o=result;
    if(neg)*o++='-';
    int point=exp+1;
    if(point<=0){
        *o++='0';*o++='.';
        for(int i=0;i<-point;i++)*o++='0';
        memcpy(o,digits,(size_t)nd);o+=nd;
    }else if(point>=nd){
        memcpy(o,digits,(size_t)nd);o+=nd;
        for(int i=nd;i<point;i++)*o++='0';
        *o++='.';*o++='0';
    }else{
        memcpy(o,digits,(size_t)point);o+=point;
        *o++='.';
        memcpy(o,digits+point,(size_t)(nd-point));
        o+=nd-point;
    }
    *o=0;
    return (int)(o-result);
}
static int nx_py_is_space(unsigned char b){
    return b==' '||b=='\t'||b=='\n'||b=='\r'||b==11||b==12;
}
static int nx_py_ieq(const char *body,size_t n,
                     const char *word){
    if(strlen(word)!=n)return 0;
    for(size_t i=0;i<n;i++){
        unsigned char b=(unsigned char)body[i];
        if(b>='A'&&b<='Z')b+=32;
        if(b!=(unsigned char)word[i])return 0;
    }
    return 1;
}
/* Python float(text) subset in one host call: the exact
   validation pyi_parse_double used to do in Nox (trim,
   plain-decimal fast path, inf/infinity/nan spellings,
   single underscores between digits, hex rejected only
   in the unsigned 0x form the old code checked -- a
   signed hex float still reaches strtod, as before).
   On success py_consumed is the full text length; on
   failure -1. The Nox side is one call plus the check,
   instead of a per-byte plainness scan in Nox. */
double nx_py_parse_python(const char *text){
    size_t len=strlen(text),i=0,j=len;
    while(i<j&&nx_py_is_space((unsigned char)text[i]))i++;
    while(j>i&&nx_py_is_space((unsigned char)text[j-1]))j--;
    if(i>=j){py_consumed=-1;return 0.0;}
    int plain=1;
    for(size_t k=i;k<j;k++){
        unsigned char b=(unsigned char)text[k];
        if(!(b>='0'&&b<='9')&&b!='.'&&b!='+'&&b!='-'&&
           b!='e'&&b!='E'){plain=0;break;}
    }
    if(plain){
        double value=nx_py_parse_double(text);
        if(py_consumed!=(int)j){py_consumed=-1;return 0.0;}
        py_consumed=(int)len;
        return value;
    }
    const char *body=text+i;
    size_t n=j-i;
    if(nx_py_ieq(body,n,"inf")||nx_py_ieq(body,n,"+inf")||
       nx_py_ieq(body,n,"infinity")||
       nx_py_ieq(body,n,"+infinity")){
        py_consumed=(int)len;return INFINITY;
    }
    if(nx_py_ieq(body,n,"-inf")||
       nx_py_ieq(body,n,"-infinity")){
        py_consumed=(int)len;return -INFINITY;
    }
    if(nx_py_ieq(body,n,"nan")||nx_py_ieq(body,n,"+nan")||
       nx_py_ieq(body,n,"-nan")){
        /* -NAN: the old Nox 0.0/0.0 bit pattern. */
        py_consumed=(int)len;return -NAN;
    }
    char *cleaned=malloc(n+1);
    if(!cleaned){py_consumed=-1;return 0.0;}
    size_t m=0;
    for(size_t k=0;k<n;k++){
        unsigned char b=(unsigned char)body[k];
        if(b=='_'){
            if(k==0||k+1>=n||
               !(body[k-1]>='0'&&body[k-1]<='9')||
               !(body[k+1]>='0'&&body[k+1]<='9')){
                free(cleaned);py_consumed=-1;return 0.0;
            }
            continue;
        }
        cleaned[m++]=(char)b;
    }
    cleaned[m]=0;
    if(m>=2&&cleaned[0]=='0'&&
       (cleaned[1]=='x'||cleaned[1]=='X')){
        free(cleaned);py_consumed=-1;return 0.0;
    }
    double value=nx_py_parse_double(cleaned);
    int consumed=py_consumed;
    free(cleaned);
    if(consumed!=(int)m){py_consumed=-1;return 0.0;}
    py_consumed=(int)len;
    return value;
}
