/* ===== Pollard's kangaroo hop kernel (needs field.cl) =====
   One kangaroo per thread. Each step jumps by a precomputed point chosen from the
   current x coordinate (so two kangaroos that land on the same point follow the same
   path afterwards) and adds the matching distance. When x has dpbits low zero bits the
   point is "distinguished" and is appended atomically to dp_out for the host to check. */
__kernel void hop(__global uint *gx, __global uint *gy,   /* per-kangaroo point, SoA, 8 limbs */
                  __global uint *gdist,                   /* per-kangaroo travelled distance, SoA, 5 limbs (160 bit) */
                  __constant uint *jpx, __constant uint *jpy, __constant uint *jdist,   /* jump table */
                  uint njump, uint dpmask,
                  __global uint *dp_out, __global uint *dp_cnt, uint dp_cap,           /* DP output ring */
                  __constant uint *gkind,                 /* 0 = tame, 1 = wild */
                  uint iters)
{
    const uint tid = get_global_id(0), nth = get_global_size(0);
    uint px[8], py[8], d[5];
    for (int l = 0; l < 8; l++) { px[l] = gx[l * nth + tid]; py[l] = gy[l * nth + tid]; }
    for (int l = 0; l < 5; l++) d[l] = gdist[l * nth + tid];
    uint lam[8], x3[8], y3[8], dx[8], dy[8], inv[8], tmp[8], jx[8], jy[8];
    for (uint s = 0; s < iters; s++) {
        uint idx = px[0] % njump;
        for (int l = 0; l < 8; l++) { jx[l] = jpx[idx * 8 + l]; jy[l] = jpy[idx * 8 + l]; }
        /* affine addition P = P + J (one full inversion per step) */
        fe_sub(dx, jx, px);
        fe_sub(dy, jy, py);
        fe_inv(inv, dx);
        fe_mul(lam, dy, inv);
        fe_mul(x3, lam, lam);
        fe_sub(x3, x3, px);
        fe_sub(x3, x3, jx);
        fe_sub(tmp, px, x3);
        fe_mul(y3, lam, tmp);
        fe_sub(y3, y3, py);
        for (int l = 0; l < 8; l++) { px[l] = x3[l]; py[l] = y3[l]; }
        ulong c = 0;
        for (int l = 0; l < 5; l++) { c += (ulong)d[l] + jdist[idx * 5 + l]; d[l] = (uint)c; c >>= 32; }
        if ((px[0] & dpmask) == 0u) {
            uint slot = atomic_inc(dp_cnt);
            if (slot < dp_cap) {
                /* record layout (16 words): x[0..7], distance[8..12], kind[13] */
                __global uint *o = dp_out + slot * 16;
                for (int l = 0; l < 8; l++) o[l] = px[l];
                for (int l = 0; l < 5; l++) o[8 + l] = d[l];
                o[13] = gkind[tid];
            }
        }
    }
    for (int l = 0; l < 8; l++) { gx[l * nth + tid] = px[l]; gy[l * nth + tid] = py[l]; }
    for (int l = 0; l < 5; l++) gdist[l * nth + tid] = d[l];
}
