// SPDX-License-Identifier: MIT
// Small subset of the LLVM C ABI. No C++ or LLVM headers required.
//
// Lazy libLLVM (0.122 tranche B): drivers used to carry a
// DT_NEEDED on libLLVM, so every invocation -- --version,
// check, a frontend error -- paid mapping and constructing
// a ~100 MiB shared library before main ran (measured
// ~19 ms median for --version/check on the bench VM, most
// of it libLLVM load; -z lazy did not help because the
// mapping/constructors dominate, not PLT binding). The
// library is now dlopen'ed on first backend use through
// the symbol table below: check/ast/tir/ir/cfg, usage and
// frontend errors never load it, and in build/obj/lib/asm
// modes a background thread starts the load before the
// frontend runs so it overlaps frontend work instead of
// serialising after it. Generated code is unchanged: the
// same LLVM entry points are called with the same
// arguments, only resolved through function pointers.
//
// Which library: $NIX_LLVM_LIB if set (exact path or
// soname, no fallback), else the soname the Makefile
// selected at build time (NIX_LLVM_SONAME, with the
// executable's RUNPATH still pointing at a user-local
// LLVM tree so dlopen finds it), else the documented
// fallback sonames. A driver still linked directly
// against libLLVM by an older build script is detected
// through RTLD_DEFAULT and used as-is. Load failure is
// reported, with the names tried, only when the backend
// is actually reached; a failed preload never masks a
// frontend diagnostic. NIX_LLVM_PRELOAD=0 disables the
// background thread (load stays lazy and synchronous).
#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE 1
#endif
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#include <pthread.h>
#include <unistd.h>
#endif
typedef void *Ref;
static void fatal(const char *msg){fprintf(stderr,"LLVM: %s\n",msg?msg:"failure");exit(1);}
#include "backend.h"

/* Every LLVM entry point the backend and bridge use, with
   its exact signature. The X-macro generates the function
   pointers the rest of this file calls (same names, so
   call sites are unchanged) and the dlsym resolution
   loop; a library missing any of them is rejected whole
   rather than partially used. */
