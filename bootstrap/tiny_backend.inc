// SPDX-License-Identifier: MIT
// Included once by bootstrap/bridge.c (1,200-line cap split,
// like std/nx_host/common.inc). Not a standalone TU: it uses
// bridge.c's includes and NIX_LLVM_SONAME. Item 19 embedded
// workstream A tiny-target backend registration + checks.
/* Item 19 embedded (workstream A): avr/msp430/cortex-m. The
   backend (src/backend.c, outside this workstream's scope)
   registers only X86/AArch64/ARM/RISCV/WebAssembly when it
   dlopens libLLVM; cortex-m (thumbv7em) is covered by its
   unknown-triple branch, but AVR/MSP430 -- present in every
   supported libLLVM 19.1/17/20.1, see
   evidence/item19-A-backend.md -- are never registered.
   Register them here from the same library the backend will
   load ($NIX_LLVM_LIB, build-time soname, same fallbacks, in
   its order; dlopen of a loaded soname returns its handle).
   A directly-linked libLLVM is covered by RTLD_DEFAULT.
   Proper support belongs in src/backend.c (X-macro + triple
   dispatch + tiny --cpu names); this is the bootstrap-scoped
   equivalent and changes no existing target. */
static int tiny_triple(const char *triple){
    return !strncmp(triple,"avr-",4)||!strncmp(triple,"msp430-",7)||
        !strncmp(triple,"thumbv7em-",10);
}
static void *tiny_lookup(void *handle,const char *name){
#ifdef _WIN32
    FARPROC proc=GetProcAddress((HMODULE)handle,name);void *sym=NULL;
    if(proc)memcpy(&sym,&proc,sizeof sym);return sym;
#else
    return dlsym(handle,name);
#endif
}
static int tiny_register(void *handle,const char *arch,const char *where){
    static const char *const suffix[]={"TargetInfo","Target","TargetMC",
        "AsmPrinter","AsmParser",NULL};
    typedef void (*init_fn)(void);init_fn fns[5];
    for(int i=0;suffix[i];i++){
        char name[64];snprintf(name,sizeof name,"LLVMInitialize%s%s",arch,suffix[i]);
        void *sym=tiny_lookup(handle,name);
        if(!sym){fprintf(stderr,"libLLVM at %s lacks %s; the %s backend is not "
            "built into this libLLVM; set NIX_LLVM_LIB to a libLLVM with the "
            "%s backend (19.1, 17 or 20.1)\n",where,name,arch,arch);return 1;}
        memcpy(&fns[i],&sym,sizeof fns[i]);
    }
    for(int i=0;i<5;i++)fns[i]();
    return 0;
}
static int tiny_backend_init(const char *triple){
    const char *arch=NULL;
    if(!strncmp(triple,"avr-",4))arch="AVR";
    else if(!strncmp(triple,"msp430-",7))arch="MSP430";
    else return 0; /* cortex-m: ARM already registered */
#ifndef _WIN32
    dlerror();
    if(dlsym(RTLD_DEFAULT,"LLVMGetVersion"))
        return tiny_register(RTLD_DEFAULT,arch,"the linked libLLVM");
#endif
    const char *env=getenv("NIX_LLVM_LIB");const char *candidates[8];int count=0;
    if(env&&*env){candidates[count++]=env;}else{
#ifdef NIX_LLVM_SONAME
        if(*NIX_LLVM_SONAME)candidates[count++]=NIX_LLVM_SONAME;
#endif
#if defined(_WIN32)
        static const char *const fallback[]={"libLLVM.dll","LLVM.dll",
            "libLLVM-19.dll","libLLVM-17.dll",NULL};
#elif defined(__APPLE__)
        static const char *const fallback[]={"libLLVM.dylib","libLLVM-19.dylib",
            "libLLVM-17.dylib",NULL};
#else
        static const char *const fallback[]={"libLLVM.so.19.1","libLLVM-17.so.1",
            "libLLVM.so.20.1","libLLVM.so",NULL};
#endif
        for(int i=0;fallback[i];i++)candidates[count++]=fallback[i];
    }
    for(int i=0;i<count;i++){
        int duplicate=0;
        for(int j=0;j<i;j++)if(!strcmp(candidates[j],candidates[i]))duplicate=1;
        if(duplicate)continue;
#ifdef _WIN32
        void *handle=(void*)LoadLibraryA(candidates[i]);
#else
        dlerror();void *handle=dlopen(candidates[i],RTLD_NOW|RTLD_LOCAL);
#endif
        if(handle)return tiny_register(handle,arch,candidates[i]);
    }
    fprintf(stderr,"could not load libLLVM to register the %s backend; "
        "set NIX_LLVM_LIB=/path/to/libLLVM.so.19.1\n",arch);
    return 1;
}
/* bridge_finish gate for tiny triples: objects only (no
   startup/linker script/libc in this workstream, so an
   executable link would be a fake), no TSan, fixed CPU
   profile; then register AVR/MSP430. 0 = proceed. */
static int tiny_finish_check(const char *triple,int kind,
                             const char *cpu,int race){
    if(!tiny_triple(triple))return 0;
    if(kind==2){fprintf(stderr,"build (executable link) is not supported "
        "for %s; use obj/asm/lib with --freestanding and link with your "
        "board startup code and linker script\n",triple);return 1;}
    if(race){fprintf(stderr,"--race is not available for %s (no TSan "
        "runtime)\n",triple);return 1;}
    if(cpu&&*cpu&&strcmp(cpu,"generic")){fprintf(stderr,"--cpu is not "
        "supported for %s (fixed profile: avr generic, msp430 generic, "
        "cortex-m4 via target-cpu attribute)\n",triple);return 1;}
    return tiny_backend_init(triple);
}
