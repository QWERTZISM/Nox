// SPDX-License-Identifier: MIT
// Bundled Win32 declarations (0.88): original, written from the
// documented Win32 API and ABI. Not a Microsoft or mingw-w64
// header. Only the surface the Nox seams and typical console
// programs use; extend as needed.
#ifndef _NIX_WINDOWS_H
#define _NIX_WINDOWS_H
#include "_nix_libc.h"
#include <stddef.h>
#include <stdint.h>
#define WINAPI __stdcall
#define CALLBACK __stdcall
#define APIENTRY WINAPI
#define WINAPIV __cdecl
typedef void *HANDLE;
typedef void *HMODULE;
typedef void *HINSTANCE;
typedef void *HWND;
typedef int BOOL;
typedef unsigned char BYTE;
typedef unsigned short WORD;
typedef unsigned int DWORD;
typedef unsigned int UINT;
typedef int INT;
typedef long LONG;
typedef unsigned long ULONG;
typedef long long LONGLONG;
typedef unsigned long long ULONGLONG;
typedef long long LONG_PTR;
typedef unsigned long long ULONG_PTR;
typedef long long INT_PTR;
typedef unsigned long long UINT_PTR;
typedef ULONG_PTR DWORD_PTR;
typedef ULONG_PTR SIZE_T;
typedef LONG_PTR SSIZE_T;
typedef char CHAR;
typedef wchar_t WCHAR;
typedef char *LPSTR;
typedef const char *LPCSTR;
typedef wchar_t *LPWSTR;
typedef const wchar_t *LPCWSTR;
typedef void *LPVOID;
typedef const void *LPCVOID;
typedef BYTE *LPBYTE;
typedef DWORD *LPDWORD;
typedef WORD *LPWORD;
typedef int *LPINT;
typedef BOOL *LPBOOL;
typedef HANDLE *LPHANDLE;
typedef unsigned char *PUCHAR;
typedef void *PVOID;
#ifndef TRUE
#define TRUE 1
#define FALSE 0
#endif
#define MAX_PATH 260
#define INFINITE 0xFFFFFFFF
#define WAIT_OBJECT_0 0
#define WAIT_ABANDONED 0x80
#define WAIT_TIMEOUT 258
#define WAIT_FAILED 0xFFFFFFFF
#define INVALID_HANDLE_VALUE ((HANDLE)-1)
#define INVALID_FILE_ATTRIBUTES ((DWORD)-1)
#define STD_INPUT_HANDLE ((DWORD)-10)
#define STD_OUTPUT_HANDLE ((DWORD)-11)
#define STD_ERROR_HANDLE ((DWORD)-12)
#define GENERIC_READ 0x80000000
#define GENERIC_WRITE 0x40000000
#define GENERIC_EXECUTE 0x20000000
#define GENERIC_ALL 0x10000000
#define FILE_SHARE_READ 0x00000001
#define FILE_SHARE_WRITE 0x00000002
#define FILE_SHARE_DELETE 0x00000004
#define CREATE_NEW 1
#define CREATE_ALWAYS 2
#define OPEN_EXISTING 3
#define OPEN_ALWAYS 4
#define TRUNCATE_EXISTING 5
#define FILE_ATTRIBUTE_READONLY 0x00000001
#define FILE_ATTRIBUTE_HIDDEN 0x00000002
#define FILE_ATTRIBUTE_SYSTEM 0x00000004
#define FILE_ATTRIBUTE_DIRECTORY 0x00000010
#define FILE_ATTRIBUTE_ARCHIVE 0x00000020
#define FILE_ATTRIBUTE_NORMAL 0x00000080
#define FILE_ATTRIBUTE_TEMPORARY 0x00000100
#define FILE_ATTRIBUTE_REPARSE_POINT 0x00000400
#define FILE_FLAG_WRITE_THROUGH 0x80000000
#define FILE_FLAG_OVERLAPPED 0x40000000
#define FILE_FLAG_NO_BUFFERING 0x20000000
#define FILE_FLAG_RANDOM_ACCESS 0x10000000
#define FILE_FLAG_SEQUENTIAL_SCAN 0x08000000
#define FILE_FLAG_DELETE_ON_CLOSE 0x04000000
#define FILE_FLAG_BACKUP_SEMANTICS 0x02000000
#define FILE_FLAG_POSIX_SEMANTICS 0x01000000
#define FILE_FLAG_OPEN_REPARSE_POINT 0x00200000
#define FILE_FLAG_OPEN_NO_RECALL 0x00100000
#define FILE_BEGIN 0
#define FILE_CURRENT 1
#define FILE_END 2
#define FILE_WRITE_ATTRIBUTES 0x0100
#define FILE_READ_ATTRIBUTES 0x0080
#define FILE_NAME_NORMALIZED 0x0
#define FILE_NAME_OPENED 0x8
#define HANDLE_FLAG_INHERIT 0x00000001
#define HANDLE_FLAG_PROTECT_FROM_CLOSE 0x00000002
#define SYMBOLIC_LINK_FLAG_DIRECTORY 0x1
#define SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE 0x2
#define STARTF_USESHOWWINDOW 0x00000001
#define STARTF_USESIZE 0x00000002
#define STARTF_USEPOSITION 0x00000004
#define STARTF_USECOUNTCHARS 0x00000008
#define STARTF_USEFILLATTRIBUTE 0x00000010
#define STARTF_USESTDHANDLES 0x00000100
#define CP_UTF8 65001
#define CP_ACP 0
#define TIME_ZONE_ID_UNKNOWN 0
#define TIME_ZONE_ID_STANDARD 1
#define TIME_ZONE_ID_DAYLIGHT 2
#define TIME_ZONE_ID_INVALID ((DWORD)-1)
#define ERROR_FILE_EXISTS 80
#define ERROR_SUCCESS 0
#define ERROR_FILE_NOT_FOUND 2
#define ERROR_PATH_NOT_FOUND 3
#define ERROR_TOO_MANY_OPEN_FILES 4
#define ERROR_ACCESS_DENIED 5
#define ERROR_INVALID_HANDLE 6
#define ERROR_NOT_ENOUGH_MEMORY 8
#define ERROR_OUTOFMEMORY 14
#define ERROR_INVALID_PARAMETER 87
#define ERROR_BROKEN_PIPE 109
#define ERROR_ALREADY_EXISTS 183
#define ERROR_FILENAME_EXCED_RANGE 206
#define ERROR_DIRECTORY 267
#define ERROR_PRIVILEGE_NOT_HELD 1314
#define ERROR_DISK_FULL 112
#define ERROR_HANDLE_DISK_FULL 39
#define ERROR_DIR_NOT_EMPTY 145
#define ERROR_INVALID_NAME 123
#define ERROR_TIMEOUT 1460
#define ERROR_TOO_MANY_POSTS 298
typedef union _LARGE_INTEGER {
    struct { DWORD LowPart; LONG HighPart; };
    LONGLONG QuadPart;
} LARGE_INTEGER;
typedef union _ULARGE_INTEGER {
    struct { DWORD LowPart; DWORD HighPart; };
    ULONGLONG QuadPart;
} ULARGE_INTEGER;
typedef struct _FILETIME {
    DWORD dwLowDateTime;
    DWORD dwHighDateTime;
} FILETIME;
/* item28-B: fd chmod seam (win_threads_fs.inc) */
typedef struct _FILE_BASIC_INFO {
    LARGE_INTEGER CreationTime;
    LARGE_INTEGER LastAccessTime;
    LARGE_INTEGER LastWriteTime;
    LARGE_INTEGER ChangeTime;
    DWORD FileAttributes;
} FILE_BASIC_INFO;
typedef enum _FILE_INFO_BY_HANDLE_CLASS {
    FileBasicInfo = 0
} FILE_INFO_BY_HANDLE_CLASS;
typedef struct _SYSTEMTIME {
    WORD wYear, wMonth, wDayOfWeek, wDay;
    WORD wHour, wMinute, wSecond, wMilliseconds;
} SYSTEMTIME;
typedef struct _TIME_ZONE_INFORMATION {
    LONG Bias;
    WCHAR StandardName[32];
    SYSTEMTIME StandardDate;
    LONG StandardBias;
    WCHAR DaylightName[32];
    SYSTEMTIME DaylightDate;
    LONG DaylightBias;
} TIME_ZONE_INFORMATION;
typedef struct _SYSTEM_INFO {
    union {
        DWORD dwOemId;
        struct {
            WORD wProcessorArchitecture;
            WORD wReserved;
        };
    };
    DWORD dwPageSize;
    LPVOID lpMinimumApplicationAddress;
    LPVOID lpMaximumApplicationAddress;
    DWORD_PTR dwActiveProcessorMask;
    DWORD dwNumberOfProcessors;
    DWORD dwProcessorType;
    DWORD dwAllocationGranularity;
    WORD wProcessorLevel;
    WORD wProcessorRevision;
} SYSTEM_INFO;
typedef struct _SECURITY_ATTRIBUTES {
    DWORD nLength;
    LPVOID lpSecurityDescriptor;
    BOOL bInheritHandle;
} SECURITY_ATTRIBUTES;
typedef struct _OVERLAPPED {
    ULONG_PTR Internal;
    ULONG_PTR InternalHigh;
    union {
        struct { DWORD Offset; DWORD OffsetHigh; };
        LPVOID Pointer;
    };
    HANDLE hEvent;
} OVERLAPPED;
typedef struct _WIN32_FIND_DATAA {
    DWORD dwFileAttributes;
    FILETIME ftCreationTime;
    FILETIME ftLastAccessTime;
    FILETIME ftLastWriteTime;
    DWORD nFileSizeHigh;
    DWORD nFileSizeLow;
    DWORD dwReserved0;
    DWORD dwReserved1;
    CHAR cFileName[MAX_PATH];
    CHAR cAlternateFileName[14];
    DWORD dwFileType;
    DWORD dwCreatorType;
    WORD wFinderFlags;
} WIN32_FIND_DATAA;
typedef struct _STARTUPINFOA {
    DWORD cb;
    LPSTR lpReserved;
    LPSTR lpDesktop;
    LPSTR lpTitle;
    DWORD dwX, dwY, dwXSize, dwYSize;
    DWORD dwXCountChars, dwYCountChars;
    DWORD dwFillAttribute;
    DWORD dwFlags;
    WORD wShowWindow;
    WORD cbReserved2;
    LPBYTE lpReserved2;
    HANDLE hStdInput;
    HANDLE hStdOutput;
    HANDLE hStdError;
} STARTUPINFOA;
typedef struct _PROCESS_INFORMATION {
    HANDLE hProcess;
    HANDLE hThread;
    DWORD dwProcessId;
    DWORD dwThreadId;
} PROCESS_INFORMATION;
typedef struct _CRITICAL_SECTION {
    void *DebugInfo;
    LONG LockCount;
    LONG RecursionCount;
    HANDLE OwningThread;
    HANDLE LockSemaphore;
    ULONG_PTR SpinCount;
} CRITICAL_SECTION;
typedef struct _CONDITION_VARIABLE { PVOID Ptr; } CONDITION_VARIABLE;
typedef struct _SRWLOCK { PVOID Ptr; } SRWLOCK;
#define SRWLOCK_INIT { 0 }
typedef struct _INIT_ONCE { PVOID Ptr; } INIT_ONCE;
typedef INIT_ONCE *PINIT_ONCE;
#define INIT_ONCE_STATIC_INIT { 0 }
typedef BOOL (WINAPI *PINIT_ONCE_FN)(PINIT_ONCE, PVOID, PVOID *);
typedef DWORD (WINAPI *LPTHREAD_START_ROUTINE)(LPVOID);
typedef intptr_t (WINAPI *FARPROC)(void);
DWORD WINAPI GetLastError(void);
void WINAPI SetLastError(DWORD);
HANDLE WINAPI GetStdHandle(DWORD);
BOOL WINAPI CloseHandle(HANDLE);
BOOL WINAPI ReadFile(HANDLE, LPVOID, DWORD, LPDWORD, OVERLAPPED *);
BOOL WINAPI WriteFile(HANDLE, LPCVOID, DWORD, LPDWORD, OVERLAPPED *);
HANDLE WINAPI CreateFileA(LPCSTR, DWORD, DWORD, SECURITY_ATTRIBUTES *,
                          DWORD, DWORD, HANDLE);
