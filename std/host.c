// SPDX-License-Identifier: MIT
// Host services for the Nox host module. Each call copies its arguments.
//
// Platform mapping (P2 item 4): Linux and macOS share the POSIX path
// (macOS differs in executable-path lookup and SHA-256 provider:
// CommonCrypto instead of OpenSSL). Windows uses Win32 file/process
// APIs and BCrypt for SHA-256, so no OpenSSL dependency is needed
// there. Link: -lcrypto (Linux), -lbcrypt (Windows), none extra
// (macOS, CommonCrypto is in libSystem).
#ifndef _WIN32
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#include <mach-o/dyld.h>
#else
#include <openssl/evp.h>
#endif
#else
#include <windows.h>
#include <bcrypt.h>
#include <direct.h>
#include <io.h>
#include <sys/stat.h>
#ifndef PATH_MAX
#define PATH_MAX MAX_PATH
#endif
#endif
#include <errno.h>
#include <float.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static _Thread_local char result[262145];
static _Thread_local char *args[257];
static _Thread_local int used;

int nx_byte(int at) {
    return at>=0 && at<(int)sizeof(result) ? (unsigned char)result[at] : -1;
}
int nx_kind(const char *path) {
#ifdef _WIN32
    DWORD attrs=GetFileAttributesA(path);
    if(attrs==INVALID_FILE_ATTRIBUTES)
        return GetLastError()==ERROR_FILE_NOT_FOUND||GetLastError()==ERROR_PATH_NOT_FOUND?0:-1;
    if(attrs&FILE_ATTRIBUTE_REPARSE_POINT)return -1;
    return attrs&FILE_ATTRIBUTE_DIRECTORY?2:1;
#else
    struct stat s;
    if(lstat(path,&s))return errno==ENOENT?0:-1;
    return S_ISREG(s.st_mode)?1:S_ISDIR(s.st_mode)?2:-1;
#endif
}
int nx_real(const char *path) {
#ifdef _WIN32
    if(!_fullpath(result,path,sizeof(result)))return -1;
#else
    if(!realpath(path,result))return -1;
#endif
    return (int)strlen(result);
}
int nx_home(void) {
#ifdef _WIN32
    DWORD n=GetModuleFileNameA(NULL,result,PATH_MAX);
    if(!n || n>=PATH_MAX)return -1;
    char *slash=strrchr(result,'\\');
    char *fwd=strrchr(result,'/');
    if(fwd && (!slash || fwd>slash))slash=fwd;
    return slash?(int)(slash-result):-1;
#elif defined(__APPLE__)
    uint32_t size=PATH_MAX;
    if(_NSGetExecutablePath(result,&size))return -1;
    char *slash=strrchr(result,'/');
    return slash?(int)(slash-result):-1;
#else
    ssize_t n=readlink("/proc/self/exe",result,PATH_MAX);
    if(n<=0 || n>=PATH_MAX)return -1;
    result[n]=0;
    char *slash=strrchr(result,'/');
    return slash?(int)(slash-result):-1;
#endif
}
int nx_temp(const char *base) {
    int n=snprintf(result,sizeof(result),"%s/.nx-XXXXXX",base);
    if(n<0 || n>=PATH_MAX)return -1;
#ifdef _WIN32
    if(_mktemp_s(result,sizeof(result)) || _mkdir(result))return -1;
#else
    if(!mkdtemp(result))return -1;
#endif
    return n;
}
#ifndef _WIN32
static int compare(const struct dirent **a,const struct dirent **b) {
    return strcmp((*a)->d_name,(*b)->d_name);
}
#endif
int nx_list(const char *path) {
    size_t n=0;
    int ok=1;
#ifdef _WIN32
    char pattern[PATH_MAX];
    if(snprintf(pattern,sizeof(pattern),"%s\\*",path)>=PATH_MAX)return -1;
    /* Collect then sort: FindFirstFile order is filesystem order. */
    static _Thread_local char *names[8192];
    int count=0;
    WIN32_FIND_DATAA found;
    HANDLE handle=FindFirstFileA(pattern,&found);
    if(handle==INVALID_HANDLE_VALUE)return -1;
    do{
        const char *name=found.cFileName;
        if(strcmp(name,".") && strcmp(name,"..")){
            if(count==8192 || !(names[count]=_strdup(name)))ok=0;
            else count++;
        }
    }while(ok && FindNextFileA(handle,&found));
    FindClose(handle);
    for(int i=1;i<count;i++){
        char *name=names[i];int j=i-1;
        while(j>=0 && strcmp(names[j],name)>0){names[j+1]=names[j];j--;}
        names[j+1]=name;
    }
    for(int i=0;i<count;i++){
        size_t size=strlen(names[i]);
        if(strchr(names[i],'\n') || size+n+1>=sizeof(result))ok=0;
        if(ok){memcpy(result+n,names[i],size);n+=size;result[n++]='\n';}
        free(names[i]);
    }
    return ok?(int)n:-1;
#else
    struct dirent **all=NULL;
    int count=scandir(path,&all,NULL,compare);
    if(count<0)return -1;
    for(int i=0;i<count;i++){
        const char *name=all[i]->d_name;
        size_t size=strlen(name);
        if(strcmp(name,".") && strcmp(name,"..")){
            if(strchr(name,'\n') || size+n+1>=sizeof(result))ok=0;
            if(ok){memcpy(result+n,name,size);n+=size;result[n++]='\n';}
        }
        free(all[i]);
    }
    free(all);
    return ok?(int)n:-1;
#endif
}
static int digest(const char *text,FILE *f) {
    unsigned char hash[32],buf[16384];
#ifdef _WIN32
    BCRYPT_ALG_HANDLE alg=NULL;
    BCRYPT_HASH_HANDLE handle=NULL;
    if(BCryptOpenAlgorithmProvider(&alg,BCRYPT_SHA256_ALGORITHM,NULL,0))return -1;
    int ok=!BCryptCreateHash(alg,&handle,NULL,0,NULL,0,0);
    if(ok && f){
        size_t n;
        while(ok && (n=fread(buf,1,sizeof(buf),f)))
            ok=!BCryptHashData(handle,buf,(ULONG)n,0);
        if(ferror(f))ok=0;
    }else if(ok)ok=!BCryptHashData(handle,(PUCHAR)text,(ULONG)strlen(text),0);
    if(ok)ok=!BCryptFinishHash(handle,hash,32,0);
    if(handle)BCryptDestroyHash(handle);
    BCryptCloseAlgorithmProvider(alg,0);
    if(!ok)return -1;
#elif defined(__APPLE__)
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    if(f){
        size_t n;
        while((n=fread(buf,1,sizeof(buf),f)))CC_SHA256_Update(&ctx,buf,(CC_LONG)n);
        if(ferror(f))return -1;
    }else CC_SHA256_Update(&ctx,text,(CC_LONG)strlen(text));
    CC_SHA256_Final(hash,&ctx);
#else
    unsigned int length=0;
    EVP_MD_CTX *ctx=EVP_MD_CTX_new();
    if(!ctx)return -1;
    int ok=EVP_DigestInit_ex(ctx,EVP_sha256(),NULL);
    if(f){
        size_t n;
        while(ok && (n=fread(buf,1,sizeof(buf),f)))ok=EVP_DigestUpdate(ctx,buf,n);
        if(ferror(f))ok=0;
    }else if(ok)ok=EVP_DigestUpdate(ctx,text,strlen(text));
    if(ok)ok=EVP_DigestFinal_ex(ctx,hash,&length);
    EVP_MD_CTX_free(ctx);
    if(!ok || length!=32)return -1;
#endif
    for(int i=0;i<32;i++)snprintf(result+2*i,3,"%02x",hash[i]);
    return 64;
}
int nx_sha(const char *s){return digest(s,NULL);}
int nx_file_sha(const char *path){
    FILE *f=fopen(path,"rb");
    if(!f)return -1;
    int n=digest(NULL,f);
    return fclose(f)?-1:n;
}
void nx_clear(void){
    while(used)free(args[--used]);
    args[0]=NULL;
}
int nx_arg(const char *s){
#ifdef _WIN32
    char *copy=_strdup(s);
#else
    char *copy=strdup(s);
#endif
    if(used==256 || !copy){free(copy);return -1;}
    args[used]=copy;
    args[++used]=NULL;
    return 0;
}
int nx_execute_in(const char *dir,const char *capture){
    if(!used)return -1;
    if(fflush(NULL)){nx_clear();return -1;}
#ifdef _WIN32
    /* Build a quoted command line; CreateProcess has no argv array. */
    static _Thread_local char command[32768];
    size_t n=0;
    for(int i=0;i<used;i++){
        const char *arg=args[i];
        int quote=!*arg || strpbrk(arg," \t\"")!=NULL;
        if(n+strlen(arg)*2+4>=sizeof(command)){nx_clear();return -1;}
        if(i)command[n++]=' ';
        if(quote)command[n++]='"';
        for(const char *p=arg;*p;p++){
            if(*p=='"' || *p=='\\')command[n++]='\\';
            command[n++]=*p;
        }
        if(quote)command[n++]='"';
    }
    command[n]=0;
    STARTUPINFOA startup;memset(&startup,0,sizeof(startup));startup.cb=sizeof(startup);
    PROCESS_INFORMATION process;
    HANDLE capture_handle=NULL;
    if(*capture){
        SECURITY_ATTRIBUTES security;memset(&security,0,sizeof(security));security.nLength=sizeof(security);security.bInheritHandle=TRUE;
        capture_handle=CreateFileA(capture,GENERIC_WRITE,0,&security,
            CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
        if(capture_handle==INVALID_HANDLE_VALUE){nx_clear();return 126;}
        startup.dwFlags=STARTF_USESTDHANDLES;
        startup.hStdOutput=capture_handle;
        startup.hStdError=GetStdHandle(STD_ERROR_HANDLE);
        startup.hStdInput=GetStdHandle(STD_INPUT_HANDLE);
    }
    BOOL started=CreateProcessA(NULL,command,NULL,NULL,TRUE,0,NULL,
        *dir?dir:NULL,&startup,&process);
    DWORD error=GetLastError();
    nx_clear();
    if(capture_handle)CloseHandle(capture_handle);
    if(!started)return error==ERROR_FILE_NOT_FOUND?127:126;
    WaitForSingleObject(process.hProcess,INFINITE);
    DWORD code=126;
    GetExitCodeProcess(process.hProcess,&code);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return (int)code;
#else
    pid_t pid=fork();
    if(pid==0){
        if(*dir && chdir(dir))_exit(126);
        if(*capture){
            int fd=open(capture,O_CREAT|O_EXCL|O_WRONLY,0600);
            if(fd<0 || dup2(fd,STDOUT_FILENO)<0)_exit(126);
            if(fd!=STDOUT_FILENO)close(fd);
        }
        execv(args[0],args);
        _exit(errno==ENOENT?127:126);
    }
    nx_clear();
    if(pid<0)return -1;
    int status;
    while(waitpid(pid,&status,0)<0)if(errno!=EINTR)return -1;
    if(WIFEXITED(status))return WEXITSTATUS(status);
    return WIFSIGNALED(status)?128+WTERMSIG(status):-1;
#endif
}
int nx_execute(void){return nx_execute_in("","");}

/* Python-named stdlib tier 1 host services (0.62, std/nx modules).
   Same result-buffer contract as above: functions returning a length
   place bytes in result[] for nx_byte(); -1 (or -errno where noted)
   is failure. POSIX path is executed in tests; Windows branches are
   cross-compile checked only, like the rest of this file. */
#include <math.h>
#include <time.h>
#ifndef _WIN32
#include <sys/stat.h>
#if defined(__linux__)
#include <sys/random.h>
#endif
extern char **environ;
#endif
static _Thread_local int py_consumed;
int nx_py_errno(void){return errno;}
int nx_py_getenv(const char *name){
    const char *value=getenv(name);
    if(!value)return -1;
    size_t n=strlen(value);
    if(n>=sizeof(result))return -1;
    memcpy(result,value,n);
    return (int)n;
}
int nx_py_environ(void){
    size_t n=0;
#ifdef _WIN32
    /* MinGW and UCRT expose different _environ import symbols. */
    LPCH block=GetEnvironmentStringsA();
    if(!block)return -1;
    for(const char *entry=block;*entry;entry+=strlen(entry)+1){
        if(*entry=='=')continue; /* Windows drive working directories */
        size_t size=strlen(entry);
        if(strchr(entry,'\n') || size+1>=sizeof(result)-n){
            FreeEnvironmentStringsA(block);
            return -1;
        }
        memcpy(result+n,entry,size);
        n+=size;
        result[n++]='\n';
    }
    FreeEnvironmentStringsA(block);
#else
    char **env=environ;
    if(!env)return -1;
    for(int i=0;env[i];i++){
        size_t size=strlen(env[i]);
        if(strchr(env[i],'\n') || n+size+1>=sizeof(result))return -1;
        memcpy(result+n,env[i],size);n+=size;result[n++]='\n';
    }
#endif
    return (int)n;
}
int nx_py_getcwd(void){
#ifdef _WIN32
    if(!_getcwd(result,sizeof(result)))return -errno;
#else
    if(!getcwd(result,sizeof(result)))return -errno;
#endif
    return (int)strlen(result);
}
/* os_stat asks for fields 0..7 of one path in sequence. Field 0
 * always stats fresh and snapshots all fields (thread-local);
 * fields 1..7 for the same path serve that snapshot, so one
 * os_stat costs one stat syscall and returns one consistent
 * snapshot instead of eight. Serving field 7 consumes the
 * snapshot; a lone field 1..7 request (no preceding field 0, or
 * a different path) stats fresh and does not snapshot, so no
 * caller can observe stale data. */
static _Thread_local long long stat_snapshot[8];
static _Thread_local char stat_snapshot_path[PATH_MAX];
static _Thread_local int stat_snapshot_valid;
long long nx_py_stat(const char *path,int field){
    if(field<0||field>7)return -1;
    if(field>0&&stat_snapshot_valid&&
       !strcmp(path,stat_snapshot_path)){
        long long value=stat_snapshot[field];
        if(field==7)stat_snapshot_valid=0;
        return value;
    }
    long long fields[8];
#ifdef _WIN32
    struct _stat64 s;
    if(_stat64(path,&s)){stat_snapshot_valid=0;return -1;}
    fields[0]=(long long)s.st_size;
    fields[1]=(long long)s.st_mtime;
    fields[2]=0;
    fields[3]=(long long)s.st_mode;
    fields[4]=(s.st_mode&_S_IFMT)==_S_IFDIR?1:0;
    fields[5]=(s.st_mode&_S_IFMT)==_S_IFREG?1:0;
    fields[6]=(long long)s.st_atime;
    fields[7]=(long long)s.st_ctime;
#else
    struct stat s;
    if(stat(path,&s)){stat_snapshot_valid=0;return -1;}
    fields[0]=(long long)s.st_size;
    fields[1]=(long long)s.st_mtime;
#if defined(__APPLE__)
    fields[2]=(long long)s.st_mtimespec.tv_nsec;
#else
    fields[2]=(long long)s.st_mtim.tv_nsec;
#endif
    fields[3]=(long long)s.st_mode;
    fields[4]=S_ISDIR(s.st_mode)?1:0;
    fields[5]=S_ISREG(s.st_mode)?1:0;
    fields[6]=(long long)s.st_atime;
    fields[7]=(long long)s.st_ctime;
#endif
    if(field==0&&strlen(path)<sizeof(stat_snapshot_path)){
        memcpy(stat_snapshot,fields,sizeof(fields));
        strcpy(stat_snapshot_path,path);
        stat_snapshot_valid=1;
    }else if(field==0){
        stat_snapshot_valid=0;
    }
    return fields[field];
}
long long nx_py_clock_ns(int which){
#ifdef _WIN32
    if(which==0){
        FILETIME ft;GetSystemTimeAsFileTime(&ft);
        unsigned long long t=((unsigned long long)ft.dwHighDateTime<<32)|ft.dwLowDateTime;
        return (long long)((t-116444736000000000ULL)*100ULL);
    }
    LARGE_INTEGER freq,count;
    QueryPerformanceFrequency(&freq);QueryPerformanceCounter(&count);
    return (long long)(count.QuadPart/freq.QuadPart*1000000000LL+
        count.QuadPart%freq.QuadPart*1000000000LL/freq.QuadPart);
#else
    struct timespec ts;
    clockid_t clock=which==0?CLOCK_REALTIME:which==2?CLOCK_PROCESS_CPUTIME_ID:CLOCK_MONOTONIC;
    if(clock_gettime(clock,&ts))return -1;
    return (long long)ts.tv_sec*1000000000LL+ts.tv_nsec;
#endif
}
int nx_py_sleep_ns(long long ns){
    if(ns<0)return -1;
#ifdef _WIN32
    Sleep((DWORD)((ns+999999)/1000000));
    return 0;
#else
    struct timespec ts={(time_t)(ns/1000000000LL),(long)(ns%1000000000LL)};
    while(nanosleep(&ts,&ts))if(errno!=EINTR)return -1;
    return 0;
#endif
}
#include "host/float.inc"
#include "host/float2.inc"
int nx_py_urandom(int count){
    if(count<0 || count>=(int)sizeof(result))return -1;
#ifdef _WIN32
    if(BCryptGenRandom(NULL,(PUCHAR)result,(ULONG)count,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return -1;
#elif defined(__APPLE__)
    /* macOS getentropy fails above 256 bytes (0.74 hardening). */
    for(int done=0;done<count;){
        int chunk=count-done>256?256:count-done;
        if(getentropy(result+done,(size_t)chunk))return -1;
        done+=chunk;
    }
#elif defined(__linux__)
    int done=0;
    while(done<count){
        ssize_t n=getrandom(result+done,(size_t)(count-done),0);
        if(n<0){if(errno==EINTR)continue;return -1;}
        done+=(int)n;
    }
#else
    FILE *f=fopen("/dev/urandom","rb");
    if(!f)return -1;
    size_t n=fread(result,1,(size_t)count,f);
    fclose(f);
    if(n!=(size_t)count)return -1;
#endif
    return count;
}
int nx_py_readline(void){
    if(!fgets(result,sizeof(result),stdin))return -1;
    return (int)strlen(result);
}
int nx_nx_hostname(void){
#ifdef _WIN32
    DWORD n=sizeof(result);
    if(!GetComputerNameA(result,&n))return -1;
    return (int)n;
#else
    if(gethostname(result,sizeof(result)))return -1;
    result[sizeof(result)-1]=0;
    return (int)strlen(result);
#endif
}
int nx_py_cpu_count(void){
#ifdef _WIN32
    SYSTEM_INFO info;GetSystemInfo(&info);
    return (int)info.dwNumberOfProcessors;
#else
    long n=sysconf(_SC_NPROCESSORS_ONLN);
    return n>0?(int)n:-1;
#endif
}
long long nx_py_local_offset(long long epoch){
#ifdef _WIN32
    /* GetTimeZoneInformation, not _get_timezone: the latter is
       UCRT-only and fails to link against msvcrt mingw (0.74,
       found by the Wine JSON corpus link). Bias is minutes west
       of UTC; local offset east is its negation. DST bias is
       ignored, matching the previous standard-time-only value. */
    TIME_ZONE_INFORMATION tz;
    if(GetTimeZoneInformation(&tz)==TIME_ZONE_ID_INVALID)return 0;
    return -(long long)tz.Bias*60;
#else
    time_t t=(time_t)epoch;
    struct tm local;
    if(!localtime_r(&t,&local))return 0;
#if defined(__USE_BSD) || defined(__APPLE__) || defined(__linux__)
    return (long long)local.tm_gmtoff;
#else
    return 0;
#endif
#endif
}
int nx_py_write_fd(int fd,const char *text){
    size_t n=strlen(text),done=0;
    while(done<n){
#ifdef _WIN32
        int wrote=_write(fd,text+done,(unsigned)(n-done));
#else
        ssize_t wrote=write(fd,text+done,n-done);
#endif
        if(wrote<=0)return -1;
        done+=(size_t)wrote;
    }
    return (int)n;
}
int nx_py_isatty(int fd){
#ifdef _WIN32
    return _isatty(fd);
#else
    return isatty(fd);
#endif
}
