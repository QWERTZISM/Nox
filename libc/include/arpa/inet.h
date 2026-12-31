// SPDX-License-Identifier: MIT
#ifndef _NIX_ARPA_INET_H
#define _NIX_ARPA_INET_H
#include <stdint.h>
#include <sys/types.h>
#include <netinet/in.h>
uint32_t htonl(uint32_t);
uint16_t htons(uint16_t);
uint32_t ntohl(uint32_t);
uint16_t ntohs(uint16_t);
int inet_pton(int, const char *, void *);
const char *inet_ntop(int, const void *, char *, socklen_t);
in_addr_t inet_addr(const char *);
char *inet_ntoa(struct in_addr);
#endif
