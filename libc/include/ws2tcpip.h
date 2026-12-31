// SPDX-License-Identifier: MIT
#ifndef _NIX_WS2TCPIP_H
#define _NIX_WS2TCPIP_H
#include <winsock2.h>
#include <stddef.h>
struct addrinfo {
    int ai_flags;
    int ai_family;
    int ai_socktype;
    int ai_protocol;
    size_t ai_addrlen;
    char *ai_canonname;
    struct sockaddr *ai_addr;
    struct addrinfo *ai_next;
};
#define EAI_NONAME 11001
#define EAI_AGAIN 11002
#define EAI_FAIL 11003
#define AI_PASSIVE 0x1
#define AI_CANONNAME 0x2
#define AI_NUMERICHOST 0x4
#define AI_NUMERICSERV 0x8
#define AI_ALL 0x100
#define AI_ADDRCONFIG 0x400
#define AI_V4MAPPED 0x800
#define NI_NUMERICHOST 0x02
#define NI_NUMERICSERV 0x08
#define NI_NAMEREQD 0x04
#define NI_DGRAM 0x10
#define INET_ADDRSTRLEN 16
#define INET6_ADDRSTRLEN 46
int WINAPI getaddrinfo(const char *, const char *,
                       const struct addrinfo *, struct addrinfo **);
void WINAPI freeaddrinfo(struct addrinfo *);
int WINAPI getnameinfo(const struct sockaddr *, int, char *, DWORD,
                       char *, DWORD, int);
int WINAPI inet_pton(int, const char *, void *);
const char *WINAPI inet_ntop(int, const void *, char *, size_t);
const char *WINAPI InetNtopA(int, const void *, char *, size_t);
int WINAPI InetPtonA(int, const char *, void *);
#endif
