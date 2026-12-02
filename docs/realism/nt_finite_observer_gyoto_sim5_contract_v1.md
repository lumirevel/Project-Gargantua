# Finite-observer NT / Gyoto / SIM5 benchmark contract v1

Status: executable, scoped, fail closed. This contract does not authorize an
NT-1, whole-renderer, or scientific promotion.

## Claim boundary

This benchmark tests one deliberately narrow configuration:

- Schwarzschild spacetime in Boyer-Lindquist coordinates, \(G=c=M=1\);
- a static observer at
  \((r,\theta,\phi)=(100M,\pi/4,-\pi/2)\);
- a zero-thickness, zero-torque Page-Thorne disk on the open annulus
  \(6M<r<80M\);
- circular source motion, no plunge emission, returning radiation, texture,
  clouds, ray bundle, observer motion, motion blur, or background;
- a single instantaneous fast-light event;
- a \(10\,M_\odot\) black hole, \(\dot m=0.1\),
  \(\eta=1-\sqrt{8/9}\), and \(f_{\rm col}=1\).

It does not test Kerr spin, a moving or finite-aperture observer, slow light,
returning radiation, disk thickness, atmosphere transfer, GRMHD, polarization,
or the camera/interpreter. A positive result therefore means only that the
production collision64 route agrees with the declared external calculation in
this corpus.

## Independent responsibilities

The external stack is split so that no external component owns the complete
answer.

Gyoto owns the finite-observer Schwarzschild null trajectory, the earliest
disk/capture-certificate/escape event, and the disk-hit values \(r/M\), \(g\),
and \(\mu_{\rm emit}\). The exact official checkout is:

- repository: `https://github.com/gyoto/Gyoto.git`
- commit: `cedb8e5e77f2ae7e39cdec131e49ce9a71897f99`
- raw `git archive --format=tar` SHA-256:
  `360563a80b03f68537d581e0cdec770c1adae5075864f79dba20b60716c575b0`

The validator also verifies the pinned Git-object hashes listed in the JSON
contract before compiling its public-API harness.

SIM5 owns the one-face Page-Thorne fluid-comoving flux at each individual
Gyoto hit radius. The exact official checkout is:

- repository: `https://github.com/mbursa/sim5.git`
- commit: `0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3`
- raw `git archive --format=tar` SHA-256:
  `ad78cc7443f164e140f7c4e37b12aadfa1baa7d76ea755928d288e5cec7669d4`

No radial lookup table or interpolation is permitted. The harness compiles the
exact pinned `disk_nt_flux` function with the admitted inner radius set to
exactly \(6M\).

The current run records the hashes of the linked Gyoto objects and libraries,
but does not rebuild the entire Gyoto installation from the pin in a
content-addressed toolchain. This is an explicit promotion blocker even when
the scoped numerical comparison passes.

## Production identity

`--full-compare` accepts only an adjacent:

1. `Blackhole` executable,
2. `default.metallib`, and
3. `renderer_product_pair_v1.json`.

The caller must predeclare all three SHA-256 values. The validator requires
safe-precise Metal, a passing packed-ABI query, and byte-exact agreement
between the current `renderer_product_pair_inputs.xcfilelist` aggregate, the
adjacent manifest, and the runtime build contract. It repeats those checks
after all renders and removes any inherited `BH_METALLIB_PATH` override from
the renderer environment.

## Frozen corpus

The pinhole screen has a 90-degree horizontal field of view and roll zero. For
pixel \((x,y)\), the Gyoto local screen direction is

\[
\hat n =
\operatorname{normalize}\left(
x+\tfrac12-\tfrac{W}{2},
y+\tfrac12-\tfrac{H}{2},
-\frac{W}{2\tan(\mathrm{FOV}/2)}
\right).
\]

