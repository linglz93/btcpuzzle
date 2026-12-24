/* ===== Arithmetic modulo p = 2^256 - 2^32 - 977 (secp256k1 field) =====
   A field element is 8 little-endian 32-bit limbs: a[0] is the least significant. */
#define C_LO 977u

/* a >= p ? */
int fe_ge_p(const uint *a) {
    if (a[7] != 0xFFFFFFFFu || a[6] != 0xFFFFFFFFu || a[5] != 0xFFFFFFFFu ||
        a[4] != 0xFFFFFFFFu || a[3] != 0xFFFFFFFFu || a[2] != 0xFFFFFFFFu) return 0;
    if (a[1] != 0xFFFFFFFEu) return a[1] > 0xFFFFFFFEu;
    return a[0] >= 0xFFFFFC2Fu;
}

/* r += 2^32 + 977 (mod 2^256), which is the same as r -= p */
void fe_add_c(uint *r) {
    ulong c = (ulong)r[0] + C_LO; r[0] = (uint)c; c >>= 32;
    c += (ulong)r[1] + 1u;       r[1] = (uint)c; c >>= 32;
    for (int i = 2; i < 8; i++) { c += r[i]; r[i] = (uint)c; c >>= 32; }
}

void fe_copy(uint *r, const uint *a) {
    for (int i = 0; i < 8; i++) r[i] = a[i];
}

/* r = a - b (mod p) */
void fe_sub(uint *r, const uint *a, const uint *b) {
    uint t[8];
    ulong br = 0;
    for (int i = 0; i < 8; i++) {
        ulong d = (ulong)a[i] - (ulong)b[i] - br;
        t[i] = (uint)d;
        br = (d >> 63) & 1ul;
    }
    if (br) {   /* negative result: add p, i.e. subtract 2^32 + 977 */
        ulong d = (ulong)t[0] - C_LO; t[0] = (uint)d; ulong b2 = (d >> 63) & 1ul;
        d = (ulong)t[1] - 1ul - b2;   t[1] = (uint)d; b2 = (d >> 63) & 1ul;
        for (int i = 2; i < 8; i++) { d = (ulong)t[i] - b2; t[i] = (uint)d; b2 = (d >> 63) & 1ul; }
    }
    for (int i = 0; i < 8; i++) r[i] = t[i];
}

/* Reduce a 512-bit product t[16] modulo p, using 2^256 = 2^32 + 977 (mod p). */
void fe_reduce(uint *r, const uint *t) {
    uint u[10];
    ulong c = 0;
    for (int i = 0; i < 8; i++) {           /* L + H*977 + (H << 32) */
        c += (ulong)t[i] + (ulong)t[8 + i] * C_LO;
        if (i > 0) c += t[7 + i];
        u[i] = (uint)c; c >>= 32;
    }
    c += t[15];
    u[8] = (uint)c; c >>= 32;
    u[9] = (uint)c;
    ulong hl = u[8], hh = u[9];             /* fold once more: h * (2^32 + 977) */
    c = (ulong)u[0] + hl * C_LO;            r[0] = (uint)c; c >>= 32;
    c += (ulong)u[1] + hh * C_LO + hl;      r[1] = (uint)c; c >>= 32;
    c += (ulong)u[2] + hh;                  r[2] = (uint)c; c >>= 32;
    for (int i = 3; i < 8; i++) { c += u[i]; r[i] = (uint)c; c >>= 32; }
    if (c) fe_add_c(r);
    if (fe_ge_p(r)) fe_add_c(r);
}

/* r = a * b (mod p); schoolbook 8x8 limb multiplication. r may alias a or b. */
void fe_mul(uint *r, const uint *a, const uint *b) {
    uint t[16];
    for (int i = 0; i < 16; i++) t[i] = 0;
    for (int i = 0; i < 8; i++) {
        ulong c = 0;
        for (int j = 0; j < 8; j++) {
            c += (ulong)a[i] * (ulong)b[j] + (ulong)t[i + j];
            t[i + j] = (uint)c;
            c >>= 32;
        }
        t[i + 8] = (uint)c;
    }
    fe_reduce(r, t);
}

/* r = r^(2^n) */
void fe_sqr_n(uint *r, int n) {
    for (int i = 0; i < n; i++) fe_mul(r, r, r);
}

/* r = a^(p-2) = a^-1, using libsecp256k1's addition chain (255 squarings + 15 multiplications). */
void fe_inv(uint *r, const uint *a) {
    uint x2[8], x3[8], x6[8], x9[8], x11[8], x22[8], x44[8], x88[8], x176[8], x220[8], x223[8], t1[8];
    fe_mul(x2, a, a);  fe_mul(x2, x2, a);
    fe_mul(x3, x2, x2); fe_mul(x3, x3, a);
    fe_copy(x6, x3);   fe_sqr_n(x6, 3);    fe_mul(x6, x6, x3);
    fe_copy(x9, x6);   fe_sqr_n(x9, 3);    fe_mul(x9, x9, x3);
    fe_copy(x11, x9);  fe_sqr_n(x11, 2);   fe_mul(x11, x11, x2);
    fe_copy(x22, x11); fe_sqr_n(x22, 11);  fe_mul(x22, x22, x11);
    fe_copy(x44, x22); fe_sqr_n(x44, 22);  fe_mul(x44, x44, x22);
    fe_copy(x88, x44); fe_sqr_n(x88, 44);  fe_mul(x88, x88, x44);
    fe_copy(x176, x88); fe_sqr_n(x176, 88); fe_mul(x176, x176, x88);
    fe_copy(x220, x176); fe_sqr_n(x220, 44); fe_mul(x220, x220, x44);
    fe_copy(x223, x220); fe_sqr_n(x223, 3);  fe_mul(x223, x223, x3);
    fe_copy(t1, x223); fe_sqr_n(t1, 23); fe_mul(t1, t1, x22);
    fe_sqr_n(t1, 5);   fe_mul(t1, t1, a);
    fe_sqr_n(t1, 3);   fe_mul(t1, t1, x2);
    fe_sqr_n(t1, 2);   fe_mul(r, a, t1);
}