BOOL WINAPI DeleteFileA(LPCSTR);
BOOL WINAPI MoveFileA(LPCSTR, LPCSTR);
BOOL WINAPI MoveFileExA(LPCSTR, LPCSTR, DWORD);
#define MOVEFILE_REPLACE_EXISTING 0x1
#define MOVEFILE_COPY_ALLOWED 0x2
DWORD WINAPI GetFileAttributesA(LPCSTR);
BOOL WINAPI SetFileAttributesA(LPCSTR, DWORD);
BOOL WINAPI CreateDirectoryA(LPCSTR, SECURITY_ATTRIBUTES *);
BOOL WINAPI RemoveDirectoryA(LPCSTR);
HANDLE WINAPI FindFirstFileA(LPCSTR, WIN32_FIND_DATAA *);
BOOL WINAPI FindNextFileA(HANDLE, WIN32_FIND_DATAA *);
BOOL WINAPI FindClose(HANDLE);
DWORD WINAPI GetFullPathNameA(LPCSTR, DWORD, LPSTR, LPSTR *);
DWORD WINAPI GetFinalPathNameByHandleA(HANDLE, LPSTR, DWORD, DWORD);
DWORD WINAPI GetModuleFileNameA(HMODULE, LPSTR, DWORD);
DWORD WINAPI GetCurrentDirectoryA(DWORD, LPSTR);
BOOL WINAPI SetCurrentDirectoryA(LPCSTR);
BOOL WINAPI SetEndOfFile(HANDLE);
BOOL WINAPI SetFilePointerEx(HANDLE, LARGE_INTEGER, LARGE_INTEGER *, DWORD);
DWORD WINAPI SetFilePointer(HANDLE, LONG, LONG *, DWORD);
BOOL WINAPI SetFileTime(HANDLE, const FILETIME *, const FILETIME *,
                        const FILETIME *);