The production integrator ladder is \(12\times8\) at
\(h/M=(0.04,0.02,0.01)\). The spatial pixel-quadrature ladder is
\((48\times32,96\times64,192\times128)\) at \(h/M=0.01\). These are
uniform center-ray grids; no edge mask, Richardson correction, or inferred
subpixel coverage is used. The higher ladder is necessary because the
zero-thickness disk image has a discontinuous hit-mask boundary. The original
\(24\times16,h/M=0.01\) direct terminal/radius/redshift/angle and
absolute-spectrum comparison remains a separate frozen run, so improving the
spatial integral cannot silently replace its ray corpus.

The \(192\times128\) fine grid owns the scored terminal/radius/\(g\)/\(\mu\),
absolute-spectrum, and GL4-to-GL8 comparisons. The retained \(24\times16\)
values are repeated as an additional reproducibility fixture, not substituted
for the fine result.

Gyoto uses all the same screen grids and step ladders, an escape surface at
\(100.01M\), a capture-certificate surface at \(2.1M\), and a past-time cap of
\(-400M\). Unresolved terminals are forbidden. High-resolution Gyoto rasters
may be split into contiguous batches processed by independent copies of the
same pinned harness. Outputs are concatenated in original raster order;
parallel execution changes wall time only.

The certificate surface is outside Gyoto's Boyer-Lindquist coordinate
integration cutoff and strictly inside the Schwarzschild photon sphere at
\(3M\). An inward null ray that crosses it has no outer radial turning point,
so capture classification is topological; \(2.1M\) is not presented as the
mathematical horizon or as the renderer's deeper numerical excision surface.

A separate \(1\times1\) central-ray probe at \(h/M=0.01\) must cross the
declared inward capture certificate and terminate as capture (terminal 2) in
both production and Gyoto. This prevents a hit/escape-only image corpus from
claiming that capture classification was tested. It is not a horizon event or
a horizon-crossing validation.

The zero-thickness geometry rejects
\(\lvert\cos\theta_{\rm obs}\rvert<10^{-12}\) before integration. Preparation
executes an explicit coplanar rejection case. Its disk-hit smoke uses nonzero
angular momentum and checks the signed circular-orbit contraction against an
independent Schwarzschild oracle, so changing the emitter rotation sign no
longer survives preparation.

Finally, a production-only \(384\times256,h/M=0.01\) validity guard requires
all 98,304 rays to end in terminals 1, 2, or 3 with valid source records. It is
not used to tune or normalize the \(192\times128\) spectrum. A failure blocks
the scoped result and is retained even if the lower three-grid flux integral
meets 0.2 percent.

The collision radius is decoded as

\[
r/M = 2\,\texttt{emit\_r\_norm},
\]

because collision64 stores this coordinate in Schwarzschild-radius units. It
is independently checked against `v_disk.y / observerRgMeters`.

The energy grid has 65 logarithmic edges from 0.1 to 10 keV, defining 64 bins.
No parameter, normalization, peak, distance, or spectral correction may be fit
after execution.

## Radiometry

The SIM5 one-face flux is tapered only by the same declared outer-edge window:

\[
F(r)=F_{\rm SIM5}(r)
\left[1-\operatorname{smoothstep}
\left(0.80,1.00,\frac{r-r_{\rm in}}{r_{\rm out}-r_{\rm in}}\right)\right],
\qquad
T_{\rm eff}=(F/\sigma_{\rm SB})^{1/4}.
\]

The limb law is

\[
L(\mu)=0.5+0.75\mu,
\qquad
2\int_0^1 \mu L(\mu)\,d\mu=1.
\]

For each hit pixel, the observed photon specific intensity is evaluated using
\(T_{\rm obs}=g f_{\rm col}T_{\rm eff}\), multiplied by
\(f_{\rm col}^{-4}L(\mu_{\rm emit})\), and then by the exact rectangular pixel
solid angle. This is the finite-observer flux; no infinity or post-hoc
\(D^{-2}\) rescaling is applied.

Each bin reports photon flux per unit keV. Gauss-Legendre order 4 is scored and
order 8 is an independent quadrature audit. Integrated photon and energy flux
use the bin quadrature itself, not center-energy multiplication. A bolometric
pixel map is recorded only as a no-fit diagnostic and is not a hidden scoring
or normalization surface.

