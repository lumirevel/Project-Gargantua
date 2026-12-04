# Where a 3D cloud look is physical: super-Eddington literature notes v1

Status: NOTES (literature only, no code).  Follows the P0 result in
`mri_eddy_irradiation_shading_design_v1.md`: a bright thin disk
(mdot ~ 0.1) is, in visible light, a smooth streaked self-luminous surface;
neither relief nor returning-radiation shading makes it look like clouds.

## Thick, clumpy flows exist only at super-Eddington rates

| paper | setup | what forms |
| --- | --- | --- |
| Jiang, Stone & Davis 2014, ApJ 796, 106 (arXiv:1410.0678) | 3D global RMHD, ~220 L_Edd/c^2 | geometrically thick disk, radiation-driven polar outflow (mass flux ~29 % of the net inflow), radiative efficiency ~4.5 %; magnetic-buoyancy advection carries photons out faster than diffusion |
| Sadowski & Narayan 2016, MNRAS 456, 3929 (arXiv:1509.03168) | 3D GRRMHD, supercritical | optically thin, highly super-Eddington polar funnel, but most of the energy emerges farther out in the disk/wind |
| Takeuchi, Ohsuga & Mineshige 2013, PASJ (arXiv:1305.1023) | 2D RMHD, 10 Msun, ~100 L_Edd/c^2, box 514 r_s | clumps above ~250 r_s, size ~10 r_s, tau ~ 1, rho_cl/rho_amb ~ 100, covering factor ~0.3, slightly elongated along the outflow; Rayleigh-Taylor primary; T_gas ~ T_rad inside clumps |
| Kobayashi et al. 2018, ApJ (arXiv:1802.00567) | 3D RHD, 10 Msun, ~100 L_Edd/c^2, R 60-1000 r_s | photosphere at a few hundred r_s; clumps above it are torn sheets ~30 r_s thick radially, up to hundreds of r_s long in angle, sheet spacing 50-150 r_s, tau a few, sub-Keplerian rotation; RT plus radiation-hydro instability; seconds-scale variability for stellar masses |

## What this means for the renderer

1. The clouds are a wind phenomenon at 10^2-10^3 r_s, outside the
   strong-lensing region (r < ~20 r_s) the current frames focus on.  Near the
   hole the super-Eddington flow is a thick, optically thick torus with a
   polar funnel: at most inclinations the shadow is hidden behind the wind
   photosphere; it is visible only down the funnel.
2. The photosphere is electron-scattering dominated.  The volume transfer is
   emission/absorption only, so a clumpy-wind route needs a scattering source
   function (at least a two-stream or mean-intensity approximation),
   otherwise tau ~ 1 clumps would be rendered as thermal emitters with the
   wrong colour and limb behaviour.
3. Two routes, in order of scientific weight:
   - **Simulation data**: ray-trace a published super-Eddington GRRMHD/RMHD
     snapshot through the existing HDF5 GRMHD route (density, T_gas, T_rad,
     velocity).  Physics is then the simulation's; the renderer adds GR
     transfer.  Needs public data (to check) and the scattering source.
   - **Calibrated emulator**: a parametric thick-torus + clumpy-wind model
     whose statistics are matched to the numbers above (onset radius, clump
     size and shape, tau, contrast, covering factor, rotation), filed in the
     ledger like mri-eddy v2.  Faster, but every statistic is a calibration
     target with 2D/3D disagreements already visible (10 vs 30 r_s).
4. The other physical regime with visible 3D structure is the optically thin
   hot flow (RIAF, EHT-like), already served by the GRMHD route.

Open checks before any design: public availability of super-Eddington
snapshots; Kobayashi 2018 filling factor (reported only in a summary, not
verified); clump emission spectra.