BOOL WINAPI GetFileTime(HANDLE, FILETIME *, FILETIME *, FILETIME *);
BOOL WINAPI GetFileSizeEx(HANDLE, LARGE_INTEGER *);
BOOL WINAPI FlushFileBuffers(HANDLE);
DWORD WINAPI GetFileType(HANDLE);
#define FILE_TYPE_DISK 0x0001
HANDLE WINAPI CreateFileMappingA(HANDLE,
    SECURITY_ATTRIBUTES *, DWORD, DWORD, DWORD, LPCSTR);
LPVOID WINAPI MapViewOfFile(HANDLE, DWORD, DWORD, DWORD,
                            SIZE_T);
BOOL WINAPI UnmapViewOfFile(LPCVOID);
BOOL WINAPI FlushViewOfFile(LPCVOID, SIZE_T);
#define FILE_MAP_WRITE 0x0002
#define FILE_MAP_READ 0x0004
BOOL WINAPI DeviceIoControl(HANDLE, DWORD, LPVOID, DWORD, LPVOID, DWORD,
                            LPDWORD, OVERLAPPED *);
BOOL WINAPI SetHandleInformation(HANDLE, DWORD, DWORD);
BOOL WINAPI GetHandleInformation(HANDLE, LPDWORD);
BOOL WINAPI CreateSymbolicLinkA(LPCSTR, LPCSTR, DWORD);
BOOL WINAPI GetFileInformationByHandleEx(HANDLE,
    FILE_INFO_BY_HANDLE_CLASS, LPVOID, DWORD);
