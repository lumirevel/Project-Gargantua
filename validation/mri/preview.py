"""Progress preview: latest surface cooling-flux map per seed + stress history."""
import sys, glob, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fluxmap
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
R = '/private/tmp/bh_mri/prod32'; out = sys.argv[1]
seeds = [1, 2, 3, 4]
fig = plt.figure(figsize=(13, 7.2))
gs = fig.add_gridspec(2, 5, height_ratios=[3, 1.25], hspace=0.35)
latest = 0.0
for k, s in enumerate(seeds):
    ax = fig.add_subplot(gs[0, k])
    files = sorted(glob.glob(f'{R}/s{s}/sb.block0.out2.*.vtk'))
    if not files: ax.set_axis_off(); continue
    t, c, F = fluxmap.flux_map(files[-1])
    orb = t / (2 * np.pi); latest = max(latest, orb)
    m = F.mean()
    if m > 0:
        ln = np.log(np.maximum(F / m, 1e-3)); sd = np.log(np.maximum(F / m, 1e-4)).std()
    else:
        ln = np.zeros_like(F); sd = 0.0
    im = ax.imshow(ln, origin='lower', cmap='inferno', vmin=-2, vmax=1.2, extent=[-1, 1, -2, 2], interpolation='bicubic')
    ax.set_title(f'box {s}  orbit {orb:.2f}\nsd(ln F)={sd:.2f}', fontsize=10)
    ax.set_xlabel('x/H (radial)')
    if k == 0: ax.set_ylabel('y/H (rotation)')
cax = fig.add_subplot(gs[0, 4]); cax.set_axis_off(); fig.colorbar(im, ax=cax, fraction=0.5, label='ln(F/<F>)')
ax = fig.add_subplot(gs[1, :])
for s in seeds:
    try:
        h = np.loadtxt(f'{R}/s{s}/sb.hst')
        ax.semilogy(h[:, 0] / (2 * np.pi), np.maximum(h[:, 13], 1e-12), lw=1, label=f'box {s}')
    except Exception:
        pass
ax.set_xlabel('orbits'); ax.set_ylabel('Maxwell stress -BxBy'); ax.set_xlim(0, 20); ax.legend(fontsize=8, ncol=4); ax.grid(alpha=0.3)
fig.suptitle('Shearing-box production (32 cells/H): surface cooling flux, latest snapshot per box', fontsize=12)
fig.savefig(out, dpi=100, bbox_inches='tight')
print(f'{latest:.2f}')
