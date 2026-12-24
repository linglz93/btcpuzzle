/* ===== hash160 = RIPEMD-160(SHA-256(compressed public key)) ===== */

/* ----- SHA-256 of a 33-byte compressed public key (exactly one block) ----- */
__constant uint K256[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
    0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
    0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
    0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
};
#define ROTR(x, n) rotate((x), (uint)(32 - (n)))
#define S_CH(x, y, z) (((x) & (y)) ^ (~(x) & (z)))
#define S_MAJ(x, y, z) (((x) & (y)) ^ ((x) & (z)) ^ ((y) & (z)))
#define S_EP0(x) (ROTR(x, 2) ^ ROTR(x, 13) ^ ROTR(x, 22))
#define S_EP1(x) (ROTR(x, 6) ^ ROTR(x, 11) ^ ROTR(x, 25))
#define S_SIG0(x) (ROTR(x, 7) ^ ROTR(x, 18) ^ ((x) >> 3))
#define S_SIG1(x) (ROTR(x, 17) ^ ROTR(x, 19) ^ ((x) >> 10))

/* out = SHA-256(prefix || x), prefix = 0x02 or 0x03 depending on y parity.
   x is a field element in little-endian limbs; out is 8 big-endian words. */
void sha256_pubkey(uint *out, const uint *x, uint odd) {
    uint w[64];
    w[0] = ((odd ? 0x03u : 0x02u) << 24) | (x[7] >> 8);
    for (int i = 1; i < 8; i++) w[i] = (x[8 - i] << 24) | (x[7 - i] >> 8);
    w[8] = (x[0] << 24) | 0x00800000u;
    w[9] = 0u; w[10] = 0u; w[11] = 0u; w[12] = 0u; w[13] = 0u; w[14] = 0u;
    w[15] = 264u;
    /* Message schedule: W[9..14] are always 0 and W[15] is always 264 (bit length),
       so those constant terms are folded in by hand to skip additions of zero. */
    w[16] = S_SIG0(w[1]) + w[0];
    w[17] = S_SIG1(264u) + S_SIG0(w[2]) + w[1];
    w[18] = S_SIG1(w[16]) + S_SIG0(w[3]) + w[2];
    w[19] = S_SIG1(w[17]) + S_SIG0(w[4]) + w[3];
    w[20] = S_SIG1(w[18]) + S_SIG0(w[5]) + w[4];
    w[21] = S_SIG1(w[19]) + S_SIG0(w[6]) + w[5];
    w[22] = S_SIG1(w[20]) + S_SIG0(w[7]) + w[6] + 264u;
    w[23] = S_SIG1(w[21]) + S_SIG0(w[8]) + w[7] + w[16];
    w[24] = S_SIG1(w[22]) + w[8] + w[17];
    w[25] = S_SIG1(w[23]) + w[18];
    w[26] = S_SIG1(w[24]) + w[19];
    w[27] = S_SIG1(w[25]) + w[20];
    w[28] = S_SIG1(w[26]) + w[21];
    w[29] = S_SIG1(w[27]) + w[22];
    w[30] = S_SIG1(w[28]) + w[23] + S_SIG0(264u);
    w[31] = S_SIG1(w[29]) + w[24] + S_SIG0(w[16]) + 264u;
    for (int i = 32; i < 64; i++) w[i] = S_SIG1(w[i - 2]) + w[i - 7] + S_SIG0(w[i - 15]) + w[i - 16];
    uint a = 0x6a09e667u, b = 0xbb67ae85u, c = 0x3c6ef372u, d = 0xa54ff53au;
    uint e = 0x510e527fu, f = 0x9b05688cu, g = 0x1f83d9abu, h = 0x5be0cd19u;
    for (int i = 0; i < 64; i++) {
        uint t1 = h + S_EP1(e) + S_CH(e, f, g) + K256[i] + w[i];
        uint t2 = S_EP0(a) + S_MAJ(a, b, c);
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    out[0] = a + 0x6a09e667u; out[1] = b + 0xbb67ae85u; out[2] = c + 0x3c6ef372u; out[3] = d + 0xa54ff53au;
    out[4] = e + 0x510e527fu; out[5] = f + 0x9b05688cu; out[6] = g + 0x1f83d9abu; out[7] = h + 0x5be0cd19u;
}

/* ----- RIPEMD-160 of a 32-byte input (exactly one block) ----- */
__constant uchar RL[80] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15, 7,4,13,1,10,6,15,3,12,0,9,5,2,14,11,8,
    3,10,14,4,9,15,8,1,2,7,0,6,13,11,5,12, 1,9,11,10,0,8,12,4,13,3,7,15,14,5,6,2, 4,0,5,9,7,12,2,10,14,1,3,8,11,6,15,13};
