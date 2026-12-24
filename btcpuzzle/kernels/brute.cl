/* ===== Brute-force search kernel (needs field.cl and hash160.cl) =====
   Each thread starts from its own point P (private key b). Per group it computes
   P+1G ... P+GRP*G (keys b+1 ... b+GRP) sharing ONE field inversion across the group
   (Montgomery's batch-inversion trick), hashes every point and compares with the target.
   Then P advances by GRP. On a hit it records the thread id and the offset. */
#ifndef GRP
#define GRP 256
#endif

__kernel void search(__global uint *gx, __global uint *gy,          /* per-thread current point, SoA */
                     __constant uint *tblx, __constant uint *tbly,  /* table of 1G .. GRP*G */
                     __constant uint *target,                       /* target hash160, <5I */
                     __global uint *found,                          /* [flag, tid, offset, -] */
                     uint iters)                                    /* groups per launch */
{
    const uint tid = get_global_id(0);
    const uint nth = get_global_size(0);
    uint px[8], py[8], nx[8], ny[8];
    for (int l = 0; l < 8; l++) { px[l] = gx[l * nth + tid]; py[l] = gy[l * nth + tid]; nx[l] = 0u; ny[l] = 0u; }
    uint chain[GRP * 8];
    uint acc[8], inv[8], dx[8], dinv[8], lam[8], x3[8], y3[8], tmp[8], qx[8], qy[8], hs[8], hr[5];
    const uint t0 = target[0], t1 = target[1], t2 = target[2], t3 = target[3], t4 = target[4];

    for (uint g = 0; g < iters; g++) {
        /* Forward pass: chain[j] = prod_{i<j} (Qi.x - P.x) */
        acc[0] = 1u;
        for (int l = 1; l < 8; l++) acc[l] = 0u;
        for (int j = 0; j < GRP; j++) {
            for (int l = 0; l < 8; l++) { chain[j * 8 + l] = acc[l]; qx[l] = tblx[j * 8 + l]; }
            fe_sub(dx, qx, px);
            fe_mul(acc, acc, dx);
        }
        fe_inv(inv, acc);
        /* Backward pass: peel off one inverse per point and do the affine addition P + Qj */
        for (int j = GRP - 1; j >= 0; j--) {
            for (int l = 0; l < 8; l++) { qx[l] = tblx[j * 8 + l]; qy[l] = tbly[j * 8 + l]; }
            fe_mul(dinv, inv, &chain[j * 8]);
            fe_sub(dx, qx, px);
            fe_mul(inv, inv, dx);
            fe_sub(tmp, qy, py);
            fe_mul(lam, tmp, dinv);
            fe_mul(x3, lam, lam);
            fe_sub(x3, x3, px);
            fe_sub(x3, x3, qx);
            fe_sub(tmp, px, x3);
            fe_mul(y3, lam, tmp);
            fe_sub(y3, y3, py);
            if (j == GRP - 1) { fe_copy(nx, x3); fe_copy(ny, y3); }   /* next group starts at P + GRP*G */
            sha256_pubkey(hs, x3, y3[0] & 1u);
            ripemd160_32(hr, hs);
            if (hr[0] == t0 && hr[1] == t1 && hr[2] == t2 && hr[3] == t3 && hr[4] == t4) {
                found[1] = tid;
                found[2] = g * GRP + (uint)j + 1u;
                found[0] = 1u;
            }
        }
        fe_copy(px, nx); fe_copy(py, ny);
    }
    for (int l = 0; l < 8; l++) { gx[l * nth + tid] = px[l]; gy[l * nth + tid] = py[l]; }
}
