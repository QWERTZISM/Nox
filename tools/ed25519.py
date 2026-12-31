#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pure-Python Ed25519 (RFC 8032) for registry envelopes.

Split out of tools/registry.py in 0.98 (1200-line structure
cap). Affine point math with modular inverses is slow by
design standards (~ms) and fine for package envelopes.
"""
import hashlib


def require(condition, message):
    if not condition:
        raise ValueError(message)


_Q = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _decode_int(data):
    return int.from_bytes(data, "little")


def _encode_int(value):
    return value.to_bytes(32, "little")


def _xrecover(y):
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = x * _I % _Q
    if (x * x - xx) % _Q != 0:
        raise ValueError("invalid Ed25519 point")
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = 4 * pow(5, _Q - 2, _Q) % _Q
_B = (_xrecover(_BY), _BY)
_IDENTITY = (0, 1)


def _edwards(p, q):
    x1, y1 = p
    x2, y2 = q
    denom = pow(1 + _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    x3 = (x1 * y2 + x2 * y1) * denom % _Q
    denom = pow(1 - _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    y3 = (y1 * y2 + x1 * x2) * denom % _Q
    return (x3, y3)


def _scalarmult(point, scalar):
    result = _IDENTITY
    addend = point
    while scalar:
        if scalar & 1:
            result = _edwards(result, addend)
        addend = _edwards(addend, addend)
        scalar >>= 1
    return result


def _encode_point(point):
    x, y = point
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8))
                 for i in range(32))


def _decode_point(data):
    require(len(data) == 32, "Ed25519 point must be 32 bytes")
    y = _decode_int(data) & ((1 << 255) - 1)
    sign = _decode_int(data) >> 255
    require(y < _Q, "invalid Ed25519 point")
    x = _xrecover(y)
    if x & 1 != sign:
        x = _Q - x
    point = (x, y)
    require(point != _IDENTITY, "Ed25519 identity point rejected")
    return point


def ed25519_public_key(seed):
    require(len(seed) == 32, "Ed25519 seed must be 32 bytes")
    digest = hashlib.sha512(seed).digest()
    scalar = int.from_bytes(digest[:32], "little")
    scalar &= (1 << 254) - 8
    scalar |= 1 << 254
    return _encode_point(_scalarmult(_B, scalar))


def ed25519_sign(seed, message):
    public = ed25519_public_key(seed)
    digest = hashlib.sha512(seed).digest()
    scalar = int.from_bytes(digest[:32], "little")
    scalar &= (1 << 254) - 8
    scalar |= 1 << 254
    nonce = _decode_int(hashlib.sha512(
        digest[32:] + message).digest()) % _L
    r_point = _encode_point(_scalarmult(_B, nonce))
    challenge = _decode_int(hashlib.sha512(
        r_point + public + message).digest()) % _L
    s_value = (nonce + challenge * scalar) % _L
    return r_point + _encode_int(s_value)


def ed25519_verify(public, message, signature):
    try:
        require(len(public) == 32 and len(signature) == 64,
                "bad Ed25519 key/signature length")
        r_point = _decode_point(signature[:32])
        s_value = _decode_int(signature[32:])
        require(s_value < _L, "Ed25519 S out of range")
        a_point = _decode_point(public)
        challenge = _decode_int(hashlib.sha512(
            signature[:32] + public + message).digest()) % _L
        left = _scalarmult(_B, s_value)
        right = _edwards(r_point, _scalarmult(a_point, challenge))
        return left == right
    except ValueError:
        return False


# ------------------------------------------------------------ envelopes