The production and external spectra are both derived from collision primitives
by the validator's same binary64 Planck/limb/solid-angle routine. The benchmark
therefore independently checks Gyoto/SIM5 against the production collision
fields; it does not independently check that common radiometry routine or the
renderer spectral shader. Reports keep
`productionRendererSpectrumCompared=false` and use
`productionCollisionDerivedSpectrumCompared` for the narrower statement.

## Hard gates

| Observable | Limit |
| --- | ---: |
| Terminal mismatch count | 0 |
| Hit-mask mismatch count | 0 |
| Maximum hit-radius absolute error | \(0.003M\) |
| Maximum \(g\)-factor relative error | \(5\times10^{-4}\) |
| Maximum \(\mu_{\rm emit}\) absolute error | \(5\times10^{-4}\) |
| Maximum significant-bin spectrum relative error | \(5\times10^{-3}\) |
| Integrated photon-flux relative error | \(2\times10^{-3}\) |
| Integrated energy-flux relative error | \(2\times10^{-3}\) |
| Production/external integrator medium-to-fine change | \(10^{-3}\) each |
| Production/external pixel medium-to-fine change | \(2\times10^{-3}\) each |
| GL4-to-GL8 maximum scored relative change | \(10^{-7}\) |

Spectrum bins below \(10^{-8}\) of the external peak are excluded only from
the per-bin relative maximum. They remain included in both integrated fluxes.

The required mutation controls must reject a perturbed spectrum, fitted
normalization, unnormalized limb law, removed outer taper, mutated terminal
class, emitter-orbit sign reversal, and fractional integer fields in the
Gyoto protocol. The canonical JSON contract digest is compiled into the
validator, so changing material fields such as the observer screen,
temperature policy, intensity equation, or excluded domain also fails.

## Result semantics

- `PASS-SCOPED-FAIL-PROMOTION`: every predeclared gate passed, but the claim
  remains limited to this corpus and the signed promotion workflow remains
  closed.
- `BLOCKED-CONVERGENCE-FAIL-PROMOTION`: the programs executed and the report is
  useful, but at least one predeclared integrator or pixel ladder did not meet
  its fine-change limit.
- `BLOCKED-HIGH-RES-PRODUCTION-VALIDITY-FAIL-PROMOTION`: both external and
  production convergence may be measurable, but the mandatory 384-by-256
  production guard exposed at least one invalid terminal or source record.
- `FAIL-FULL-COMPARISON`: identity, execution, invariant, transfer, spectrum,
  quadrature, or stability failed.

Preparation and self-test success never imply a production comparison. The
JSON report always keeps `nt1PromotionPassed=false`,
`scientificPromotionPassed=false`, and `wholeRendererPromotionAllowed=false`.

Every invocation uses a new current-user-owned mode-`0700` output root.
Existing roots, symlink components, pre-existing scene artifacts, non-regular
artifacts, and multi-link artifacts are rejected. Each renderer scene gets an
exclusive cryptographically random directory. The validator, JSON contract,
and both contract documents are hashed from stable start bytes and rechecked
at the end; the report records a pre-report artifact aggregate. Positive
signing remains closed until the content-addressed execution bundle also
rebuilds Gyoto from its pin, seals dyld dependencies, binds a signed resolved
case, and the renderer echoes the attempt nonce in its metadata.

## Invocation

```text
python scripts/benchmark_nt_finite_observer_gyoto_sim5.py \
  --full-compare \
  --binary /absolute/path/to/Blackhole \
  --expected-binary-sha256 <sha256> \
  --expected-metallib-sha256 <sha256> \
  --expected-pair-manifest-sha256 <sha256> \
  --out-dir /private/tmp/bh_nt_finite_observer_gyoto_sim5_full
```

The authoritative output is
`nt_finite_observer_gyoto_sim5_benchmark.json` in that directory.
