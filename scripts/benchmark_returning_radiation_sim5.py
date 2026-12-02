#!/usr/bin/env python3
"""Cross-check returning-radiation rays against the independent SIM5 library."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_sim5")
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
SIM5_GITHUB_SOURCE_ARCHIVE_SHA256 = "104eb6955c0fd3e1c12b41edc60ffd16b731ae8ba22cc0f9eaad02b5ed7888dd"
SIM5_LOCAL_GIT_ARCHIVE_SHA256 = "ad78cc7443f164e140f7c4e37b12aadfa1baa7d76ea755928d288e5cec7669d4"

C_SOURCE = r'''
#include <math.h>
#include <stdio.h>
#include "src/sim5lib.h"

static void run(double a, double r0, double alpha, double beta) {
    sim5metric metric; sim5tetrad tetrad;
    double local[4] = {1.0, sin(alpha)*cos(beta), cos(alpha), sin(alpha)*sin(beta)};
    double k[4];
    kerr_metric(a, r0, 0.0, &metric);
    tetrad_azimuthal(&metric, 1.0/(pow(r0,1.5)+a), &tetrad);
    on2bl(local, k, &tetrad);
    geodesic gd; int err=0;
    int ppc = k[1] < 0.0 ? 0 : 1;
    if (!geodesic_init_src(a,r0,0.0,k,ppc,&gd,&err)) {
        printf("%.8f %.8f %.8f %.8f unsupported nan %d\n",a,r0,alpha,beta,err); return;
    }
    double P=geodesic_P_int(&gd,r0,ppc), r=r0, m=0.0;
    double reconstructed[4]; geodesic_momentum(&gd,P,r,m,reconstructed);
    double direction = (k[1]*reconstructed[1] < 0.0) ? -1.0 : 1.0;
    if (fabs(k[1]) < 1e-12 && k[2]*reconstructed[2] < 0.0) direction = -1.0;
    double prevm=0.0, prevr=r0; int left=0, status=1;
    double rh=1.0+sqrt(1.0-a*a), escape=54.0;
    for (int i=0;i<200000;i++) {
        prevm=m; prevr=r;
        geodesic_follow(&gd,direction*0.002,&P,&r,&m,&status);
        if (!isfinite(r)||!isfinite(m)) {
            printf("%.8f %.8f %.8f %.8f unsupported nan 99\n",a,r0,alpha,beta); return;
        }
        if (r<=rh*1.001) {
            printf("%.8f %.8f %.8f %.8f captured %.12g 0\n",a,r0,alpha,beta,r); return;
        }
        if (fabs(m)>sin(0.05)) left=1;
        if (left && prevm!=0.0 && ((prevm<0)!=(m<0))) {
            double frac=fabs(prevm)/(fabs(prevm)+fabs(m));
            double rland=prevr+(r-prevr)*frac;
            if (rland>=rh*1.001 && rland<=40.0) {
                printf("%.8f %.8f %.8f %.8f returned %.12g 0\n",a,r0,alpha,beta,rland); return;
            }
        }
        if (r>=escape && direction*k[1]>=0.0) {
            printf("%.8f %.8f %.8f %.8f escaped %.12g 0\n",a,r0,alpha,beta,r); return;
        }
        double kk[4]; geodesic_momentum(&gd,P,r,m,kk); for(int j=0;j<4;j++) k[j]=kk[j];
        if (!status) {
            if (r<=rh*1.01) printf("%.8f %.8f %.8f %.8f captured %.12g 0\n",a,r0,alpha,beta,r);
            else printf("%.8f %.8f %.8f %.8f escaped %.12g 0\n",a,r0,alpha,beta,r);
            return;
        }
    }
    printf("%.8f %.8f %.8f %.8f unsupported %.12g 98\n",a,r0,alpha,beta,r);
}

int main(void) {
    double spins[]={0.5,0.9,0.99}, factors[]={1.1,1.5,3.0};
    double alphas[]={0.7,1.1,1.35}, betas[]={0.2,0.9,1.7,2.6,3.4,4.3,5.2};
    for(int s=0;s<3;s++) for(int rr=0;rr<3;rr++) for(int x=0;x<3;x++) for(int b=0;b<7;b++)
        run(spins[s],r_ms(spins[s])*factors[rr],alphas[x],betas[b]);
    return 0;
}
'''

SWIFT_SOURCE = r'''
import Foundation
let spins = [0.5, 0.9, 0.99], factors = [1.1, 1.5, 3.0]
let alphas = [0.7, 1.1, 1.35], betas = [0.2, 0.9, 1.7, 2.6, 3.4, 4.3, 5.2]
for a in spins { for factor in factors {
    let r = diskKerrISCOM(a) * factor
    let emitter = ReturningRadiation.EmitterFrame(r: r, a: a)
    for alpha in alphas { for beta in betas {
        let mom = emitter.photon(alpha: alpha, beta: beta,
            cosA: cos(alpha), sinA: sin(alpha), up: true)
        let rh = ReturningRadiation.horizonRadius(a)
        let result = ReturningRadiation.integrate(a: a, rHorizon: rh,
            rIn: rh * 1.001, rOut: 40.0, r0: r,
            E: mom.E, L: mom.L, pr0: mom.pr, ptheta0: mom.ptheta, up: true)
        print(String(format: "%.8f %.8f %.8f %.8f %@ %.12g 0",
            a, r, alpha, beta, String(describing: result.kind), result.rLand))
    }}
}}
'''

MINIMAL_SIM5 = r'''
#include "src/sim5lib.h"
#include "src/mt19937/mt19937.c"
#include "src/sim5math.c"
#include "src/sim5utils.c"
#include "src/sim5integration.c"
#include "src/sim5interpolation.c"
#include "src/sim5distributions.c"
#include "src/sim5roots.c"
#include "src/sim5elliptic.c"
#include "src/sim5polyroots.c"
#include "src/sim5kerr.c"
#include "src/sim5kerr-geod.c"
'''


def run(
    command: list[str],
    cwd: Path,
    *,
    capture: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, env=env or os.environ.copy(), check=True, text=True, capture_output=capture)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_pinned_sim5(sim5: Path) -> dict[str, object]:
    if not sim5.exists():
        run(["git", "clone", "--no-checkout", SIM5_URL, str(sim5)], ROOT)
        run(["git", "checkout", "--detach", SIM5_COMMIT], sim5)
    if not (sim5 / ".git").is_dir():
        raise RuntimeError(f"SIM5 path is not a git checkout: {sim5}")
    commit = run(["git", "rev-parse", "HEAD"], sim5, capture=True).stdout.strip()
    if commit != SIM5_COMMIT:
        raise RuntimeError(
            f"SIM5 checkout is {commit}, expected pinned {SIM5_COMMIT}; refusing to mutate it"
        )
    tracked_status = run(
        ["git", "status", "--porcelain", "--untracked-files=no"], sim5, capture=True
    ).stdout.strip()
    if tracked_status:
        raise RuntimeError("pinned SIM5 checkout has tracked modifications; refusing benchmark")
    archive = subprocess.run(
        ["git", "archive", "--format=tar", SIM5_COMMIT],
        cwd=sim5,
        check=True,
        capture_output=True,
    ).stdout
    archive_hash = hashlib.sha256(archive).hexdigest()
    if archive_hash != SIM5_LOCAL_GIT_ARCHIVE_SHA256:
        raise RuntimeError(
            f"SIM5 git-archive SHA-256 {archive_hash} != pinned {SIM5_LOCAL_GIT_ARCHIVE_SHA256}"
        )
    return {
        "remote": run(["git", "remote", "get-url", "origin"], sim5, capture=True).stdout.strip(),
        "commit": commit,
        "sourceArchiveSHA256": archive_hash,
        "sourceArchivePinned": True,
        "documentedGitHubSourceArchiveSHA256": SIM5_GITHUB_SOURCE_ARCHIVE_SHA256,
        "trackedSourcePristine": True,
    }


def parse_rows(text: str) -> list[dict[str, object]]:
    rows = []
    for line in text.splitlines():
        fields = line.split()
        rows.append({
            "spin": float(fields[0]), "radius": float(fields[1]),
            "alpha": float(fields[2]), "beta": float(fields[3]),
            "outcome": fields[4], "resultRadius": float(fields[5]),
            "code": int(fields[6]),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5)
    args = parser.parse_args()
    sim5 = args.sim5_root
    sim5_provenance = ensure_pinned_sim5(sim5)
    OUT.mkdir(parents=True, exist_ok=True)
    (sim5 / "src/sim5config.h").write_text((sim5 / "src/sim5config.h.default").read_text())
    minimal = OUT / "sim5_geodesic_only.c"
    c_harness = OUT / "sim5_harness.c"
    swift_harness = OUT / "main.swift"
    minimal.write_text(MINIMAL_SIM5, encoding="utf-8")
    c_harness.write_text(C_SOURCE, encoding="utf-8")
    swift_harness.write_text(SWIFT_SOURCE, encoding="utf-8")
    sim5_object = OUT / "sim5_geodesic_only.o"
    c_binary = OUT / "sim5_harness"
    swift_binary = OUT / "swift_harness"
    run(["clang", "-O3", "-std=gnu11", "-fgnu89-inline", "-I", str(sim5),
         "-I", str(sim5 / "src"), "-c", str(minimal), "-o", str(sim5_object)], ROOT)
    run(["clang", "-O3", "-I", str(sim5), "-I", str(sim5 / "src"),
         str(c_harness), str(sim5_object), "-lm", "-o", str(c_binary)], ROOT)
    swift_prefix, swift_env = swift_compile_prefix()
    run(swift_prefix + [str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
         str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"), str(swift_harness),
         "-O", "-o", str(swift_binary)], ROOT, env=swift_env)
    sim5_run = run([str(c_binary)], ROOT, capture=True)
    swift_run = run([str(swift_binary)], ROOT, capture=True)
    sim5_rows, swift_rows = parse_rows(sim5_run.stdout), parse_rows(swift_run.stdout)
    if len(sim5_rows) != len(swift_rows):
        raise RuntimeError("row-count mismatch")
    supported = [(a, b) for a, b in zip(sim5_rows, swift_rows) if a["outcome"] != "unsupported"]
    classification_matches = sum(a["outcome"] == b["outcome"] for a, b in supported)
    returned = [(a, b) for a, b in supported if a["outcome"] == b["outcome"] == "returned"]
    landing_errors = [
        abs(float(a["resultRadius"]) - float(b["resultRadius"])) / max(abs(float(a["resultRadius"])), 1.0)
        for a, b in returned
    ]
    commit = str(sim5_provenance["commit"])
    passed = (
        len(supported) >= 180 and classification_matches == len(supported)
        and len(returned) >= 30 and max(landing_errors, default=1.0) < 2.0e-5
    )
    report = {
        "executed": True, "passed": passed, "sim5Commit": commit,
        "sim5Provenance": sim5_provenance,
        "compiledSIM5HarnessSHA256": sha256_file(c_binary),
        "compiledSwiftHarnessSHA256": sha256_file(swift_binary),
        "cHarnessSHA256": sha256_file(c_harness),
        "swiftHarnessSHA256": sha256_file(swift_harness),
        "totalRays": len(sim5_rows), "sim5SupportedRays": len(supported),
        "sim5UnsupportedBoundRays": len(sim5_rows) - len(supported),
        "classificationMatches": classification_matches,
        "returnedRayPairs": len(returned),
        "maxLandingRadiusRelativeError": max(landing_errors, default=None),
        "note": (
            "SIM5 does not implement GEOD_TYPE_RR_BH position inversion; those "
            "explicitly reported rays are excluded, not counted as matches. "
            "SIM5 geodesic_follow also terminates inward trajectories at "
            "1.01*r_+, so capture agreement is a terminal-trajectory "
            "classification check, not an independent exact-horizon event "
            "location benchmark. Landing-radius agreement is scored only for "
            "returned ray pairs."
        ),
    }
    report_path = OUT / "sim5_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
