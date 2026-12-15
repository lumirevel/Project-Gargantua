"""Kerr equatorial circular-orbit local frequencies in the comoving frame.

Computes, per proper time of the orbiting fluid:
  S      proper shear rate, S = -2 sigma_(r^ phi^) of the circular congruence
  kappa  radial epicyclic frequency
  nu_z   vertical epicyclic frequency
and the Newtonian shearing-box parameters that reproduce (S, kappa) exactly:
  Coriolis frame rate Omega_f = (S + sqrt(S^2 + 4 kappa^2)) / 4
  qshear = S / Omega_f                 (so kappa^2 = 2 (2 - q) Omega_f^2)
  nu_z / Omega_f                        (independent vertical gravity)
Units M = G = c = 1, prograde orbits.  The shear tensor is evaluated
symbolically (sympy) from u = u^t (d_t + Omega d_phi) in Boyer-Lindquist.
"""
import sys
import numpy as np
import sympy as sp

t, r, th, ph, a = sp.symbols('t r theta phi a', real=True)
X = [t, r, th, ph]
Sig = r**2 + a**2 * sp.cos(th)**2
Dl = r**2 - 2 * r + a**2
g = sp.zeros(4)
g[0, 0] = -(1 - 2 * r / Sig)
g[0, 3] = g[3, 0] = -2 * a * r * sp.sin(th)**2 / Sig
g[1, 1] = Sig / Dl
g[2, 2] = Sig
g[3, 3] = (r**2 + a**2 + 2 * a**2 * r * sp.sin(th)**2 / Sig) * sp.sin(th)**2
gi = g.inv()
Om = 1 / (r**sp.Rational(3, 2) + a)
ut = 1 / sp.sqrt(-(g[0, 0] + 2 * g[0, 3] * Om + g[3, 3] * Om**2))
u_up = [ut, 0, 0, ut * Om]
u_dn = [sum(g[m, n] * u_up[n] for n in range(4)) for m in range(4)]
Gam = [[[sum(gi[l, s] * (sp.diff(g[s, m], X[n]) + sp.diff(g[s, n], X[m]) - sp.diff(g[m, n], X[s]))
             for s in range(4)) / 2 for n in range(4)] for m in range(4)] for l in range(4)]
# nabla_m u_n  (u depends on r only, but Christoffels carry theta; evaluate at theta=pi/2)
Du = [[sp.diff(u_dn[n], X[m]) - sum(Gam[l][m][n] * u_dn[l] for l in range(4)) for n in range(4)] for m in range(4)]
acc = [sum(u_up[m] * Du[m][n] for m in range(4)) for n in range(4)]
# sigma_mn = nabla_(m u_n) + a_(m u_n)  (expansion is zero for circular flow)
sig_rph = (Du[1][3] + Du[3][1]) / 2 + (acc[1] * u_dn[3] + acc[3] * u_dn[1]) / 2
sig_rph = sig_rph.subs(th, sp.pi / 2)
# orthonormal comoving components: e_r^ = sqrt(g^rr) d_r ;  e_phi^ spatial unit vector orthogonal to u
grr = g[1, 1].subs(th, sp.pi / 2)
gs = g.subs(th, sp.pi / 2)
# e_phi^ = A (d_t + w d_phi) with g(e,u)=0
w = sp.symbols('w')
uvec = sp.Matrix([ut, 0, 0, ut * Om]).subs(th, sp.pi / 2)
ev = sp.Matrix([1, 0, 0, w])
wsol = sp.solve(sp.simplify((ev.T * gs * uvec)[0]), w)[0]
ev = ev.subs(w, wsol)
norm = sp.sqrt((ev.T * gs * ev)[0])
sig_hat = sig_rph * (1 / sp.sqrt(grr)) * ev[3] / norm   # sigma_{r phi} e_r^r e_phi^phi (e^t term vanishes: sigma_{r t} handled below)
sig_rt = ((Du[1][0] + Du[0][1]) / 2 + (acc[1] * u_dn[0] + acc[0] * u_dn[1]) / 2).subs(th, sp.pi / 2)
sig_hat = (sig_rph * ev[3] + sig_rt * ev[0]) / norm / sp.sqrt(grr)
f_sig = sp.lambdify((r, a), sig_hat, 'numpy')
f_ut = sp.lambdify((r, a), ut.subs(th, sp.pi / 2), 'numpy')


def risco(s):
    z1 = 1 + (1 - s * s)**(1 / 3) * ((1 + s)**(1 / 3) + (1 - s)**(1 / 3))
    z2 = np.sqrt(3 * s * s + z1 * z1)
    return 3 + z2 - np.sqrt((3 - z1) * (3 + z1 + 2 * z2))


def local(rr, s):
    Omc = 1 / (rr**1.5 + s)
    uT = f_ut(rr, s)
    k2 = Omc**2 * (1 - 6 / rr + 8 * s * rr**-1.5 - 3 * s * s / rr**2)
    nz2 = Omc**2 * (1 - 4 * s * rr**-1.5 + 3 * s * s / rr**2)
    kap = np.sqrt(np.maximum(k2, 0)) * uT          # proper-time frequencies
    nuz = np.sqrt(nz2) * uT
    Omp = Omc * uT
    S = -2 * f_sig(rr, s)                           # proper shear rate (> 0 for Keplerian)
    Omf = (S + np.sqrt(S * S + 4 * kap * kap)) / 4
    return dict(Om=Omp, S=S, kappa=kap, nuz=nuz, Omf=Omf, q=S / Omf, nuz_f=nuz / Omf, Om_f=Omp / Omf,
                k2chk=kap**2 / Omf**2 - 2 * (2 - S / Omf))


if __name__ == '__main__':
    print('Newtonian-limit check a=0 r=1e6:', {k: round(float(v), 5) for k, v in local(1e6, 0.0).items() if k in ('q', 'nuz_f', 'Om_f')})
    for s in [float(x) for x in (sys.argv[1:] or ['0', '0.9', '0.998'])]:
        ri = risco(s)
        print(f'a={s}  r_isco={ri:.4f} M')
        print('  r/risco  r[r_s]  S/Om   kap/Om  nuz/Om |  q_box  nuz/Om_f  Om/Om_f  (k2 check)')
        for f in (1.02, 1.1, 1.25, 1.5, 2, 3, 5, 8):
            d = local(ri * f, s)
            print(f"  {f:5.2f}  {ri*f/2:6.3f}  {d['S']/d['Om']:5.3f}  {d['kappa']/d['Om']:6.3f}  {d['nuz']/d['Om']:6.3f} | "
                  f"{d['q']:6.3f}  {d['nuz_f']:7.3f}  {d['Om_f']:7.3f}  {d['k2chk']:.1e}")
