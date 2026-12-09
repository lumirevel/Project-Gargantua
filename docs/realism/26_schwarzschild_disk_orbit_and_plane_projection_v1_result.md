# Schwarzschild disk orbit sense and plane projection v1: result (doc 26)

Status: **PASS** (2026-12-09), S-G1 to S-G7.  S-G6 first could not run (the
SIM5 checkout under `/private/tmp` had lost its git objects); with the
user's approval SIM5 was re-cloned at its pin 0234bfb into
`~/bh_toolchain/sim5` (symlinked at the default path) and S-G6 was run.  Contract: c5366fc.  Implementation:
46c99db (A, orbit sense), 4124698 (B, projection), validator b773ec2.
Products: `/private/tmp/bh_ks/dd_orbit26` (b773ec2) and
`/private/tmp/bh_ks/dd_regime` (fe13602 renderer sources).  Report:
`/private/tmp/bh_ks/orbit/val1/report.json` (scratch).

## Results

| gate | result | detail |
| --- | --- | --- |
| S-G1 | PASS | roll 0: a = 1e-4, 1e-3, 1e-2 relL1 3.79e-5, 4.52e-4, 4.04e-3 (limits 1e-4, 1e-3, 1e-2); a = -1e-4 unmirrored 3.91e-5; roll 20: a = 1e-4, 1e-3 3.11e-5, 4.49e-4; increasing with a on both cameras |
| S-G2 | PASS | relL1 1.3e-10 against the mirrored parent image, coverage diff 0 |
| S-G3 | PASS | thick vs thin mean g per band and half: worst relative difference 1.0e-3 (limit 0.01); left/right asymmetry 46 %, 34 %, 21 % at r/r_s 3.1-3.5, 5-6, 10-12 (limit 10 %) |
| S-G4 | PASS | corr(g inside ISCO, g outside) over 24 phi bins +0.997 (parent -0.981) |
| S-G5 | PASS | Kerr KS a = 0.8 and the T3 command: HDR byte-identical; Kerr BL thick a = 0.5: both fail closed with the same 37,773 step-limit rays |
| S-G6 | PASS | Gyoto/SIM5 `--full-compare` on the 624925c product (rebuilt after a reboot wiped `/private/tmp`): status PASS-SCOPED-FAIL-PROMOTION, all 14 comparison gates pass (719 s) |
| S-G7 | PASS | diff touches only the seven Metal files, the benchmark script, the validator and docs |

S-G6 control (not a gate): the same benchmark with the new +phi emitter run
against the parent product (fe13602 sources, benchmark sign edit applied in a
scratch checkout) fails exactly the two g/mu gates
(`fine_terminal_radius_g_mu_passed`, `fixed_24x16_direct_fixture_passed`);
every other gate passes.  The external check therefore resolves the orbit
sense.

## What this shows

- Kerr converges to Schwarzschild as a -> 0 on two cameras, at a rate
  proportional to a, with no mirroring.  Before A the bright side was on
  the other side (relL1 0.46).
- The new thin Schwarzschild image is exactly the old one mirrored: only
  the orbit sense changed there.
- Thick Schwarzschild g now carries the Doppler asymmetry and matches the
  thin lane's g to 0.1 %; before B every thick hit had the same g on both
  sides of the hole.  The g pattern is continuous across the ISCO.
- Kerr routes are unchanged.
- Gyoto (independent code) agrees with the new orbit sense, and rejects it on
  the old renderer.

## Not shown / remaining risks

- B's off-equator part (precision and GRMHD Schwarzschild volumes) is not
  scored: the probe camera fails closed on the parent and the new product
  alike (2,192 step-limit rays), and thick hits lie within |z|/r <= 1 %.
- Every stored Schwarzschild baseline changes (mirror for thin, new Doppler
  asymmetry for thick/volume).

## Found on the way (not changed)

- `--disk-mode thick --tile-size 64 --collisions-out` causes a GPU address
  fault on the parent product too; the default tile size works.
- Schwarzschild `--disk-mode precision` and Kerr `--disk-mode thick` (KS
  default and BL) fail closed with step-limit rays at the A0 camera.