__constant uchar RR[80] = {5,14,7,0,9,2,11,4,13,6,15,8,1,10,3,12, 6,11,3,7,0,13,5,10,14,15,8,12,4,9,1,2,
    15,5,1,3,7,14,6,9,11,8,12,2,10,0,4,13, 8,6,4,1,3,11,15,0,5,12,2,13,9,7,10,14, 12,15,10,4,1,5,8,7,6,2,13,14,0,3,9,11};
__constant uchar SL[80] = {11,14,15,12,5,8,7,9,11,13,14,15,6,7,9,8, 7,6,8,13,11,9,7,15,7,12,15,9,11,7,13,12,
    11,13,6,7,14,9,13,15,14,8,13,6,5,12,7,5, 11,12,14,15,14,15,9,8,9,14,5,6,8,6,5,12, 9,15,5,11,6,8,13,12,5,12,13,14,11,8,5,6};
__constant uchar SR[80] = {8,9,9,11,13,15,15,5,7,7,8,11,14,14,12,6, 9,13,15,7,12,8,9,11,7,7,12,7,6,15,13,11,
    9,7,15,11,8,6,6,14,12,13,5,14,13,13,7,5, 15,5,8,11,14,14,6,14,6,9,12,9,12,5,15,8, 8,5,12,9,12,5,14,6,8,13,6,5,15,13,11,11};
__constant uint KL[5] = {0x00000000u, 0x5A827999u, 0x6ED9EBA1u, 0x8F1BBCDCu, 0xA953FD4Eu};
__constant uint KR[5] = {0x50A28BE6u, 0x5C4DD124u, 0x6D703EF3u, 0x7A6D76E9u, 0x00000000u};

uint rmd_f(int j, uint x, uint y, uint z) {
    if (j < 16) return x ^ y ^ z;
    if (j < 32) return (x & y) | (~x & z);
    if (j < 48) return (x | ~y) ^ z;
    if (j < 64) return (x & z) | (y & ~z);
    return x ^ (y | ~z);
}

/* out = RIPEMD-160 of the 32 bytes in hin (big-endian words, as produced by sha256_pubkey).
   out is 5 little-endian words, i.e. the raw 20-byte digest read as <5I. */
void ripemd160_32(uint *out, const uint *hin) {
    uint X[16];
    for (int i = 0; i < 8; i++) {
        uint v = hin[i];
        X[i] = (v >> 24) | ((v >> 8) & 0x0000ff00u) | ((v << 8) & 0x00ff0000u) | (v << 24);
    }
    X[8] = 0x80u;
    for (int i = 9; i < 14; i++) X[i] = 0u;
    X[14] = 256u; X[15] = 0u;
    uint al = 0x67452301u, bl = 0xEFCDAB89u, cl = 0x98BADCFEu, dl = 0x10325476u, el = 0xC3D2E1F0u;
    uint ar = al, br = bl, cr = cl, dr = dl, er = el;
    for (int j = 0; j < 80; j++) {
        uint t = rotate(al + rmd_f(j, bl, cl, dl) + X[RL[j]] + KL[j >> 4], (uint)SL[j]) + el;
        al = el; el = dl; dl = rotate(cl, 10u); cl = bl; bl = t;
        t = rotate(ar + rmd_f(79 - j, br, cr, dr) + X[RR[j]] + KR[j >> 4], (uint)SR[j]) + er;
        ar = er; er = dr; dr = rotate(cr, 10u); cr = br; br = t;
    }
    out[0] = 0xEFCDAB89u + cl + dr;
    out[1] = 0x98BADCFEu + dl + er;
    out[2] = 0x10325476u + el + ar;
    out[3] = 0xC3D2E1F0u + al + br;
    out[4] = 0x67452301u + bl + cr;
}
