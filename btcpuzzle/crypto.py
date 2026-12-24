"""Pure-Python secp256k1 and Bitcoin key/address helpers.

This is the slow host-side reference implementation. It is used to compute
starting points, to double-check every GPU result, and by the CPU searcher.
"""

from __future__ import annotations

import hashlib

# ---------------- secp256k1 ----------------
P = 2**256 - 2**32 - 977
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
G = (GX, GY)


def ec_add(a, b):
    """Affine point addition; ``None`` is the point at infinity."""
    if a is None:
        return b
    if b is None:
        return a
    (x1, y1), (x2, y2) = a, b
    if x1 == x2:
        if (y1 + y2) % P == 0:
            return None
        lam = 3 * x1 * x1 * pow(2 * y1, -1, P) % P
    else:
        lam = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (lam * lam - x1 - x2) % P
    return (x3, (lam * (x1 - x3) - y1) % P)


def ec_mul(k, point=G):
    """Scalar multiplication k * point (double-and-add)."""
    result = None
    while k:
        if k & 1:
            result = ec_add(result, point)
        point = ec_add(point, point)
        k >>= 1
    return result


def decompress_pubkey(pub_hex):
    """Compressed public key (66 hex chars) -> affine point."""
    prefix, x = int(pub_hex[:2], 16), int(pub_hex[2:], 16)
    rhs = (pow(x, 3, P) + 7) % P
    y = pow(rhs, (P + 1) // 4, P)
    if y % 2 != (prefix & 1):
        y = P - y
    if (y * y - rhs) % P != 0:
        raise ValueError("public key is not on the curve: " + pub_hex)
    return (x, y)


def compress_point(point):
    x, y = point
    return (b"\x03" if y & 1 else b"\x02") + x.to_bytes(32, "big")


# ---------------- hashing ----------------
_RIPEMD160 = None


def ripemd160_func():
    """Return a fast ``bytes -> 20-byte digest`` callable.

    Some Python builds (OpenSSL 3 without the legacy provider) lack RIPEMD-160
    in hashlib; pycryptodome is used as a fallback.
    """
    global _RIPEMD160
    if _RIPEMD160 is not None:
        return _RIPEMD160
    try:
        base = hashlib.new("ripemd160")

        def rmd(data):
            h = base.copy()
            h.update(data)
            return h.digest()
    except ValueError:
        try:
            from Crypto.Hash import RIPEMD160
        except ImportError:
            raise SystemExit("This Python build has no RIPEMD-160. Run: pip install pycryptodome")

        def rmd(data):
            return RIPEMD160.new(data).digest()
    _RIPEMD160 = rmd
    return rmd


def hash160(data):
    return ripemd160_func()(hashlib.sha256(data).digest())


def hash160_of_key(k):
    """hash160 of the compressed public key of private key k."""
    return hash160(compress_point(ec_mul(k)))


# ---------------- Base58 / addresses / WIF ----------------
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _checksum(data):
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()[:4]


def b58encode(data):
    n = int.from_bytes(data, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    pad = len(data) - len(data.lstrip(b"\x00"))
    return "1" * pad + s


def address_to_hash160(addr):
    """P2PKH address -> 20-byte hash160 (checksum verified)."""
    n = 0
    for c in addr:
        n = n * 58 + B58.index(c)
    raw = n.to_bytes(25, "big")
    if _checksum(raw[:21]) != raw[21:]:
        raise ValueError("address checksum mismatch: " + addr)
    return raw[1:21]


def hash160_to_address(h160):
    payload = b"\x00" + h160
    return b58encode(payload + _checksum(payload))


def wif_compressed(k):
    """Private key -> WIF (compressed-public-key flavour, as used by the puzzles)."""
    payload = b"\x80" + k.to_bytes(32, "big") + b"\x01"
    return b58encode(payload + _checksum(payload))
