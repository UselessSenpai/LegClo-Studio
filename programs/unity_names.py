"""Names of Unity bundles inside other bundles."""
import struct


def md4(m):
    """MD4 (RFC 1320); newer versions of OpenSSL no longer offer it. Unity names a bundle inside others CAB-<MD4 of the lower-case bundle name>."""
    s = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476]; n = len(m); m += b"\x80" + b"\0" * ((55 - n) % 64) + struct.pack("<Q", n * 8)
    rounds = ((lambda x, y, z: (x & y) | (~x & z), 0, range(16), (3, 7, 11, 19)), (lambda x, y, z: (x & y) | (x & z) | (y & z), 0x5A827999, [i + 4 * j for i in range(4) for j in range(4)], (3, 5, 9, 13)),
              (lambda x, y, z: x ^ y ^ z, 0x6ED9EBA1, (0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15), (3, 9, 11, 15)))
    for o in range(0, len(m), 64):
        x = struct.unpack("<16I", m[o:o + 64]); a, b, c, d = s
        for f, k0, order, turn in rounds:
            for i, k in enumerate(order):
                v = (a + (f(b, c, d) & 0xFFFFFFFF) + x[k] + k0) & 0xFFFFFFFF; r = turn[i % 4]; a, b, c, d = d, ((v << r) | (v >> (32 - r))) & 0xFFFFFFFF, b, c
        s = [(p + q) & 0xFFFFFFFF for p, q in zip(s, (a, b, c, d))]
    return struct.pack("<4I", *s).hex()
