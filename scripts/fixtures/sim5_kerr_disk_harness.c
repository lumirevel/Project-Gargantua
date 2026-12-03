/* External-code check: pinned SIM5 direct geodesic integrator (Dolence+2009
 * scheme, sim5raytrace.c) traces backward Kerr photons to their first
 * in-support equatorial crossing.  stdin rows: a r theta phi k^t k^r k^th k^ph
 * rin rout rescape ; stdout rows: kind r_hit steps maxerr carterRelErr. */
#include <stdio.h>
#include <math.h>
#include <string.h>
#include "sim5lib.h"

int main(void) {
    double a, x[4], k[4], rin, rout, rescape;
    while (scanf("%lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf",
                 &a, &x[1], &x[2], &x[3], &k[0], &k[1], &k[2], &k[3],
                 &rin, &rout, &rescape) == 11) {
        x[0] = 0.0;
        /* SIM5 stores cos(theta) in x[2]; k[2] stays the BL k^theta */
        x[2] = cos(x[2]);
        raytrace_data rtd;
        raytrace_prepare(a, x, k, 0.001, RTOPT_NONE, &rtd);
        double rplus = 1.0 + sqrt(1.0 - a*a);
        const char* kind = "steplimit";
        double rhit = 0.0, maxerr = 0.0;
        int steps = 0;
        for (steps = 0; steps < 2000000; ++steps) {
            double xs[4], ks[4]; raytrace_data rs = rtd;
            memcpy(xs, x, sizeof xs); memcpy(ks, k, sizeof ks);
            double step = 1.0;
            raytrace(x, k, &step, &rtd);
            if (rtd.error > maxerr) maxerr = rtd.error;
            double c0 = xs[2], c1 = x[2];
            if ((c0 > 0.0) != (c1 > 0.0) && c1 != 0.0) {
                /* re-take the step from its start with bisected maximum size */
                double lo = 0.0, hi = step, xb[4], kb[4];
                for (int it = 0; it < 60; ++it) {
                    double mid = 0.5*(lo + hi), st = mid; raytrace_data rb = rs;
                    memcpy(xb, xs, sizeof xb); memcpy(kb, ks, sizeof kb);
                    raytrace(xb, kb, &st, &rb);
                    if ((xb[2] > 0.0) == (c0 > 0.0)) lo = st; else hi = st;
                    if (hi - lo < 1e-13) break;
                }
                double st = 0.5*(lo + hi); raytrace_data rb = rs;
                memcpy(xb, xs, sizeof xb); memcpy(kb, ks, sizeof kb);
                raytrace(xb, kb, &st, &rb);
                if (xb[1] > rin && xb[1] < rout) { kind = "disk"; rhit = xb[1]; break; }
            }
            if (x[1] < rplus * 1.0001) { kind = "horizon"; rhit = x[1]; break; }
            if (x[1] > rescape && k[1] > 0.0) { kind = "escape"; rhit = x[1]; break; }
        }
        printf("%s %.15g %d %.3g %.3g\n", kind, rhit, steps, maxerr, raytrace_error(x, k, &rtd));
        fflush(stdout);
    }
    return 0;
}
