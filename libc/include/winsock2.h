// SPDX-License-Identifier: MIT
// Bundled Winsock declarations from the documented API/ABI.
#ifndef _NIX_WINSOCK2_H
#define _NIX_WINSOCK2_H
#include "_nix_libc.h"
#include <stddef.h>
#include <stdint.h>
#ifndef _NIX_WINDOWS_H
#include <windows.h>
#endif
typedef UINT_PTR SOCKET;
typedef unsigned long u_long;
typedef unsigned short u_short;
typedef unsigned int u_int;
typedef unsigned char u_char;
#define INVALID_SOCKET ((SOCKET)-1)
#define SOCKET_ERROR (-1)
typedef struct WSAData {
    WORD wVersion;
    WORD wHighVersion;
    unsigned short iMaxSockets;
    unsigned short iMaxUdpDg;
    char *lpVendorInfo;
    char szDescription[257];
    char szSystemStatus[129];
} WSADATA;
#define MAKEWORD(a, b) ((WORD)(((BYTE)(a)) | ((WORD)((BYTE)(b))) << 8))
struct in_addr { uint32_t s_addr; };
struct in6_addr { unsigned char s6_addr[16]; };
struct sockaddr {
    unsigned short sa_family;
    char sa_data[14];
};
struct sockaddr_in {
    short sin_family;
    unsigned short sin_port;
    struct in_addr sin_addr;
    char sin_zero[8];
};
struct sockaddr_in6 {
    short sin6_family;
    unsigned short sin6_port;
    uint32_t sin6_flowinfo;
    struct in6_addr sin6_addr;
    uint32_t sin6_scope_id;
};
struct sockaddr_storage {
    short ss_family;
    char __ss_pad1[6];
    long long __ss_align;
    char __ss_pad2[112];
};
typedef struct pollfd {
    SOCKET fd;
    short events;
    short revents;
} WSAPOLLFD;
#define AF_UNSPEC 0
#define AF_UNIX 1
#define AF_INET 2
#define AF_INET6 23
#define SOCK_STREAM 1
#define SOCK_DGRAM 2
#define SOCK_RAW 3
#define IPPROTO_IP 0
#define IPPROTO_TCP 6
#define IPPROTO_UDP 17
#define IPPROTO_IPV6 41
#define SOL_SOCKET 0xffff
#define SO_DEBUG 0x0001
#define SO_ACCEPTCONN 0x0002
#define SO_REUSEADDR 0x0004
#define SO_KEEPALIVE 0x0008
#define SO_DONTROUTE 0x0010
#define SO_BROADCAST 0x0020
#define SO_LINGER 0x0080
#define SO_OOBINLINE 0x0100
#define SO_SNDBUF 0x1001
#define SO_RCVBUF 0x1002
#define SO_SNDLOWAT 0x1003
#define SO_RCVLOWAT 0x1004
#define SO_SNDTIMEO 0x1005
#define SO_RCVTIMEO 0x1006
#define SO_ERROR 0x1007
#define SO_TYPE 0x1008
#define TCP_NODELAY 0x0001
#define SD_RECEIVE 0
#define SD_SEND 1
#define SD_BOTH 2
#define MSG_OOB 1
#define MSG_PEEK 2
#define MSG_DONTROUTE 4
#define POLLRDNORM 0x0100
#define POLLRDBAND 0x0200
#define POLLIN (POLLRDNORM | POLLRDBAND)
#define POLLPRI 0x0400
#define POLLWRNORM 0x0010
#define POLLOUT POLLWRNORM
#define POLLWRBAND 0x0020
#define POLLERR 0x0001
#define POLLHUP 0x0002
#define POLLNVAL 0x0004
#define FIONREAD 0x4004667f
#define FIONBIO 0x8004667e
#define WSAEINTR 10004
#define WSAEBADF 10009
#define WSAEACCES 10013
#define WSAEFAULT 10014
#define WSAEINVAL 10022
#define WSAEMFILE 10024
#define WSAEWOULDBLOCK 10035
#define WSAEINPROGRESS 10036
#define WSAEALREADY 10037
#define WSAENOTSOCK 10038
#define WSAEDESTADDRREQ 10039
#define WSAEMSGSIZE 10040
#define WSAEPROTOTYPE 10041
#define WSAENOPROTOOPT 10042
#define WSAEPROTONOSUPPORT 10043
#define WSAEOPNOTSUPP 10045
#define WSAEAFNOSUPPORT 10047
#define WSAEADDRINUSE 10048
#define WSAEADDRNOTAVAIL 10049
#define WSAENETDOWN 10050
#define WSAENETUNREACH 10051
#define WSAENETRESET 10052
#define WSAECONNABORTED 10053
#define WSAECONNRESET 10054
#define WSAENOBUFS 10055
#define WSAEISCONN 10056
#define WSAENOTCONN 10057
#define WSAESHUTDOWN 10058
#define WSAETIMEDOUT 10060
#define WSAECONNREFUSED 10061
#define WSAELOOP 10062
#define WSAENAMETOOLONG 10063
#define WSAEHOSTDOWN 10064
#define WSAEHOSTUNREACH 10065
#define WSAENOTEMPTY 10066
#define WSANOTINITIALISED 10093
int WINAPI WSAStartup(WORD, WSADATA *);
int WINAPI WSACleanup(void);
int WINAPI WSAGetLastError(void);
SOCKET WINAPI socket(int, int, int);
int WINAPI closesocket(SOCKET);
int WINAPI bind(SOCKET, const struct sockaddr *, int);
int WINAPI listen(SOCKET, int);
SOCKET WINAPI accept(SOCKET, struct sockaddr *, int *);
int WINAPI connect(SOCKET, const struct sockaddr *, int);
int WINAPI send(SOCKET, const char *, int, int);
int WINAPI recv(SOCKET, char *, int, int);
int WINAPI sendto(SOCKET, const char *, int, int,
                  const struct sockaddr *, int);
int WINAPI recvfrom(SOCKET, char *, int, int, struct sockaddr *, int *);
int WINAPI shutdown(SOCKET, int);
int WINAPI setsockopt(SOCKET, int, int, const char *, int);
int WINAPI getsockopt(SOCKET, int, int, char *, int *);
int WINAPI getsockname(SOCKET, struct sockaddr *, int *);
int WINAPI getpeername(SOCKET, struct sockaddr *, int *);
int WINAPI ioctlsocket(SOCKET, long, unsigned long *);
int WINAPI WSAPoll(WSAPOLLFD *, ULONG, INT);
uint32_t WINAPI htonl(uint32_t);
uint16_t WINAPI htons(uint16_t);
uint32_t WINAPI ntohl(uint32_t);
uint16_t WINAPI ntohs(uint16_t);
unsigned long WINAPI inet_addr(const char *);
char *WINAPI inet_ntoa(struct in_addr);
int WINAPI gethostname(char *, int);
struct hostent {
    char *h_name;
    char **h_aliases;
    short h_addrtype;
    short h_length;
    char **h_addr_list;
};
struct hostent *WINAPI gethostbyname(const char *);
#endif