#define LLVM_INIT_API(X,arch) \
    X(LLVMInitialize##arch##TargetInfo,void,(void)) \
    X(LLVMInitialize##arch##Target,void,(void)) \
    X(LLVMInitialize##arch##TargetMC,void,(void)) \
    X(LLVMInitialize##arch##AsmPrinter,void,(void)) \
    X(LLVMInitialize##arch##AsmParser,void,(void))
#define LLVM_API(X) \
    LLVM_INIT_API(X,X86) LLVM_INIT_API(X,AArch64) \
    LLVM_INIT_API(X,ARM) LLVM_INIT_API(X,RISCV) \
    LLVM_INIT_API(X,WebAssembly) \
    X(LLVMContextCreate,Ref,(void)) \
    X(LLVMCreateMemoryBufferWithMemoryRange,Ref, \
        (const char*,size_t,const char*,int)) \
    X(LLVMParseIRInContext,int,(Ref,Ref,Ref*,char**)) \
    X(LLVMVerifyModule,int,(Ref,int,char**)) \
    X(LLVMGetTargetFromTriple,int,(const char*,Ref*,char**)) \
    X(LLVMCreateTargetMachine,Ref, \
        (Ref,const char*,const char*,const char*,int,int,int)) \
    X(LLVMCreateTargetDataLayout,Ref,(Ref)) \
    X(LLVMSetModuleDataLayout,void,(Ref,Ref)) \
    X(LLVMSetTarget,void,(Ref,const char*)) \
    X(LLVMTargetMachineEmitToFile,int,(Ref,Ref,char*,int,char**)) \
    X(LLVMDisposeModule,void,(Ref)) \
    X(LLVMDisposeTargetMachine,void,(Ref)) \
    X(LLVMDisposeTargetData,void,(Ref)) \
    X(LLVMContextDispose,void,(Ref)) \
    X(LLVMDisposeMessage,void,(char*)) \
    X(LLVMCreatePassBuilderOptions,Ref,(void)) \
    X(LLVMRunPasses,Ref,(Ref,const char*,Ref,Ref)) \
    X(LLVMDisposePassBuilderOptions,void,(Ref)) \
    X(LLVMGetErrorMessage,char*,(Ref)) \
    X(LLVMGetVersion,void,(unsigned*,unsigned*,unsigned*)) \
    X(LLVMGetNamedFunction,Ref,(Ref,const char*)) \
    X(LLVMGetFirstUse,Ref,(Ref)) \
    X(LLVMGetValueName,const char*,(Ref)) \
    X(LLVMGetLinkage,int,(Ref)) \
    X(LLVMSetLinkage,void,(Ref,int)) \
    X(LLVMGetFirstGlobal,Ref,(Ref)) \
    X(LLVMGetNextGlobal,Ref,(Ref)) \
    X(LLVMGetInitializer,Ref,(Ref)) \
    X(LLVMGetNamedGlobal,Ref,(Ref,const char*)) \
    X(LLVMSetInitializer,void,(Ref,Ref)) \
    X(LLVMTypeOf,Ref,(Ref)) \
    X(LLVMGetElementType,Ref,(Ref)) \
    X(LLVMConstNull,Ref,(Ref)) \
    X(LLVMConstArray,Ref,(Ref,Ref*,unsigned)) \
    X(LLVMGetValueKind,int,(Ref)) \
    X(LLVMGetNumOperands,int,(Ref)) \
    X(LLVMGetOperand,Ref,(Ref,unsigned)) \
    X(LLVMGetFirstBasicBlock,Ref,(Ref)) \
    X(LLVMGetNextBasicBlock,Ref,(Ref)) \
    X(LLVMGetFirstInstruction,Ref,(Ref)) \
    X(LLVMGetNextInstruction,Ref,(Ref)) \
    X(LLVMHasPersonalityFn,int,(Ref)) \
    X(LLVMGetPersonalityFn,Ref,(Ref)) \
    X(LLVMGetFirstGlobalAlias,Ref,(Ref)) \
    X(LLVMGetNextGlobalAlias,Ref,(Ref)) \
    X(LLVMGetBasicBlockName,const char*,(Ref)) \
    X(LLVMConstInt,Ref,(Ref,unsigned long long,int)) \
    X(LLVMConstIntGetZExtValue,unsigned long long,(Ref)) \
    X(LLVMSetOperand,void,(Ref,unsigned,Ref)) \
    X(LLVMSetSection,void,(Ref,const char*)) \
    X(LLVMSetValueName2,void,(Ref,const char*,size_t)) \
    X(LLVMDeleteFunction,void,(Ref)) \
    X(LLVMGetFirstFunction,Ref,(Ref)) \
    X(LLVMGetNextFunction,Ref,(Ref)) \
    X(LLVMIsDeclaration,int,(Ref)) \
    X(LLVMAddTargetDependentFunctionAttr,void, \
        (Ref,const char*,const char*)) \
    X(LLVMGetEnumAttributeKindForName,unsigned, \
        (const char*,size_t)) \
    X(LLVMCreateEnumAttribute,Ref,(Ref,unsigned,unsigned long long)) \
    X(LLVMAddAttributeAtIndex,void,(Ref,unsigned,Ref)) \
    X(LLVMPrintModuleToFile,int,(Ref,const char*,char**))
#define LLVM_DECLARE(name,ret,args) static ret (*name)args;
LLVM_API(LLVM_DECLARE)
#undef LLVM_DECLARE
/* All calls hold load_lock. A static flag per target family also
   covers mixed-family and unknown-triple requests in one process. */
#define INIT(A) do { if(!registered_##A){ \
    LLVMInitialize##A##TargetInfo(); LLVMInitialize##A##Target(); \
    LLVMInitialize##A##TargetMC(); LLVMInitialize##A##AsmPrinter(); \
    LLVMInitialize##A##AsmParser(); registered_##A=1; \
} } while(0)
static int registered_X86,registered_AArch64,registered_ARM;
static int registered_RISCV,registered_WebAssembly;

#ifndef NIX_LLVM_SONAME
#define NIX_LLVM_SONAME ""
#endif
/* Load state machine: 0 idle, 1 loading (preload thread
   or a synchronous ensure), 2 ready, 3 failed (load_error
   holds the diagnostic). All transitions under load_lock;
   load_error is written before the state leaves 1, so
   readers that observed 3 under the lock see it whole. */
static int load_state;
static char load_error[1024];
static void *llvm_handle;
#ifdef _WIN32
static SRWLOCK load_lock=SRWLOCK_INIT;
static CONDITION_VARIABLE load_cond=CONDITION_VARIABLE_INIT;
static DWORD loader_tid;
static void load_lock_acquire(void){AcquireSRWLockExclusive(&load_lock);}
static void load_lock_release(void){ReleaseSRWLockExclusive(&load_lock);}
static void load_wait(void){
    SleepConditionVariableSRW(&load_cond,&load_lock,INFINITE,0);
}
static void load_broadcast(void){WakeAllConditionVariable(&load_cond);}
static int loader_is_self(void){
    return loader_tid&&loader_tid==GetCurrentThreadId();
}
#else
static pthread_mutex_t load_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t load_cond=PTHREAD_COND_INITIALIZER;
static pthread_t loader_tid;
static int loader_tid_valid;
static void load_lock_acquire(void){pthread_mutex_lock(&load_lock);}
static void load_lock_release(void){pthread_mutex_unlock(&load_lock);}
static void load_wait(void){pthread_cond_wait(&load_cond,&load_lock);}
static void load_broadcast(void){pthread_cond_broadcast(&load_cond);}
static int loader_is_self(void){
    return loader_tid_valid&&pthread_equal(pthread_self(),loader_tid);
}
#endif
static void *llvm_lookup(void *handle,const char *name){
#ifdef _WIN32
    FARPROC proc=GetProcAddress((HMODULE)handle,name);
    void *sym=NULL;
    if(proc)memcpy(&sym,&proc,sizeof sym);
    return sym;
#else
    return dlsym(handle,name);
#endif
}
static int resolve_all(void *handle,const char **missing){
#define LLVM_RESOLVE(name,ret,args) do{ \
        void *sym=llvm_lookup(handle,#name); \
        if(!sym){*missing=#name;return 0;} \
        memcpy(&name,&sym,sizeof name); \
    }while(0);
    LLVM_API(LLVM_RESOLVE)
#undef LLVM_RESOLVE
    *missing=NULL;
    return 1;
}
static int do_load(void){
    const char *env=getenv("NIX_LLVM_LIB");
    const char *candidates[16];
    int count=0;
    if(env&&*env){
        candidates[count++]=env;
    }else{
#ifndef _WIN32
        /* Already linked directly against libLLVM (older
           build scripts): use the loaded copy instead of
           mapping a second one. A partial match (too old
           a library) falls through to the candidates. */
        dlerror();
        if(dlsym(RTLD_DEFAULT,"LLVMGetVersion")){
            const char *missing=NULL;
            if(resolve_all(RTLD_DEFAULT,&missing)){
                llvm_handle=RTLD_DEFAULT;
                return 1;
            }
        }
#endif
        if(*NIX_LLVM_SONAME)candidates[count++]=NIX_LLVM_SONAME;
#if defined(_WIN32)
        static const char *const fallback[]={
            "libLLVM.dll","LLVM.dll","libLLVM-19.dll",
            "libLLVM-17.dll","libLLVM-20.dll",NULL};
#elif defined(__APPLE__)
        static const char *const fallback[]={
            /* dlopen bare names do not search the executable
               directory or Homebrew prefixes on macOS, so
               name those locations explicitly (item 24).
               Only measured LLVM majors are probed. */
            "@executable_path/libLLVM.dylib",
            "@executable_path/../lib/libLLVM.dylib",
            "libLLVM.dylib","libLLVM-19.dylib",
            "libLLVM-17.dylib","libLLVM-20.dylib",
            "/opt/homebrew/opt/llvm@19/lib/libLLVM.dylib",
            "/usr/local/opt/llvm@19/lib/libLLVM.dylib",
            "/opt/homebrew/opt/llvm@17/lib/libLLVM.dylib",
            "/usr/local/opt/llvm@17/lib/libLLVM.dylib",
            "/opt/homebrew/opt/llvm@20/lib/libLLVM.dylib",
            "/usr/local/opt/llvm@20/lib/libLLVM.dylib",NULL};
#else
        static const char *const fallback[]={
            "libLLVM.so.19.1","libLLVM-17.so.1",
            "libLLVM.so.20.1","libLLVM.so",NULL};
#endif
        for(int i=0;fallback[i];i++)candidates[count++]=fallback[i];
    }
    char tried[512]="";
    char last[512]="no candidate";
    for(int i=0;i<count;i++){
        int duplicate=0;
        for(int j=0;j<i;j++)
            if(!strcmp(candidates[j],candidates[i]))duplicate=1;
        if(duplicate)continue;
        size_t used=strlen(tried);
        snprintf(tried+used,sizeof tried-used,"%s%s",
            used?", ":"",candidates[i]);
#ifdef _WIN32
        void *handle=(void*)LoadLibraryA(candidates[i]);
        if(!handle)
            snprintf(last,sizeof last,"LoadLibrary error %lu",
                (unsigned long)GetLastError());
#else
        dlerror();
        void *handle=dlopen(candidates[i],RTLD_NOW|RTLD_LOCAL);
        if(!handle){
            const char *err=dlerror();
            snprintf(last,sizeof last,"%s",err?err:"dlopen failed");
        }
#endif
        if(!handle)continue;
        const char *missing=NULL;
        if(!resolve_all(handle,&missing)){
            /* Opened but incomplete: fail here rather
               than load a second LLVM beside it. The
               handle is deliberately not closed. */
            snprintf(load_error,sizeof load_error,
                "libLLVM at %s lacks %s; set NIX_LLVM_LIB to a "
                "supported libLLVM (19.1, 17 or 20.1)",
                candidates[i],missing);
            return 0;
        }
        llvm_handle=handle;
        return 1;
    }
    snprintf(load_error,sizeof load_error,
        "could not load libLLVM (tried %s): %s; set "
#ifdef _WIN32
        "NIX_LLVM_LIB=C:\\path\\to\\libLLVM.dll",tried,last);
#elif defined(__APPLE__)
        "NIX_LLVM_LIB=/path/to/libLLVM.dylib",tried,last);
#else
        "NIX_LLVM_LIB=/path/to/libLLVM.so.19.1",tried,last);
#endif
    return 0;
}
/* Exit while the preload thread is inside dlopen would
   race libc teardown against libLLVM's constructors, so
   preload registers this: exit waits for the load to
   settle first. Diagnostics are already printed by then;
   only process exit is delayed, and only in modes that
   asked for the preload. */
static void wait_for_load(void){
    load_lock_acquire();
    while(load_state==1&&!loader_is_self())load_wait();
    load_lock_release();
}
#ifdef _WIN32
static DWORD WINAPI load_thread(void *unused){
    (void)unused;
    int ok=do_load();
    load_lock_acquire();
    load_state=ok?2:3;
    load_broadcast();
    load_lock_release();
    return 0;
}
#else
static void *load_thread(void *unused){
    (void)unused;
    int ok=do_load();
    load_lock_acquire();
    load_state=ok?2:3;
    load_broadcast();
    load_lock_release();
    return NULL;
}
#endif
void nix_backend_preload(void){
    const char *opt_out=getenv("NIX_LLVM_PRELOAD");
    if(opt_out&&!strcmp(opt_out,"0"))return;
    load_lock_acquire();
    if(load_state!=0){load_lock_release();return;}
    load_state=1;
    static int exit_hook;
    if(!exit_hook){exit_hook=1;atexit(wait_for_load);}
#ifdef _WIN32
    HANDLE thread=CreateThread(NULL,0,load_thread,NULL,0,&loader_tid);
    if(thread)CloseHandle(thread);
    else{load_state=0;loader_tid=0;}
#else
    if(pthread_create(&loader_tid,NULL,load_thread,NULL)){
        load_state=0;
    }else{
        loader_tid_valid=1;
        pthread_detach(loader_tid);
    }
#endif
    load_lock_release();
}
/* Load libLLVM now (waiting for a preload in flight), or
   exit 1 with the recorded diagnostic. Only generate()
   and nix_backend_version() call this: the backend is
   genuinely needed at that point. */
static int backend_ensure_ok(void){
    load_lock_acquire();
    while(load_state==1&&!loader_is_self())load_wait();
    if(load_state==0){
        load_state=1;
#ifdef _WIN32
        loader_tid=GetCurrentThreadId();
#else
        loader_tid=pthread_self();loader_tid_valid=1;
#endif
        load_lock_release();
        int ok=do_load();
        load_lock_acquire();
        load_state=ok?2:3;
        load_broadcast();
    }
    int failed=load_state==3;
    (void)llvm_handle; /* retained for process lifetime */
    load_lock_release();
    return !failed;
}
static void backend_ensure(void){
    if(!backend_ensure_ok()){
        fprintf(stderr,"%s\n",load_error);exit(1);
    }
}
int nix_backend_version(void){
    /* --version must work on a Windows install that has not
       placed libLLVM.dll yet: report 0 (unknown) instead of
       dying; build paths still fatal with the diagnostic. */
    if(!backend_ensure_ok())return 0;
    unsigned major=0,minor=0,patch=0;
    LLVMGetVersion(&major,&minor,&patch);
    return (int)(major*10000+minor*100+patch);
}
/* Start the preload before main when argv[1] is a mode
   that will reach the backend, so the load overlaps the
   whole frontend. check/ast/tir/ir/cfg/--version/usage
   never preload. Constructor argv is a glibc/Darwin
   convention; on Windows the CRT globals serve the same
   purpose under MinGW. Other hosts load synchronously in
   backend_ensure (still lazy, just not overlapped), and
   the bridge's first IR append preloads as a second
   chance on every host. */
static int preload_mode(const char *mode){
    return mode&&(!strcmp(mode,"build")||!strcmp(mode,"obj")||
        !strcmp(mode,"lib")||!strcmp(mode,"asm"));
}
#if (defined(__linux__)&&defined(__GLIBC__))||defined(__APPLE__)
__attribute__((constructor))
static void backend_preload_ctor(int argc,char **argv){
    if(argc>=2&&preload_mode(argv[1]))nix_backend_preload();
}
#elif defined(_WIN32)&&defined(__GNUC__)
extern int __argc;
extern char **__argv;
__attribute__((constructor))
static void backend_preload_ctor(void){
    if(__argc>=2&&preload_mode(__argv[1]))nix_backend_preload();
}
#endif

static void runtime_policy(Ref ctx,Ref mod,int flags){
    if(flags&NX_ALLOCATOR){
        const char *names[]={"calloc","realloc","free"};
        for(unsigned i=0;i<3;i++){
            Ref fn=LLVMGetNamedFunction(mod,names[i]);
            if(!fn)continue;
            char hook[40];snprintf(hook,sizeof hook,"nix_rt_%s",names[i]);
            if(LLVMGetNamedFunction(mod,hook))fatal("allocator symbol conflict");
            LLVMSetValueName2(fn,hook,strlen(hook));
        }
    }
    if(flags&NX_RACE){
        /* --race (0.92): ThreadSanitizer instrumentation on
           emitted code. The tsan pass only instruments
           functions carrying sanitize_thread. */
        unsigned kind=LLVMGetEnumAttributeKindForName(
            "sanitize_thread",15);
        if(!kind)fatal("sanitize_thread attribute unavailable");
        for(Ref fn=LLVMGetFirstFunction(mod);fn;
            fn=LLVMGetNextFunction(fn)){
            if(LLVMIsDeclaration(fn))continue;
            LLVMAddAttributeAtIndex(fn,~0u,
                LLVMCreateEnumAttribute(ctx,kind,0));
        }
    }
    if(!(flags&NX_FREE))return;
    const char *hosted[]={"calloc","realloc","free","printf","puts","strlen","strcmp",
        "fopen","fread","fwrite","ferror","fclose","memcpy","memchr",NULL};
    for(int i=0;hosted[i];i++){
        Ref fn=LLVMGetNamedFunction(mod,hosted[i]);
        if(!fn)continue;
        if(LLVMGetFirstUse(fn)){
            fprintf(stderr,"freestanding code requires hosted symbol '%s'\n",hosted[i]);
            exit(1);
        }
        LLVMDeleteFunction(fn);
    }
    unsigned kind=LLVMGetEnumAttributeKindForName("noredzone",9);
    unsigned nounwind=LLVMGetEnumAttributeKindForName("nounwind",8);
    for(Ref fn=LLVMGetFirstFunction(mod);fn;fn=LLVMGetNextFunction(fn)){
        if(LLVMIsDeclaration(fn))continue;
        LLVMAddTargetDependentFunctionAttr(fn,"no-builtins","true");
        if(kind)LLVMAddAttributeAtIndex(fn,~0u,LLVMCreateEnumAttribute(ctx,kind,0));
        if(nounwind)LLVMAddAttributeAtIndex(fn,~0u,LLVMCreateEnumAttribute(ctx,nounwind,0));
    }
}
/* Dead-strip for hosted executables (0.113, reworked in the
   0.122 compile-time/size tranche): imported modules bring
   every method/function, and the panic backtrace symbol table
   (@nix.panic.symbols, one {function,name} entry per registered
   function) references all of them, so the previous order --
   default<O2> over the whole module, then internalize +
   globaldce -- optimised dead stdlib code and then kept it
   anyway because the table rooted it. A vector-only program
   carried all 51 registered Vector/Option functions (31 KiB
   binary, ~250 ms compile); importing string+hashmap carried
   301 functions (142 KiB, ~1.9 s) for a program using none of
   them.
   Fix, in order: (1) compute the live set reachable from the
   executable roots (main, allocator hooks, weak/linkonce/
   appending definitions such as the weak panic handler and
   llvm.used) without following the panic table's own edges;
   (2) compact the table to live entries, patching the
   runtime's baked-in loop bound (falling back to nulling
   dead entries, which the scan skips, if the bound cannot
   be identified exactly), so backtraces for live frames are
   unchanged and dead frames cannot occur; (3) internalize
   and globaldce; only then does the caller run default<O2>,
   over live code only. Library/object/freestanding/race and
   -O0 builds are untouched, so self-host object identity and
   exported-symbol behaviour there do not change. */
struct live_set { Ref *slots; size_t mask, used; };
static int live_contains(struct live_set *set,Ref value){
    size_t at=((uintptr_t)value>>4)&set->mask;
    while(set->slots[at]){
        if(set->slots[at]==value)return 1;
        at=(at+1)&set->mask;
    }
    return 0;
}
static void live_add(struct live_set *set,Ref value){
    if((set->used+1)*2>set->mask+1){
        size_t size=(set->mask+1)*2;
        Ref *slots=calloc(size,sizeof(Ref));
        if(!slots)fatal("out of memory");
        for(size_t i=0;i<=set->mask;i++){
            Ref old=set->slots[i];
            if(!old)continue;
            size_t at=((uintptr_t)old>>4)&(size-1);
            while(slots[at])at=(at+1)&(size-1);
            slots[at]=old;
        }
        free(set->slots);set->slots=slots;set->mask=size-1;
    }
    size_t at=((uintptr_t)value>>4)&set->mask;
    while(set->slots[at]){
        if(set->slots[at]==value)return;
        at=(at+1)&set->mask;
    }
    set->slots[at]=value;set->used++;
}
static int root_linkage(int linkage){
    /* LLVM C API linkage enum: external 0, internal 8,
       private 9 live only through uses (external is
       internalized below). Everything else (weak, linkonce,
       appending, dllimport/export, common) can be referenced
       from outside this module's use graph, so it roots
       conservatively. (7 is appending, a GC root: the old
       code internalized to 7, so globaldce kept everything
       and only linker --gc-sections dropped dead code.) */
    return linkage!=0&&linkage!=8&&linkage!=9;
}
static int root_name(const char *name){
    return name&&(!strcmp(name,"main")||
        !strncmp(name,"nix_rt_",7));
}
static void dead_strip(Ref mod,Ref tm,Ref opts){
    Ref panic_symbols=LLVMGetNamedGlobal(mod,"nix.panic.symbols");
    struct live_set live={NULL,1023,0};
    live.slots=calloc(1024,sizeof(Ref));
    if(!live.slots)fatal("out of memory");
    Ref *work=NULL;size_t work_used=0,work_cap=0;
#define PUSH(value) do{ \
        if(work_used==work_cap){ \
            work_cap=work_cap?work_cap*2:1024; \
            work=realloc(work,work_cap*sizeof(Ref)); \
            if(!work)fatal("out of memory"); \
        } \
        work[work_used++]=(value); \
    }while(0)
    for(Ref fn=LLVMGetFirstFunction(mod);fn;
            fn=LLVMGetNextFunction(fn)){
        if(LLVMIsDeclaration(fn))continue;
        if(root_name(LLVMGetValueName(fn))||
                root_linkage(LLVMGetLinkage(fn)))PUSH(fn);
    }
    for(Ref g=LLVMGetFirstGlobal(mod);g;g=LLVMGetNextGlobal(g)){
        if(root_name(LLVMGetValueName(g))||
                root_linkage(LLVMGetLinkage(g)))PUSH(g);
    }
    for(Ref a=LLVMGetFirstGlobalAlias(mod);a;
            a=LLVMGetNextGlobalAlias(a)){
        PUSH(a); /* operand 0 is the aliasee */
    }
    while(work_used){
        Ref value=work[--work_used];
        if(!value||live_contains(&live,value))continue;
        live_add(&live,value);
        int kind=LLVMGetValueKind(value);
        if(kind==5){ /* Function */
            if(LLVMIsDeclaration(value))continue;
            if(LLVMHasPersonalityFn(value))
                PUSH(LLVMGetPersonalityFn(value));
            for(Ref bb=LLVMGetFirstBasicBlock(value);bb;
                    bb=LLVMGetNextBasicBlock(bb)){
                for(Ref ins=LLVMGetFirstInstruction(bb);ins;
                        ins=LLVMGetNextInstruction(ins)){
                    int n=LLVMGetNumOperands(ins);
                    for(int i=0;i<n;i++)
                        PUSH(LLVMGetOperand(ins,(unsigned)i));
                }
            }
        }else if(kind==8){ /* GlobalVariable */
            if(value==panic_symbols)continue;
            Ref init=LLVMGetInitializer(value);
            if(init)PUSH(init);
        }else if(kind==6||kind==9||kind==10||kind==11||
                kind==12||kind==13||kind==24){
            /* Alias, BlockAddress, constant expr/aggregate,
               instruction: follow operands. Arguments, basic
               blocks, metadata and scalar constants are leaves;
               debug metadata naming a dead function does not
               keep it alive. */
            int n=LLVMGetNumOperands(value);
            for(int i=0;i<n;i++)
                PUSH(LLVMGetOperand(value,(unsigned)i));
        }
    }
#undef PUSH
    free(work);
    if(panic_symbols){
        Ref init=LLVMGetInitializer(panic_symbols);
        if(init&&LLVMGetValueKind(init)==11){ /* ConstantArray */
            int count=LLVMGetNumOperands(init);
            Ref *entries=malloc((size_t)(count?count:1)*sizeof(Ref));
            if(!entries)fatal("out of memory");
            Ref element=LLVMGetElementType(LLVMTypeOf(init));
            Ref null_entry=LLVMConstNull(element);
            int pruned=0,kept=0;
            for(int i=0;i<count;i++){
                Ref entry=LLVMGetOperand(init,(unsigned)i);
                Ref fn=LLVMGetNumOperands(entry)>0
                    ?LLVMGetOperand(entry,0):NULL;
                if(fn&&!live_contains(&live,fn)){
                    entries[i]=null_entry;pruned++;
                }else{entries[i]=entry;kept++;}
            }
            if(pruned){
                /* Compact rather than null when the runtime's
                   baked-in loop bound can be patched exactly:
                   the single icmp against the old count in
                   nix.panic's symloop block (bootstrap/
                   runtime.nx). Null entries would still cost
                   16 bytes each in .data.rel.ro (4.8 KiB for a
                   string+hashmap import). Any ambiguity falls
                   back to nulling, which the scan skips. */
                Ref bound=NULL;int bounds=0;
                Ref panic=LLVMGetNamedFunction(mod,"nix.panic");
                if(panic&&!LLVMIsDeclaration(panic)){
                    for(Ref bb=LLVMGetFirstBasicBlock(panic);bb;
                            bb=LLVMGetNextBasicBlock(bb)){
                        const char *name=LLVMGetBasicBlockName(bb);
                        if(!name||strcmp(name,"symloop"))continue;
                        for(Ref ins=LLVMGetFirstInstruction(bb);
                                ins;ins=LLVMGetNextInstruction(ins)){
                            if(LLVMGetNumOperands(ins)!=2)continue;
                            Ref rhs=LLVMGetOperand(ins,1);
                            if(LLVMGetValueKind(rhs)==18&&
                                LLVMConstIntGetZExtValue(rhs)==
                                    (unsigned long long)count){
                                bound=ins;bounds++;
                            }
                        }
                    }
                }
                if(bounds==1&&kept>0){
                    int at=0;
                    for(int i=0;i<count;i++)
                        if(entries[i]!=null_entry)
                            entries[at++]=entries[i];
                    LLVMSetInitializer(panic_symbols,
                        LLVMConstArray(element,entries,
                            (unsigned)kept));
                    Ref rhs=LLVMGetOperand(bound,1);
                    LLVMSetOperand(bound,1,
                        LLVMConstInt(LLVMTypeOf(rhs),
                            (unsigned long long)kept,0));
                }else{
                    LLVMSetInitializer(panic_symbols,
                        LLVMConstArray(element,entries,
                            (unsigned)count));
                }
            }
            free(entries);
        }
    }
    free(live.slots);
    for(Ref fn=LLVMGetFirstFunction(mod);fn;
            fn=LLVMGetNextFunction(fn)){
        if(LLVMIsDeclaration(fn))continue;
        if(root_name(LLVMGetValueName(fn)))continue;
        if(LLVMGetLinkage(fn)==0)LLVMSetLinkage(fn,8); /* internal */
    }
    for(Ref g=LLVMGetFirstGlobal(mod);g;g=LLVMGetNextGlobal(g)){
        if(!LLVMGetInitializer(g))continue;
        const char *name=LLVMGetValueName(g);
        if(name&&!strncmp(name,"llvm.",5))continue;
        if(LLVMGetLinkage(g)==0)LLVMSetLinkage(g,8);
    }
    Ref de=LLVMRunPasses(mod,"globaldce",tm,opts);
    if(de)fatal(LLVMGetErrorMessage(de));
}
void generate(const char *ir,const char *triple,char *file,int mode,int opt,int flags,const char *cpu){
    backend_ensure();
    /* Register only the target family being emitted
       (unknown triples register all, as before). The
       other families' Target/TargetMC/AsmPrinter/
       AsmParser registration is dead work on every
       compile; AsmParser stays for the chosen family
       because inline asm lowering can need it. */
    /* Item 22 batch workers call generate() concurrently;
       target registration is global LLVM state, so serialise
       it (contexts/modules below are per-call). */
    load_lock_acquire();
    if(!strncmp(triple,"x86_64",6)){INIT(X86);}
    else if(!strncmp(triple,"aarch64",7)||
            !strncmp(triple,"arm64",5)){INIT(AArch64);}
    else if(!strncmp(triple,"arm",3)){INIT(ARM);}
    else if(!strncmp(triple,"riscv64",7)){INIT(RISCV);}
    else if(!strncmp(triple,"wasm32",6)){INIT(WebAssembly);}
    else{INIT(X86);INIT(AArch64);INIT(ARM);INIT(RISCV);INIT(WebAssembly);}
    load_lock_release();
    Ref ctx=LLVMContextCreate(),mod,target;
    char *err=NULL;
    /* Each caller retains its NUL-terminated IR until generate returns.
       The parser consumes the wrapper, not the borrowed storage. */
    Ref input=LLVMCreateMemoryBufferWithMemoryRange(ir,strlen(ir),"Nox",1);
    if(LLVMParseIRInContext(ctx,input,&mod,&err)) fatal(err);
    if(flags)runtime_policy(ctx,mod,flags);
    if(LLVMVerifyModule(mod,2,&err)) fatal(err);
    if(err) LLVMDisposeMessage(err);
    err=NULL;
    if(LLVMGetTargetFromTriple(triple,&target,&err)) fatal(err);
    /* Opt-in target CPU (0.86, --cpu): default stays generic for
       portability; named x86-64 levels only, validated here so
       both drivers share the rule. */
    if(cpu&&*cpu){
        int x86=strstr(triple,"x86_64")!=NULL;
        int ok=!strcmp(cpu,"generic")||(x86&&(!strcmp(cpu,"x86-64")||
            !strcmp(cpu,"x86-64-v2")||!strcmp(cpu,"x86-64-v3")||
            !strcmp(cpu,"x86-64-v4")));
        if(!ok){fprintf(stderr,"unsupported --cpu '%s' for %s\n",cpu,triple);exit(2);}
    }else cpu=strstr(triple,"riscv64")?"generic-rv64":"generic";
    /* riscv64-linux-gnu is lp64d: without F/D features LLVM emits
       soft-float calls and a soft-float ELF flag, which cannot link
       against the target C ABI. Match clang's rv64imafdc baseline. */
    const char *features=strstr(triple,"riscv64")?"+m,+a,+f,+d,+c":"";
    Ref tm=LLVMCreateTargetMachine(target,triple,cpu,features,opt,2,0);
    if(!tm) fatal("target machine unavailable");
    Ref layout=LLVMCreateTargetDataLayout(tm);
    LLVMSetTarget(mod,triple); LLVMSetModuleDataLayout(mod,layout);
    if(mode==-2&&LLVMPrintModuleToFile(mod,file,&err))fatal(err);
    if(mode>=0){
        Ref opts=LLVMCreatePassBuilderOptions();
        if(flags&NX_RACE){
            Ref te=LLVMRunPasses(mod,"module(tsan)",tm,opts);
            if(te) fatal(LLVMGetErrorMessage(te));
        }
        /* Dead-strip before optimisation (see dead_strip):
           O2 then runs over live code only, which is both the
           compile-time and the binary-size win for programs
           importing std modules. */
        if((flags&NX_EXE)&&!(flags&NX_FREE)&&!(flags&NX_RACE)&&opt)
            dead_strip(mod,tm,opts);
        Ref e=LLVMRunPasses(mod,opt?"default<O2>":"default<O0>",tm,opts);
        if(e) fatal(LLVMGetErrorMessage(e));
        LLVMDisposePassBuilderOptions(opts);
        /* Function sections (0.113, ELF only): one .text.<name>
           section per defined function so the linker's
           --gc-sections can drop unreferenced stdlib functions
           from imported modules (lazy linking). The LLVM C API
           has no FunctionSections target option in 19.1, so set
           sections directly after optimisation. Mach-O/COFF
           section naming differs; those targets keep the
           single .text layout.
           Executables use .text.nixgen.<name> instead (formal
           campaign B2): every defined function in the module
           is compiler-generated, and the bridge's linker
           script groups .text.nixgen.* into one .nixgen
           output section when the async seam is linked, so
           preemption can find the generated-code range from
           the section headers of a stripped -O2 binary (the
           old mini_* symtab scan found nothing there:
           internalization/inlining removes those names and
           -s removes the symtab). The prefix costs nothing
           in the final binary (input section names do not
           survive the merge); object/library builds keep
           the plain names. nix.panic stays outside .nixgen:
           a panicking task must never be switched away
           from mid-report. nix.panic.end stays inside: it
           is the last generated section, so it remains the
           backtrace sentinel after all generated frames
           (seam/libc frames after .nixgen print unknown). */
        if(strstr(triple,"linux")||strstr(triple,"elf")||
           strstr(triple,"freebsd")||strstr(triple,"netbsd")||
           strstr(triple,"openbsd")){
            for(Ref fn=LLVMGetFirstFunction(mod);fn;
                fn=LLVMGetNextFunction(fn)){
                if(LLVMIsDeclaration(fn))continue;
                const char *name=LLVMGetValueName(fn);
                if(!name||!*name)continue;
                char section[512];
                size_t at=0;
                const char *prefix=
                    (flags&NX_EXE)&&strcmp(name,"nix.panic")
                    ?".text.nixgen.":".text.";
                while(prefix[at]&&at<sizeof(section)-1){
                    section[at]=prefix[at];at++;
                }
                for(size_t i=0;name[i]&&at<sizeof(section)-1;i++){
                    char c=name[i];
                    int ok=(c>='A'&&c<='Z')||(c>='a'&&c<='z')||
                        (c>='0'&&c<='9')||c=='_'||c=='.'||
                        c=='$'||c=='-';
                    section[at++]=ok?c:'_';
                }
                section[at]=0;
                LLVMSetSection(fn,section);
            }
        }
        if(LLVMTargetMachineEmitToFile(tm,mod,file,mode,&err)) fatal(err);
    }
    LLVMDisposeTargetData(layout); LLVMDisposeTargetMachine(tm);
    LLVMDisposeModule(mod); LLVMContextDispose(ctx);
}

/* Item 22 def-level incremental codegen: compile many small IR
   units (one define or one globals bucket each) in one process
   so libLLVM loads once. Manifest lines: input.ll<TAB>output.o.
   Each unit is an ordinary generate() at -O2 with no exe flags:
   reachability/dead-strip is the caller's job (unit selection +
   linker --gc-sections), exactly as obj mode leaves it. */
static char *read_whole(const char *path){
    FILE *f=fopen(path,"rb");
    if(!f)return NULL;
    size_t cap=1u<<16,n=0;
    char *data=malloc(cap+1);
    if(!data){fclose(f);return NULL;}
    for(;;){
        if(n==cap){
            if(cap>SIZE_MAX/2){free(data);fclose(f);return NULL;}
            char *p=realloc(data,cap*2+1);
            if(!p){free(data);fclose(f);return NULL;}
            data=p;cap*=2;
        }
        size_t got=fread(data+n,1,cap-n,f);
        n+=got;
        if(got==0)break;
    }
    int bad=ferror(f)||memchr(data,0,n);
    fclose(f);
    if(bad){free(data);return NULL;}
    data[n]=0;
    return data;
}
struct batch_job { char *input; char *output; };
static struct batch_job *batch_jobs;
static int batch_count, batch_next, batch_rc;
#ifndef _WIN32
static pthread_mutex_t batch_lock = PTHREAD_MUTEX_INITIALIZER;
static void *batch_worker(void *unused){
    (void)unused;
    for(;;){
        pthread_mutex_lock(&batch_lock);
        int at = batch_next++;
        pthread_mutex_unlock(&batch_lock);
        if(at >= batch_count) return NULL;
        char *ir = read_whole(batch_jobs[at].input);
        if(!ir){ perror(batch_jobs[at].input);
                 pthread_mutex_lock(&batch_lock);
                 batch_rc = 1;
                 pthread_mutex_unlock(&batch_lock);
                 continue; }
        generate(ir,"x86_64-unknown-linux-gnu",
                 batch_jobs[at].output,1,2,0,NULL);
        free(ir);
    }
}
#endif
int generate_batch(const char *manifest){
    char *text=read_whole(manifest);
    if(!text){perror(manifest);return 1;}
    nix_backend_preload();
    int cap=64;
    batch_jobs=malloc((size_t)cap*sizeof(*batch_jobs));
    if(!batch_jobs){free(text);return 1;}
    batch_count=0; batch_next=0; batch_rc=0;
    char *cursor=text;
    while(*cursor){
        char *line=cursor;
        char *nl=strchr(cursor,'\n');
        if(nl){*nl=0;cursor=nl+1;}else cursor+=strlen(cursor);
        if(!*line)continue;
        char *tab=strchr(line,'\t');
        if(!tab){fprintf(stderr,"ir-object: bad batch line\n");
                 free(batch_jobs);free(text);return 1;}
        *tab=0;
        if(batch_count==cap){
            cap*=2;
            struct batch_job *grown=realloc(
                batch_jobs,(size_t)cap*sizeof(*batch_jobs));
            if(!grown){free(batch_jobs);free(text);return 1;}
            batch_jobs=grown;
        }
        batch_jobs[batch_count].input=line;
        batch_jobs[batch_count].output=tab+1;
        batch_count++;
    }
#ifndef _WIN32
    /* Units are independent; LLVM contexts are per-generate.
       Parallel O2 is what keeps a cold defcache build from
       regressing against whole-program O2. */
    long cores=sysconf(_SC_NPROCESSORS_ONLN);
    int workers=batch_count<4?batch_count:4;
    if(cores>0&&cores<workers)workers=(int)cores;
    const char *env=getenv("NIX_DEF_JOBS");
    if(env&&*env){int want=atoi(env);
                  if(want>=1&&want<=16)workers=want;}
    if(workers>batch_count)workers=batch_count;
    pthread_t threads[16];
    int spawned=0;
    for(int i=0;i<workers;i++){
        if(pthread_create(&threads[i],NULL,batch_worker,NULL))
            break;
        spawned++;
    }
    if(!spawned) batch_worker(NULL);
    for(int i=0;i<spawned;i++) pthread_join(threads[i],NULL);
#else
    for(int i=0;i<batch_count&&!batch_rc;i++){
        char *ir=read_whole(batch_jobs[i].input);
        if(!ir){perror(batch_jobs[i].input);batch_rc=1;break;}
        generate(ir,"x86_64-unknown-linux-gnu",
                 batch_jobs[i].output,1,2,0,NULL);
        free(ir);
    }
#endif
    free(batch_jobs); batch_jobs=NULL;
    free(text);
    return batch_rc;
}