BOOL WINAPI SetFileInformationByHandle(HANDLE,
    FILE_INFO_BY_HANDLE_CLASS, LPVOID, DWORD);
BOOL WINAPI GetDiskFreeSpaceExA(LPCSTR, ULARGE_INTEGER *, ULARGE_INTEGER *,
                                ULARGE_INTEGER *);
HANDLE WINAPI CreateThread(SECURITY_ATTRIBUTES *, SIZE_T,
                           LPTHREAD_START_ROUTINE, LPVOID, DWORD, LPDWORD);
DWORD WINAPI WaitForSingleObject(HANDLE, DWORD);
DWORD WINAPI WaitForMultipleObjects(DWORD, const HANDLE *, BOOL, DWORD);
BOOL WINAPI GetExitCodeProcess(HANDLE, LPDWORD);
BOOL WINAPI GetExitCodeThread(HANDLE, LPDWORD);
BOOL WINAPI CreateProcessA(LPCSTR, LPSTR, SECURITY_ATTRIBUTES *,
                           SECURITY_ATTRIBUTES *, BOOL, DWORD, LPVOID,
                           LPCSTR, STARTUPINFOA *, PROCESS_INFORMATION *);
BOOL WINAPI TerminateProcess(HANDLE, UINT);
void WINAPI ExitProcess(UINT);
DWORD WINAPI GetCurrentProcessId(void);
DWORD WINAPI GetCurrentThreadId(void);
HANDLE WINAPI GetCurrentProcess(void);
HANDLE WINAPI GetCurrentThread(void);
HANDLE WINAPI CreateEventA(SECURITY_ATTRIBUTES *, BOOL, BOOL, LPCSTR);
BOOL WINAPI SetEvent(HANDLE);
BOOL WINAPI ResetEvent(HANDLE);
HANDLE WINAPI CreateSemaphoreA(SECURITY_ATTRIBUTES *, LONG, LONG, LPCSTR);
BOOL WINAPI ReleaseSemaphore(HANDLE, LONG, LONG *);
HANDLE WINAPI CreateMutexA(SECURITY_ATTRIBUTES *, BOOL, LPCSTR);
BOOL WINAPI ReleaseMutex(HANDLE);
void WINAPI Sleep(DWORD);
BOOL WINAPI SwitchToThread(void);
LONG WINAPI InterlockedIncrement(volatile LONG *);
LONG WINAPI InterlockedDecrement(volatile LONG *);
LONG WINAPI InterlockedExchange(volatile LONG *, LONG);
LONG WINAPI InterlockedCompareExchange(volatile LONG *, LONG, LONG);
void WINAPI InitializeCriticalSection(CRITICAL_SECTION *);
void WINAPI DeleteCriticalSection(CRITICAL_SECTION *);
void WINAPI EnterCriticalSection(CRITICAL_SECTION *);
void WINAPI LeaveCriticalSection(CRITICAL_SECTION *);
BOOL WINAPI TryEnterCriticalSection(CRITICAL_SECTION *);
void WINAPI InitializeConditionVariable(CONDITION_VARIABLE *);
BOOL WINAPI SleepConditionVariableCS(CONDITION_VARIABLE *,
                                     CRITICAL_SECTION *, DWORD);
void WINAPI WakeConditionVariable(CONDITION_VARIABLE *);
void WINAPI WakeAllConditionVariable(CONDITION_VARIABLE *);
void WINAPI InitializeSRWLock(SRWLOCK *);
void WINAPI AcquireSRWLockExclusive(SRWLOCK *);
void WINAPI ReleaseSRWLockExclusive(SRWLOCK *);
void WINAPI AcquireSRWLockShared(SRWLOCK *);
void WINAPI ReleaseSRWLockShared(SRWLOCK *);
BOOL WINAPI TryAcquireSRWLockExclusive(SRWLOCK *);
BOOL WINAPI InitOnceExecuteOnce(PINIT_ONCE, PINIT_ONCE_FN, PVOID, PVOID *);
void WINAPI GetSystemInfo(SYSTEM_INFO *);
void WINAPI GetSystemTimeAsFileTime(FILETIME *);
void WINAPI GetSystemTime(SYSTEMTIME *);
void WINAPI GetLocalTime(SYSTEMTIME *);
DWORD WINAPI GetTickCount(void);
ULONGLONG WINAPI GetTickCount64(void);
BOOL WINAPI QueryPerformanceCounter(LARGE_INTEGER *);
BOOL WINAPI QueryPerformanceFrequency(LARGE_INTEGER *);
DWORD WINAPI GetTimeZoneInformation(TIME_ZONE_INFORMATION *);
BOOL WINAPI GetComputerNameA(LPSTR, LPDWORD);
DWORD WINAPI GetEnvironmentVariableA(LPCSTR, LPSTR, DWORD);
BOOL WINAPI SetEnvironmentVariableA(LPCSTR, LPCSTR);
int WINAPI WideCharToMultiByte(UINT, DWORD, LPCWSTR, int, LPSTR, int,
                               LPCSTR, LPBOOL);
int WINAPI MultiByteToWideChar(UINT, DWORD, LPCSTR, int, LPWSTR, int);
HMODULE WINAPI LoadLibraryA(LPCSTR);
FARPROC WINAPI GetProcAddress(HMODULE, LPCSTR);
BOOL WINAPI FreeLibrary(HMODULE);
LPVOID WINAPI VirtualAlloc(LPVOID, SIZE_T, DWORD, DWORD);
BOOL WINAPI VirtualFree(LPVOID, SIZE_T, DWORD);
BOOL WINAPI VirtualProtect(LPVOID, SIZE_T, DWORD, LPDWORD);
#define MEM_COMMIT 0x1000
#define MEM_RESERVE 0x2000
#define MEM_RELEASE 0x8000
#define MEM_DECOMMIT 0x4000
#define PAGE_NOACCESS 0x01
#define PAGE_READONLY 0x02
#define PAGE_READWRITE 0x04
#define PAGE_EXECUTE_READ 0x20
#define PAGE_EXECUTE_READWRITE 0x40
#endif
