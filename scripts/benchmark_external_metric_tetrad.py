#!/usr/bin/env python3
"""GEO-0 external Kerr metric, tetrad, and invariant benchmark.

This benchmark executes the compiled public APIs of two pinned, pristine
reference implementations:

* SIM5 ``kerr_metric[_contravariant]``, ``r_bh``, ``r_ms``, ``OmegaK``,
  ``tetrad_zamo``, ``tetrad_azimuthal``, and photon-constant routines;
* Gyoto ``Metric::KerrBL`` metric/inverse, stop condition, circular/ZAMO
  velocity, observer tetrad, and ``Worldline`` constant routines.

The external values are compared with analytic Kerr identities, not with a
Python transcription labelled as production.  An existing Release Metal
observer diagnostic can be attached by hash, but it remains a separate grid
and is never represented as a direct external-code equality.

The exact pole and the Boyer--Lindquist horizon are coordinate singularities
and are not sampled.  Three predeclared near-horizon offsets are retained as
stress rows; no row is removed after observing its result.  The strict inverse
identity cap is applied to the separately frozen exterior grid.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_geo0_external_metric_tetrad")
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
DEFAULT_GYOTO_ROOT = Path("/private/tmp/gyoto-cedb8e5e77f2")
DEFAULT_GYOTO_BUILD = Path("/private/tmp/gyoto-build-reference")
DEFAULT_GYOTO_PREFIX = Path("/private/tmp/gyoto-install-reference")
DEFAULT_XERCES_PREFIX = Path("/private/tmp/xerces-install-gyoto")
DEFAULT_EIGEN_ROOT = Path("/private/tmp/eigen-3.4.0-gyoto")
DEFAULT_BOOST_ROOT = Path("/private/tmp/boost_1_85_0")
DEFAULT_PRODUCTION_REPORT = Path(
    "/private/tmp/bh_production_observer_tetrad/production_observer_tetrad_metrics.json"
)

SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
SIM5_STORED_ARCHIVE_SHA256 = (
    "104eb6955c0fd3e1c12b41edc60ffd16b731ae8ba22cc0f9eaad02b5ed7888dd"
)
GYOTO_URL = "https://github.com/gyoto/Gyoto.git"
GYOTO_COMMIT = "cedb8e5e77f2ae7e39cdec131e49ce9a71897f99"
GYOTO_STORED_ARCHIVE_SHA256 = (
    "5e099dc96d58dec5960abbf653f1415adac86098bc327c027be445ac9581e543"
)

# Frozen before execution.  Exact axes and the exact horizon are omitted by
# coordinate-domain definition, not excluded after looking at outputs.
SPINS = (-0.99, -0.9, 0.0, 0.9, 0.99, 0.998)
THETAS = (1.0e-6, 1.0e-3, 0.3, 0.5 * math.pi, math.pi - 0.3, math.pi - 1.0e-3, math.pi - 1.0e-6)
NEAR_HORIZON_OFFSETS = (1.0e-3, 1.0e-6, 1.0e-9)
EXTERIOR_OFFSETS = (0.25, 1.0)
FIXED_EXTERIOR_RADII = (4.0, 10.0, 30.0)
EVENT_OFFSETS = (0.25, 1.0)
EVENT_FIXED_RADII = (10.0,)
CIRCULAR_RADII = (12.0, 30.0)
ORBIT_DIRECTIONS = (-1, 1)  # sign of dphi/dt in the shared BL chart
RAY_DIRECTIONS_RAW = (
    (0.72, -0.31, 0.62),
    (-0.20, 0.88, -0.43),
    (0.05, 0.01, -1.00),
)
ISCO_LEVELS = (
    (16384, 1.0e-6),
    (65536, 1.0e-9),
    (262144, 1.0e-12),
)

HARD_CAPS = {
    "metricScaledAbs": 1.0e-12,
    "inverseMetricScaledAbs": 1.0e-12,
    "inverseIdentityAbs": 1.0e-12,
    "tetradGramAbs": 1.0e-12,
    "nullAbsOverEnergySquared": 1.0e-12,
    "constantScaledAbs": 1.0e-12,
    "horizonAbs": 1.0e-13,
    "iscoAbs": 5.0e-8,
    "iscoRoundoffFloor": 5.0e-10,
    "crossCodeVectorScaledAbs": 2.0e-12,
}


SIM5_MINIMAL = r'''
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
'''


SIM5_HARNESS = r'''
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "src/sim5lib.h"

static void print_metric(const sim5metric *m) {
  double g[4][4] = {{0}};
  g[0][0]=m->g00; g[0][3]=g[3][0]=m->g03;
  g[1][1]=m->g11; g[2][2]=m->g22; g[3][3]=m->g33;
  for (int i=0;i<4;i++) for (int j=0;j<4;j++) printf(" %.17e", g[i][j]);
}

static void print_tetrad_mapped(const sim5tetrad *t) {
  // Shared axes: (u,+r,+theta,+phi). SIM5 e2 points toward -theta.
  for (int mu=0;mu<4;mu++) printf(" %.17e", t->e[0][mu]);
  for (int mu=0;mu<4;mu++) printf(" %.17e", t->e[1][mu]);
  for (int mu=0;mu<4;mu++) printf(" %.17e", -t->e[2][mu]);
  for (int mu=0;mu<4;mu++) printf(" %.17e", t->e[3][mu]);
}

static double circular_energy(double a, double r, int dir) {
  sim5metric m;
  double u[4];
  kerr_metric(a, r, 0.0, &m);
  // OmegaK is the public +phi root.  Reflection (a,phi)->(-a,-phi)
  // supplies the public -phi root without copying a Kerr formula.
  double omega = dir * OmegaK(r, dir*a);
  fourvelocity_azimuthal(omega, &m, u);
  double e = -(m.g00*u[0] + m.g03*u[3]);
  return isfinite(e) ? e : INFINITY;
}

static int locate_isco(double a, int dir, int samples, double tol,
                       double *radius, double *energy) {
  double lo = r_bh(a) + 1e-5, hi = 20.0;
  int best = -1;
  double best_e = INFINITY;
  for (int i=0;i<=samples;i++) {
    double r = lo + (hi-lo)*(double)i/(double)samples;
    double e = circular_energy(a,r,dir);
    if (e < best_e) { best_e=e; best=i; }
  }
  if (best <= 0 || best >= samples || !isfinite(best_e)) return 0;
  // A three-point vertex fit stops at the information scale of the frozen
  // radial mesh.  Iterating a golden search into a double-precision energy
  // floor makes the apparent radius wander even though E has converged.
  double h=(hi-lo)/(double)samples;
  double center=lo+h*(double)best;
  double fm=circular_energy(a,center-h,dir), f0=circular_energy(a,center,dir),
         fp=circular_energy(a,center+h,dir);
  double denominator=fm-2.0*f0+fp;
  if (!(denominator>0.0) || !isfinite(denominator)) return 0;
  double offset=0.5*h*(fm-fp)/denominator;
  if (!isfinite(offset) || fabs(offset)>h) return 0;
  *radius = center+offset;
  *energy = circular_energy(a,*radius,dir);
  return isfinite(*radius) && isfinite(*energy);
}

int main(void) {
  char mode[4];
  int index;
  while (scanf("%3s %d", mode, &index)==2) {
    if (!strcmp(mode,"M")) {
      double a,r,theta; if (scanf("%lf %lf %lf",&a,&r,&theta)!=3) return 11;
      sim5metric g,gu;
      kerr_metric(a,r,cos(theta),&g);
      kerr_metric_contravariant(a,r,cos(theta),&gu);
      printf("M %d %.17e %.17e %.17e",index,a,r,theta);
      print_metric(&g); print_metric(&gu);
      printf(" %.17e %.17e\n",r_bh(a),r_ms(a));
    } else if (!strcmp(mode,"E")) {
      double a,r,theta,nr,nth,nphi;
      if (scanf("%lf %lf %lf %lf %lf %lf",&a,&r,&theta,&nr,&nth,&nphi)!=6) return 12;
      sim5metric g; sim5tetrad t;
      kerr_metric(a,r,cos(theta),&g); tetrad_zamo(&g,&t);
      double k[4];
      for (int mu=0;mu<4;mu++)
        k[mu]=t.e[0][mu]+nr*t.e[1][mu]-nth*t.e[2][mu]+nphi*t.e[3][mu];
      double kc[4]; vector_covariant(k,kc,&g);
      double lambda=NAN,eta=NAN;
      photon_motion_constants(a,r,cos(theta),k,&lambda,&eta);
      double E=-kc[0],L=kc[3],Qapi=eta*E*E,Qdirect=photon_carter_const(k,&g);
      printf("E %d %.17e %.17e %.17e %.17e %.17e %.17e",index,a,r,theta,nr,nth,nphi);
      for (int mu=0;mu<4;mu++) printf(" %.17e",t.e[0][mu]);
      print_tetrad_mapped(&t);
      for (int mu=0;mu<4;mu++) printf(" %.17e",k[mu]);
      printf(" %.17e %.17e %.17e %.17e %.17e %.17e %.17e\n",
             dotprod(k,k,&g),E,L,Qapi,Qdirect,lambda,eta);
    } else if (!strcmp(mode,"C")) {
      double a,r; int dir; if (scanf("%lf %lf %d",&a,&r,&dir)!=3) return 13;
      sim5metric g; sim5tetrad t;
      kerr_metric(a,r,0.0,&g);
      double omega=dir*OmegaK(r,dir*a);
      tetrad_azimuthal(&g,omega,&t);
      printf("C %d %.17e %.17e %d %.17e",index,a,r,dir,omega);
      print_tetrad_mapped(&t); printf("\n");
    } else if (!strcmp(mode,"I")) {
      double a,tol; int dir,samples;
      if (scanf("%lf %d %d %lf",&a,&dir,&samples,&tol)!=4) return 14;
      double radius=NAN,energy=NAN;
      int ok=locate_isco(a,dir,samples,tol,&radius,&energy);
      printf("I %d %.17e %d %d %.17e %d %.17e %.17e %.17e %.17e\n",
             index,a,dir,samples,tol,ok,radius,energy,r_bh(a),r_ms(a));
    } else return 15;
  }
  return 0;
}
'''


GYOTO_HARNESS = r'''
#include <GyotoKerrBL.h>
#include <GyotoPhoton.h>
#include <GyotoWorldline.h>
#include <cmath>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <limits>
#include <string>

static double horizon(Gyoto::Metric::KerrBL &metric) {
  metric.horizonSecurity(0.0);
  double lo=0.5,hi=3.0,coord[8]={0};
  for (int i=0;i<200;i++) {
    double mid=0.5*(lo+hi); coord[1]=mid; coord[2]=M_PI*0.5;
    if (metric.isStopCondition(coord)) lo=mid; else hi=mid;
  }
  return hi;
}

static void mapped_tetrad(Gyoto::Metric::KerrBL &metric, const double pos[4],
                          double u[4], double e[4][4]) {
  double s1[4],s2[4],s3[4]; metric.observerTetrad(pos,u,s1,s2,s3);
  for (int mu=0;mu<4;mu++) {
    e[0][mu]=u[mu]; e[1][mu]=-s3[mu];
    e[2][mu]=-s2[mu]; e[3][mu]=-s1[mu];
  }
}

static double circular_energy(Gyoto::Metric::KerrBL &metric,double r,int dir) {
  double pos[4]={0,r,M_PI*0.5,0},u[4],g[4][4];
  metric.circularVelocity(pos,u,(double)dir); metric.gmunu(g,pos);
  double norm=metric.ScalarProd(pos,u,u);
  if (!(u[0]>0.0) || !std::isfinite(norm) || std::abs(norm+1.0)>1e-10)
    return std::numeric_limits<double>::infinity();
  double e=-(g[0][0]*u[0]+g[0][3]*u[3]);
  return (std::isfinite(e)&&e>0.0)?e:std::numeric_limits<double>::infinity();
}

static int locate_isco(Gyoto::Metric::KerrBL &metric,int dir,int samples,double tol,
                       double *radius,double *energy) {
  double lo=horizon(metric)+1e-5,hi=20.0,best_e=std::numeric_limits<double>::infinity();
  int best=-1;
  for (int i=0;i<=samples;i++) {
    double r=lo+(hi-lo)*(double(i)/double(samples));
    double e=circular_energy(metric,r,dir);
    if (e<best_e) {best_e=e;best=i;}
  }
  if (best<=0 || best>=samples || !std::isfinite(best_e)) return 0;
  double h=(hi-lo)/double(samples),center=lo+h*double(best);
  double fm=circular_energy(metric,center-h,dir),f0=circular_energy(metric,center,dir),
         fp=circular_energy(metric,center+h,dir);
  double denominator=fm-2.0*f0+fp;
  if (!(denominator>0.0)||!std::isfinite(denominator)) return 0;
  double offset=0.5*h*(fm-fp)/denominator;
  if (!std::isfinite(offset)||std::abs(offset)>h) return 0;
  *radius=center+offset; *energy=circular_energy(metric,*radius,dir);
  return std::isfinite(*radius)&&std::isfinite(*energy);
}

int main() {
  std::ios::sync_with_stdio(false); std::cin.tie(nullptr);
  std::cout<<std::scientific<<std::setprecision(17);
  std::string mode; int index;
  while (std::cin>>mode>>index) {
    if (mode=="M") {
      double a,r,theta; std::cin>>a>>r>>theta;
      Gyoto::Metric::KerrBL metric; metric.spin(a);
      // SIM5's public chart input is mu=cos(theta). Canonicalize Gyoto to the
      // same representable event so near-pole rows compare one physical point.
      theta=std::acos(std::cos(theta));
      double pos[4]={0,r,theta,0},g[4][4],gu[4][4];
      metric.gmunu(g,pos); metric.gmunu_up(gu,pos);
      std::cout<<"M "<<index<<' '<<a<<' '<<r<<' '<<theta;
      for (auto &row:g) for (double value:row) std::cout<<' '<<value;
      for (auto &row:gu) for (double value:row) std::cout<<' '<<value;
      std::cout<<' '<<horizon(metric)<<' '<<metric.getRms()<<'\n';
    } else if (mode=="E") {
      double a,r,theta,nr,nth,nphi; std::cin>>a>>r>>theta>>nr>>nth>>nphi;
      Gyoto::Metric::KerrBL metric; metric.spin(a);
      theta=std::acos(std::cos(theta));
      double pos[4]={0,r,theta,0},g[4][4],u[4],e[4][4],k[4],kc[4]={0};
      metric.gmunu(g,pos); metric.zamoVelocity(pos,u); mapped_tetrad(metric,pos,u,e);
      for (int mu=0;mu<4;mu++) k[mu]=e[0][mu]+nr*e[1][mu]+nth*e[2][mu]+nphi*e[3][mu];
      for (int mu=0;mu<4;mu++) for (int nu=0;nu<4;nu++) kc[mu]+=g[mu][nu]*k[nu];
      double coord[8]; for(int mu=0;mu<4;mu++){coord[mu]=pos[mu];coord[mu+4]=k[mu];}
      Gyoto::Photon line; metric.setParticleProperties(&line,coord); const double *cst=line.getCst();
      if (!cst) return 23;
      double E=-kc[0],L=kc[3],ct=std::cos(theta),st=std::sin(theta);
      double Qdirect=kc[2]*kc[2]+ct*ct*(L*L/(st*st)-a*a*E*E);
      std::cout<<"E "<<index<<' '<<a<<' '<<r<<' '<<theta<<' '<<nr<<' '<<nth<<' '<<nphi;
      for(double value:u) std::cout<<' '<<value;
      for(auto &row:e) for(double value:row) std::cout<<' '<<value;
      for(double value:k) std::cout<<' '<<value;
      std::cout<<' '<<metric.ScalarProd(pos,k,k)<<' '<<E<<' '<<L<<' '<<cst[3]<<' '<<Qdirect
               <<' '<<(cst[2]/cst[1])<<' '<<(cst[3]/(cst[1]*cst[1]))<<'\n';
    } else if (mode=="C") {
      double a,r; int dir; std::cin>>a>>r>>dir;
      Gyoto::Metric::KerrBL metric; metric.spin(a);
      double pos[4]={0,r,M_PI*0.5,0},u[4],e[4][4];
      metric.circularVelocity(pos,u,(double)dir); mapped_tetrad(metric,pos,u,e);
      std::cout<<"C "<<index<<' '<<a<<' '<<r<<' '<<dir<<' '<<(u[3]/u[0]);
      for(auto &row:e) for(double value:row) std::cout<<' '<<value;
      std::cout<<'\n';
    } else if (mode=="I") {
      double a,tol; int dir,samples; std::cin>>a>>dir>>samples>>tol;
      Gyoto::Metric::KerrBL metric; metric.spin(a);
      double radius=std::numeric_limits<double>::quiet_NaN(),energy=radius;
      int ok=locate_isco(metric,dir,samples,tol,&radius,&energy);
      std::cout<<"I "<<index<<' '<<a<<' '<<dir<<' '<<samples<<' '<<tol<<' '<<ok
               <<' '<<radius<<' '<<energy<<' '<<horizon(metric)<<' '<<metric.getRms()<<'\n';
    } else return 25;
  }
  return 0;
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5)
    parser.add_argument("--gyoto-root", type=Path, default=DEFAULT_GYOTO_ROOT)
    parser.add_argument("--gyoto-build", type=Path, default=DEFAULT_GYOTO_BUILD)
    parser.add_argument("--gyoto-prefix", type=Path, default=DEFAULT_GYOTO_PREFIX)
    parser.add_argument("--xerces-prefix", type=Path, default=DEFAULT_XERCES_PREFIX)
    parser.add_argument("--eigen-root", type=Path, default=DEFAULT_EIGEN_ROOT)
    parser.add_argument("--boost-root", type=Path, default=DEFAULT_BOOST_ROOT)
    parser.add_argument("--clang", default=shutil.which("clang") or "/usr/bin/clang")
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument(
        "--production-observer-report",
        type=Path,
        default=DEFAULT_PRODUCTION_REPORT,
        help="existing Release Metal observer report to bind by hash; not the external grid",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def run(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    input_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        list(command), cwd=str(cwd or ROOT), input=input_text, text=True,
        capture_output=True, check=False,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {shlex.join(command)}\n"
            f"stdout:\n{completed.stdout[-4000:]}\nstderr:\n{completed.stderr[-4000:]}"
        )
    return completed


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def command_text(command: Sequence[str], cwd: Path | None = None) -> str:
    completed = run(command, cwd=cwd, check=False)
    return (completed.stdout + completed.stderr).strip()


def git_archive_sha(root: Path) -> str:
    completed = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD"], cwd=str(root),
        capture_output=True, check=True,
    )
    return sha256_bytes(completed.stdout)


def verify_checkout(root: Path, commit: str, url: str) -> dict[str, Any]:
    if not (root / ".git").exists():
        raise RuntimeError(f"missing pinned git checkout: {root}")
    actual = run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    if actual != commit:
        raise RuntimeError(f"{root}: HEAD {actual} != pinned {commit}")
    tracked = run(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=root
    ).stdout.strip()
    if tracked:
        raise RuntimeError(f"reference tracked worktree is not pristine: {root}\n{tracked}")
    return {
        "root": str(root),
        "officialRemote": url,
        "checkoutRemote": command_text(["git", "remote", "get-url", "origin"], root),
        "commit": actual,
        "trackedWorktreeClean": True,
        "localGitArchiveTarSha256": git_archive_sha(root),
        "submodules": command_text(["git", "submodule", "status", "--recursive"], root),
    }


def find_gyoto_core(build: Path, prefix: Path) -> Path:
    candidates = [
        path for path in sorted((prefix / "lib").glob("libgyoto-*.dylib"))
        if "stdplug" not in path.name and not path.is_symlink()
    ]
    if not candidates:
        candidates = [
            path for path in sorted((build / "lib" / ".libs").glob("libgyoto-*.dylib"))
            if "stdplug" not in path.name and not path.is_symlink()
        ]
    if not candidates:
        raise RuntimeError("compiled Gyoto core library is missing")
    return candidates[0]


def build_sim5(args: argparse.Namespace) -> dict[str, Any]:
    source_minimal = args.out_dir / "sim5_geo0_minimal.c"
    source_harness = args.out_dir / "sim5_geo0_harness.c"
    obj = args.out_dir / "sim5_geo0_minimal.o"
    binary = args.out_dir / "sim5_geo0_harness"
    source_minimal.write_text(SIM5_MINIMAL, encoding="utf-8")
    source_harness.write_text(SIM5_HARNESS, encoding="utf-8")
    commands = [
        [args.clang, "-O3", "-std=gnu11", "-fgnu89-inline", "-fno-fast-math", "-ffp-contract=off",
         "-I", str(args.sim5_root), "-I", str(args.sim5_root / "src"), "-c", str(source_minimal), "-o", str(obj)],
        [args.clang, "-O3", "-std=gnu11", "-fno-fast-math", "-ffp-contract=off",
         "-I", str(args.sim5_root), "-I", str(args.sim5_root / "src"), str(source_harness), str(obj), "-lm", "-o", str(binary)],
    ]
    for command in commands:
        run(command)
    return {"binary": binary, "sources": [source_minimal, source_harness], "commands": commands, "objects": [obj]}


def build_gyoto(args: argparse.Namespace) -> dict[str, Any]:
    source = args.out_dir / "gyoto_geo0_harness.cpp"
    binary = args.out_dir / "gyoto_geo0_harness"
    source.write_text(GYOTO_HARNESS, encoding="utf-8")
    core = find_gyoto_core(args.gyoto_build, args.gyoto_prefix)
    kerr_object = args.gyoto_build / "lib" / ".libs" / "libgyoto_stdplug_la-KerrBL.o"
    if not kerr_object.exists():
        raise RuntimeError(f"compiled Gyoto KerrBL object is missing: {kerr_object}")
    command = [
        args.clangxx, "-std=c++17", "-O3", "-fno-fast-math", "-ffp-contract=off",
        "-DGYOTO_NO_DEPRECATED", "-D_THREAD_SAFE", "-pthread",
        f"-I{args.gyoto_root / 'include'}", f"-I{args.gyoto_build / 'include'}",
        f"-I{args.eigen_root}", f"-I{args.boost_root}", f"-I{args.xerces_prefix / 'include'}",
        str(source), str(kerr_object), str(core), f"-L{args.xerces_prefix / 'lib'}", "-lxerces-c",
        f"-Wl,-rpath,{args.gyoto_prefix / 'lib'}", f"-Wl,-rpath,{args.xerces_prefix / 'lib'}",
        "-ldl", "-o", str(binary),
    ]
    run(command)
    return {
        "binary": binary, "sources": [source], "commands": [command],
        "objects": [kerr_object, core], "core": core, "kerrObject": kerr_object,
    }


def normalize3(values: Sequence[float]) -> tuple[float, float, float]:
    norm = math.sqrt(math.fsum(value * value for value in values))
    return tuple(value / norm for value in values)  # type: ignore[return-value]


def horizon_radius(spin: float) -> float:
    return 1.0 + math.sqrt(1.0 - spin * spin)


def signed_isco(spin: float, direction: int) -> float:
    relative_spin = spin * direction
    z1 = 1.0 + math.cbrt(1.0 - spin * spin) * (
        math.cbrt(1.0 + spin) + math.cbrt(1.0 - spin)
    )
    z2 = math.sqrt(3.0 * spin * spin + z1 * z1)
    radical = math.sqrt((3.0 - z1) * (3.0 + z1 + 2.0 * z2))
    if relative_spin > 0.0:
        return 3.0 + z2 - radical
    if relative_spin < 0.0:
        return 3.0 + z2 + radical
    return 6.0


def analytic_metric(spin: float, radius: float, theta: float) -> tuple[list[list[float]], list[list[float]]]:
    sine = math.sin(theta)
    cosine = math.cos(theta)
    sine2 = sine * sine
    sigma = radius * radius + spin * spin * cosine * cosine
    delta = radius * radius - 2.0 * radius + spin * spin
    A = (radius * radius + spin * spin) ** 2 - spin * spin * delta * sine2
    g = [[0.0] * 4 for _ in range(4)]
    gu = [[0.0] * 4 for _ in range(4)]
    g[0][0] = -(1.0 - 2.0 * radius / sigma)
    g[0][3] = g[3][0] = -2.0 * spin * radius * sine2 / sigma
    g[1][1] = sigma / delta
    g[2][2] = sigma
    g[3][3] = A * sine2 / sigma
    gu[0][0] = -A / (sigma * delta)
    gu[0][3] = gu[3][0] = -2.0 * spin * radius / (sigma * delta)
    gu[1][1] = delta / sigma
    gu[2][2] = 1.0 / sigma
    gu[3][3] = (delta - spin * spin * sine2) / (sigma * delta * sine2)
    return g, gu


def analytic_metric_mu(spin: float, radius: float, mu: float) -> tuple[list[list[float]], list[list[float]]]:
    """Kerr metric evaluated in SIM5's native public polar coordinate mu."""
    cosine2 = mu * mu
    sine2 = 1.0 - cosine2
    sigma = radius * radius + spin * spin * cosine2
    delta = radius * radius - 2.0 * radius + spin * spin
    A = (radius * radius + spin * spin) ** 2 - spin * spin * delta * sine2
    g = [[0.0] * 4 for _ in range(4)]
    gu = [[0.0] * 4 for _ in range(4)]
    g[0][0] = -(1.0 - 2.0 * radius / sigma)
    g[0][3] = g[3][0] = -2.0 * spin * radius * sine2 / sigma
    g[1][1] = sigma / delta
    g[2][2] = sigma
    g[3][3] = A * sine2 / sigma
    gu[0][0] = -A / (sigma * delta)
    gu[0][3] = gu[3][0] = -2.0 * spin * radius / (sigma * delta)
    gu[1][1] = delta / sigma
    gu[2][2] = 1.0 / sigma
    gu[3][3] = (delta - spin * spin * sine2) / (sigma * delta * sine2)
    return g, gu


def sim5_canonical_theta(theta: float) -> float:
    """BL theta represented by SIM5's public mu=cos(theta) input."""
    return math.acos(math.cos(theta))


def metric_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spin in SPINS:
        horizon = horizon_radius(spin)
        radii: list[tuple[str, float, str]] = []
        radii.extend((f"near_horizon_{offset:.0e}", horizon + offset, "nearHorizonStress") for offset in NEAR_HORIZON_OFFSETS)
        radii.extend((f"horizon_plus_{offset:g}", horizon + offset, "strictExterior") for offset in EXTERIOR_OFFSETS)
        radii.extend((f"fixed_r_{radius:g}", radius, "strictExterior") for radius in FIXED_EXTERIOR_RADII if radius > horizon)
        for radial_label, radius, domain in radii:
            for theta in THETAS:
                rows.append({
                    "index": len(rows), "spin": spin, "r": radius, "theta": theta,
                    "radialLabel": radial_label, "domain": domain,
                })
    return rows


def event_rows() -> list[dict[str, Any]]:
    directions = [normalize3(values) for values in RAY_DIRECTIONS_RAW]
    rows: list[dict[str, Any]] = []
    for spin in SPINS:
        horizon = horizon_radius(spin)
        radii = [horizon + offset for offset in EVENT_OFFSETS] + list(EVENT_FIXED_RADII)
        for radius in radii:
            for theta in THETAS:
                for ray_index, direction in enumerate(directions):
                    rows.append({
                        "index": len(rows), "spin": spin, "r": radius, "theta": theta,
                        "direction": direction, "rayIndex": ray_index,
                    })
    return rows


def circular_rows() -> list[dict[str, Any]]:
    return [
        {"index": index, "spin": spin, "r": radius, "direction": direction}
        for index, (spin, direction, radius) in enumerate(
            (spin, direction, radius)
            for spin in SPINS for direction in ORBIT_DIRECTIONS for radius in CIRCULAR_RADII
        )
    ]


def isco_rows() -> list[dict[str, Any]]:
    return [
        {"index": index, "spin": spin, "direction": direction, "level": level,
         "samples": samples, "tolerance": tolerance}
        for index, (spin, direction, level, (samples, tolerance)) in enumerate(
            (spin, direction, level, level_values)
            for spin in SPINS for direction in ORBIT_DIRECTIONS
            for level, level_values in enumerate(ISCO_LEVELS)
        )
    ]


def serialize_corpus(
    metrics: Sequence[dict[str, Any]], events: Sequence[dict[str, Any]],
    circular: Sequence[dict[str, Any]], iscos: Sequence[dict[str, Any]],
) -> str:
    lines: list[str] = []
    for row in metrics:
        lines.append(f"M {row['index']} {row['spin']:.17g} {row['r']:.17g} {row['theta']:.17g}")
    for row in events:
        d = row["direction"]
        lines.append(
            f"E {row['index']} {row['spin']:.17g} {row['r']:.17g} {row['theta']:.17g} "
            f"{d[0]:.17g} {d[1]:.17g} {d[2]:.17g}"
        )
    for row in circular:
        lines.append(f"C {row['index']} {row['spin']:.17g} {row['r']:.17g} {row['direction']}")
    for row in iscos:
        lines.append(
            f"I {row['index']} {row['spin']:.17g} {row['direction']} "
            f"{row['samples']} {row['tolerance']:.17g}"
        )
    return "\n".join(lines) + "\n"


def take(values: Sequence[float], cursor: int, count: int) -> tuple[list[float], int]:
    return list(values[cursor:cursor + count]), cursor + count


def matrix4(values: Sequence[float]) -> list[list[float]]:
    if len(values) != 16:
        raise ValueError("matrix requires 16 values")
    return [list(values[index:index + 4]) for index in range(0, 16, 4)]


def parse_output(text: str) -> dict[str, dict[int, dict[str, Any]]]:
    parsed: dict[str, dict[int, dict[str, Any]]] = {key: {} for key in ("M", "E", "C", "I")}
    for line_number, line in enumerate(text.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        mode = tokens[0]
        if mode not in parsed:
            raise RuntimeError(f"line {line_number}: unknown output mode {mode!r}")
        index = int(tokens[1])
        values = [float(token) for token in tokens[2:]]
        cursor = 0
        if mode == "M":
            if len(values) != 37:
                raise RuntimeError(f"line {line_number}: M expected 37 values, got {len(values)}")
            prefix, cursor = take(values, cursor, 3)
            g, cursor = take(values, cursor, 16)
            gu, cursor = take(values, cursor, 16)
            tail, cursor = take(values, cursor, 2)
            row = {"spin": prefix[0], "r": prefix[1], "theta": prefix[2],
                   "metric": matrix4(g), "inverse": matrix4(gu),
                   "horizon": tail[0], "publicRms": tail[1]}
        elif mode == "E":
            if len(values) != 37:
                raise RuntimeError(f"line {line_number}: E expected 37 values, got {len(values)}")
            prefix, cursor = take(values, cursor, 6)
            u, cursor = take(values, cursor, 4)
            tetrad, cursor = take(values, cursor, 16)
            k, cursor = take(values, cursor, 4)
            tail, cursor = take(values, cursor, 7)
            row = {"spin": prefix[0], "r": prefix[1], "theta": prefix[2],
                   "direction": prefix[3:6], "u": u, "tetrad": matrix4(tetrad), "k": k,
                   "null": tail[0], "energy": tail[1], "angularMomentum": tail[2],
                   "carterApi": tail[3], "carterDirect": tail[4],
                   "lambdaApi": tail[5], "etaApi": tail[6]}
        elif mode == "C":
            if len(values) != 20:
                raise RuntimeError(f"line {line_number}: C expected 20 values, got {len(values)}")
            prefix, cursor = take(values, cursor, 3)
            omega = values[cursor]; cursor += 1
            tetrad, cursor = take(values, cursor, 16)
            row = {"spin": prefix[0], "r": prefix[1], "direction": int(prefix[2]),
                   "omega": omega, "tetrad": matrix4(tetrad)}
        else:
            if len(values) != 9:
                raise RuntimeError(f"line {line_number}: I expected 9 values, got {len(values)}")
            row = {"spin": values[0], "direction": int(values[1]), "samples": int(values[2]),
                   "tolerance": values[3], "ok": bool(int(values[4])), "radius": values[5],
                   "energy": values[6], "horizon": values[7], "publicRms": values[8]}
            cursor = len(values)
        if cursor != len(values):
            raise RuntimeError(f"line {line_number}: parser cursor mismatch")
        if index in parsed[mode]:
            raise RuntimeError(f"line {line_number}: duplicate {mode} index {index}")
        parsed[mode][index] = row
    return parsed


def dot(g: Sequence[Sequence[float]], left: Sequence[float], right: Sequence[float]) -> float:
    return math.fsum(left[mu] * g[mu][nu] * right[nu] for mu in range(4) for nu in range(4))


def scaled_error(actual: float, expected: float) -> float:
    return abs(actual - expected) / max(1.0, abs(expected))


def matrix_scaled_error(actual: Sequence[Sequence[float]], expected: Sequence[Sequence[float]]) -> float:
    return max(scaled_error(actual[i][j], expected[i][j]) for i in range(4) for j in range(4))


def vector_scaled_error(actual: Sequence[float], expected: Sequence[float]) -> float:
    return max(scaled_error(actual[index], expected[index]) for index in range(len(actual)))


def inverse_identity_error(g: Sequence[Sequence[float]], gu: Sequence[Sequence[float]]) -> float:
    return max(
        abs(math.fsum(g[mu][alpha] * gu[alpha][nu] for alpha in range(4)) - (1.0 if mu == nu else 0.0))
        for mu in range(4) for nu in range(4)
    )


def tetrad_gram_error(g: Sequence[Sequence[float]], tetrad: Sequence[Sequence[float]]) -> float:
    return max(
        abs(dot(g, tetrad[a], tetrad[b]) - (-1.0 if a == b == 0 else (1.0 if a == b else 0.0)))
        for a in range(4) for b in range(4)
    )


def compare_metric_rows(
    corpus: Sequence[dict[str, Any]], sim5: dict[int, dict[str, Any]], gyoto: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source in corpus:
        index = source["index"]
        s = sim5[index]
        y = gyoto[index]
        canonical_theta = sim5_canonical_theta(source["theta"])
        sim5_g, sim5_gu = analytic_metric_mu(source["spin"], source["r"], math.cos(source["theta"]))
        gyoto_g, gyoto_gu = analytic_metric(source["spin"], source["r"], canonical_theta)
        expected_horizon = horizon_radius(source["spin"])
        errors = {
            "sim5MetricScaledAbs": matrix_scaled_error(s["metric"], sim5_g),
            "sim5InverseScaledAbs": matrix_scaled_error(s["inverse"], sim5_gu),
            "sim5InverseIdentityAbs": inverse_identity_error(s["metric"], s["inverse"]),
            "sim5HorizonAbs": abs(s["horizon"] - expected_horizon),
            "gyotoMetricScaledAbs": matrix_scaled_error(y["metric"], gyoto_g),
            "gyotoInverseScaledAbs": matrix_scaled_error(y["inverse"], gyoto_gu),
            "gyotoInverseIdentityAbs": inverse_identity_error(y["metric"], y["inverse"]),
            "gyotoHorizonAbs": abs(y["horizon"] - expected_horizon),
            "crossMetricScaledAbs": matrix_scaled_error(s["metric"], y["metric"]),
            "crossInverseScaledAbs": matrix_scaled_error(s["inverse"], y["inverse"]),
        }
        finite = all(math.isfinite(value) for value in errors.values())
        strict = source["domain"] == "strictExterior"
        pole_conditioned = min(source["theta"], math.pi - source["theta"]) <= 1.0e-3
        passed = finite and (not strict or (
            max(errors["sim5MetricScaledAbs"], errors["gyotoMetricScaledAbs"])
            <= HARD_CAPS["metricScaledAbs"]
            and max(errors["sim5InverseScaledAbs"], errors["gyotoInverseScaledAbs"])
            <= HARD_CAPS["inverseMetricScaledAbs"]
            and max(errors["sim5InverseIdentityAbs"], errors["gyotoInverseIdentityAbs"])
            <= HARD_CAPS["inverseIdentityAbs"]
            and max(errors["sim5HorizonAbs"], errors["gyotoHorizonAbs"])
            <= HARD_CAPS["horizonAbs"]
            and (pole_conditioned or max(errors["crossMetricScaledAbs"], errors["crossInverseScaledAbs"])
                 <= HARD_CAPS["inverseMetricScaledAbs"])
        ))
        rows.append({
            **source, "canonicalThetaRad": canonical_theta,
            "sim5NativeMu": math.cos(source["theta"]), "nearPoleConditioned": pole_conditioned,
            "crossCodeComponentGateApplied": not pole_conditioned,
            "errors": errors, "finite": finite, "strictGateApplied": strict, "passed": passed,
        })
    return rows


def compare_event_rows(
    corpus: Sequence[dict[str, Any]], sim5: dict[int, dict[str, Any]], gyoto: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source in corpus:
        index = source["index"]
        s, y = sim5[index], gyoto[index]
        canonical_theta = sim5_canonical_theta(source["theta"])
        sim5_g, _ = analytic_metric_mu(source["spin"], source["r"], math.cos(source["theta"]))
        gyoto_g, _ = analytic_metric(source["spin"], source["r"], canonical_theta)
        pole_conditioned = min(source["theta"], math.pi - source["theta"]) <= 1.0e-3
        s_energy_scale = max(abs(s["energy"]), 1.0e-300)
        y_energy_scale = max(abs(y["energy"]), 1.0e-300)
        errors = {
            "sim5TetradGramAbs": tetrad_gram_error(sim5_g, s["tetrad"]),
            "gyotoTetradGramAbs": tetrad_gram_error(gyoto_g, y["tetrad"]),
            "crossTetradScaledAbs": matrix_scaled_error(s["tetrad"], y["tetrad"]),
            "sim5NullAbsOverEnergySquared": abs(s["null"]) / (s_energy_scale * s_energy_scale),
            "gyotoNullAbsOverEnergySquared": abs(y["null"]) / (y_energy_scale * y_energy_scale),
            "crossKScaledAbs": vector_scaled_error(s["k"], y["k"]),
            "crossEnergyScaledAbs": scaled_error(s["energy"], y["energy"]),
            "crossLzScaledAbs": scaled_error(s["angularMomentum"], y["angularMomentum"]),
            "crossCarterScaledAbs": scaled_error(s["carterApi"], y["carterApi"]),
            "sim5CarterInternalScaledAbs": scaled_error(s["carterApi"], s["carterDirect"]),
            "gyotoCarterInternalScaledAbs": scaled_error(y["carterApi"], y["carterDirect"]),
            "sim5LambdaInternalScaledAbs": scaled_error(s["lambdaApi"], s["angularMomentum"] / s["energy"]),
            "gyotoLambdaInternalScaledAbs": scaled_error(y["lambdaApi"], y["angularMomentum"] / y["energy"]),
            "sim5EtaInternalScaledAbs": scaled_error(s["etaApi"], s["carterDirect"] / (s["energy"] ** 2)),
            "gyotoEtaInternalScaledAbs": scaled_error(y["etaApi"], y["carterDirect"] / (y["energy"] ** 2)),
        }
        passed = (
            all(math.isfinite(value) for value in errors.values())
            and max(errors["sim5TetradGramAbs"], errors["gyotoTetradGramAbs"])
            <= HARD_CAPS["tetradGramAbs"]
            and max(errors["sim5NullAbsOverEnergySquared"], errors["gyotoNullAbsOverEnergySquared"])
            <= HARD_CAPS["nullAbsOverEnergySquared"]
            and max(
                errors["crossEnergyScaledAbs"], errors["crossLzScaledAbs"], errors["crossCarterScaledAbs"],
                errors["sim5CarterInternalScaledAbs"], errors["gyotoCarterInternalScaledAbs"],
                errors["sim5LambdaInternalScaledAbs"], errors["gyotoLambdaInternalScaledAbs"],
                errors["sim5EtaInternalScaledAbs"], errors["gyotoEtaInternalScaledAbs"],
            ) <= HARD_CAPS["constantScaledAbs"]
            and (pole_conditioned or max(errors["crossTetradScaledAbs"], errors["crossKScaledAbs"])
                 <= HARD_CAPS["crossCodeVectorScaledAbs"])
        )
        rows.append({
            **source, "canonicalThetaRad": canonical_theta,
            "nearPoleConditioned": pole_conditioned,
            "crossCodeComponentGateApplied": not pole_conditioned,
            "errors": errors, "passed": passed,
        })
    return rows


def compare_circular_rows(
    corpus: Sequence[dict[str, Any]], sim5: dict[int, dict[str, Any]], gyoto: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source in corpus:
        s, y = sim5[source["index"]], gyoto[source["index"]]
        g, _ = analytic_metric(source["spin"], source["r"], 0.5 * math.pi)
        errors = {
            "sim5TetradGramAbs": tetrad_gram_error(g, s["tetrad"]),
            "gyotoTetradGramAbs": tetrad_gram_error(g, y["tetrad"]),
            "crossTetradScaledAbs": matrix_scaled_error(s["tetrad"], y["tetrad"]),
            "crossOmegaScaledAbs": scaled_error(s["omega"], y["omega"]),
        }
        passed = (
            max(errors["sim5TetradGramAbs"], errors["gyotoTetradGramAbs"])
            <= HARD_CAPS["tetradGramAbs"]
            and max(errors["crossTetradScaledAbs"], errors["crossOmegaScaledAbs"])
            <= HARD_CAPS["crossCodeVectorScaledAbs"]
        )
        rows.append({**source, "errors": errors, "passed": passed})
    return rows


def compare_isco_rows(
    corpus: Sequence[dict[str, Any]], sim5: dict[int, dict[str, Any]], gyoto: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source in corpus:
        s, y = sim5[source["index"]], gyoto[source["index"]]
        expected = signed_isco(source["spin"], source["direction"])
        errors = {
            "sim5IscoAbs": abs(s["radius"] - expected),
            "gyotoIscoAbs": abs(y["radius"] - expected),
            "crossIscoAbs": abs(s["radius"] - y["radius"]),
            "sim5HorizonAbs": abs(s["horizon"] - horizon_radius(source["spin"])),
            "gyotoHorizonAbs": abs(y["horizon"] - horizon_radius(source["spin"])),
        }
        rows.append({
            **source, "expectedIscoM": expected, "sim5": s, "gyoto": y, "errors": errors,
            "passedHardCap": bool(s["ok"] and y["ok"] and max(
                errors["sim5IscoAbs"], errors["gyotoIscoAbs"], errors["crossIscoAbs"]
            ) <= HARD_CAPS["iscoAbs"]),
        })
    grouped: dict[tuple[float, int], list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault((row["spin"], row["direction"]), []).append(row)
    for values in grouped.values():
        values.sort(key=lambda row: row["level"])
        for code in ("sim5", "gyoto"):
            errors = [abs(row[code]["radius"] - row["expectedIscoM"]) for row in values]
            converged = (
                errors[2] <= max(errors[1], HARD_CAPS["iscoRoundoffFloor"])
                and errors[1] <= max(errors[0], HARD_CAPS["iscoRoundoffFloor"])
            )
            for row in values:
                row.setdefault("threeLevelConvergence", {})[code] = {
                    "errorsCoarseMediumFine": errors, "convergedOrAtRoundoffFloor": converged,
                }
        finest = values[-1]
        family_pass = (
            finest["passedHardCap"]
            and finest["threeLevelConvergence"]["sim5"]["convergedOrAtRoundoffFloor"]
            and finest["threeLevelConvergence"]["gyoto"]["convergedOrAtRoundoffFloor"]
        )
        for row in values:
            row["familyPassed"] = family_pass
    return rows


def maxima(rows: Sequence[dict[str, Any]], *, only_strict: bool = False) -> dict[str, float]:
    selected = [row for row in rows if not only_strict or row.get("strictGateApplied")]
    names = sorted({name for row in selected for name in row.get("errors", {})})
    return {name: max(row["errors"][name] for row in selected if name in row.get("errors", {})) for name in names}


def conditioned_maxima(rows: Sequence[dict[str, Any]], *, strict: bool = False) -> dict[str, float]:
    selected = [
        row for row in rows
        if row.get("crossCodeComponentGateApplied", True)
        and (not strict or row.get("strictGateApplied", False))
    ]
    return maxima(selected)


def project_manifest() -> dict[str, Any]:
    head = run(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    diff = subprocess.run(["git", "diff", "--binary"], cwd=str(ROOT), capture_output=True, check=True).stdout
    status = run(["git", "status", "--porcelain"], cwd=ROOT).stdout
    untracked_text = run(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT).stdout
    untracked = [value for value in untracked_text.split("\0") if value]
    return {
        "root": str(ROOT), "head": head, "dirty": bool(status.strip()),
        "trackedDiffSha256": sha256_bytes(diff), "statusPorcelainSha256": sha256_bytes(status.encode()),
        "untrackedSourceConfigSha256": {
            path: sha256_file(ROOT / path) for path in untracked if (ROOT / path).is_file()
        },
    }


def production_attachment(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"present": False, "path": str(path)}
    report = json.loads(path.read_text(encoding="utf-8"))
    binary_path = Path(report.get("binary", ""))
    return {
        "present": True, "path": str(path), "sha256": sha256_file(path),
        "schema": report.get("schema"), "passed": report.get("passed"),
        "binary": report.get("binary"), "reportedBinarySha256": report.get("binarySha256"),
        "currentBinarySha256": sha256_file(binary_path) if binary_path.is_file() else None,
        "sameExternalCorpus": False,
        "claim": "separate Release Swift/Metal observer-event readback bound by hash; not direct SIM5/Gyoto grid equality",
    }


def artifact_manifest(build: dict[str, Any]) -> dict[str, Any]:
    paths = [build["binary"], *build["sources"], *build["objects"]]
    return {
        "compileCommands": build["commands"],
        "artifacts": {str(path): sha256_file(path) for path in paths},
        "binaryFile": command_text(["file", str(build["binary"])]),
    }


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    sim5_ref = verify_checkout(args.sim5_root, SIM5_COMMIT, SIM5_URL)
    gyoto_ref = verify_checkout(args.gyoto_root, GYOTO_COMMIT, GYOTO_URL)
    sim5_ref["storedSourceArchiveSha256"] = SIM5_STORED_ARCHIVE_SHA256
    gyoto_ref["storedSourceArchiveSha256"] = GYOTO_STORED_ARCHIVE_SHA256

    metric_corpus = metric_rows()
    event_corpus = event_rows()
    circular_corpus = circular_rows()
    isco_corpus = isco_rows()
    corpus_text = serialize_corpus(metric_corpus, event_corpus, circular_corpus, isco_corpus)
    corpus_path = args.out_dir / "geo0_frozen_corpus.txt"
    corpus_path.write_text(corpus_text, encoding="utf-8")

    sim5_build = build_sim5(args)
    gyoto_build = build_gyoto(args)
    outputs: dict[str, str] = {}
    parsed: dict[str, dict[str, dict[int, dict[str, Any]]]] = {}
    for name, build in (("sim5", sim5_build), ("gyoto", gyoto_build)):
        completed = run([str(build["binary"])], input_text=corpus_text, check=False)
        if completed.returncode != 0:
            raise RuntimeError(
                f"{name} harness failed ({completed.returncode})\n"
                f"stdout:\n{completed.stdout[-4000:]}\nstderr:\n{completed.stderr[-4000:]}"
            )
        raw_path = args.out_dir / f"{name}_geo0_stdout.txt"
        raw_path.write_text(completed.stdout, encoding="utf-8")
        outputs[name] = str(raw_path)
        parsed[name] = parse_output(completed.stdout)

    expected_counts = {
        "M": len(metric_corpus), "E": len(event_corpus),
        "C": len(circular_corpus), "I": len(isco_corpus),
    }
    for name in ("sim5", "gyoto"):
        actual = {mode: len(parsed[name][mode]) for mode in expected_counts}
        if actual != expected_counts:
            raise RuntimeError(f"{name} output count mismatch: {actual} != {expected_counts}")

    metric_results = compare_metric_rows(metric_corpus, parsed["sim5"]["M"], parsed["gyoto"]["M"])
    event_results = compare_event_rows(event_corpus, parsed["sim5"]["E"], parsed["gyoto"]["E"])
    circular_results = compare_circular_rows(circular_corpus, parsed["sim5"]["C"], parsed["gyoto"]["C"])
    isco_results = compare_isco_rows(isco_corpus, parsed["sim5"]["I"], parsed["gyoto"]["I"])

    strict_metric_pass = all(row["passed"] for row in metric_results if row["strictGateApplied"])
    stress_finite_pass = all(row["finite"] for row in metric_results if not row["strictGateApplied"])
    event_pass = all(row["passed"] for row in event_results)
    circular_pass = all(row["passed"] for row in circular_results)
    isco_pass = all(row["familyPassed"] for row in isco_results)
    passed = strict_metric_pass and stress_finite_pass and event_pass and circular_pass and isco_pass

    report = {
        "schema": "bh.geo0_external_metric_tetrad_metrics.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "passed": passed,
        "status": "PASS-SCOPED" if passed else "FAIL-RUN",
        "claimBoundary": {
            "externalSIM5CompiledPublicApiExecuted": True,
            "externalGyotoCompiledPublicApiExecuted": True,
            "analyticKerrIdentitiesCompared": True,
            "productionSwiftMetalExecutedByThisCommand": False,
            "productionReleaseDiagnosticAttached": production_attachment(args.production_observer_report),
            "integratedGeodesicCompared": False,
            "allowedClaim": "scoped GEO-0 agreement for the frozen algebraic Kerr metric/inverse, horizon, signed circular/ZAMO frames, local general null rays, E/Lz/Q, and numerically located signed ISCO",
            "forbiddenClaim": "production Metal grid equality, ray-trajectory/terminal-event agreement, image agreement, or whole-renderer scientific promotion",
        },
        "conventions": {
            "units": "G=c=M=1",
            "metricSignature": "(-,+,+,+)",
            "coordinateChart": "Boyer-Lindquist (t,r,theta,phi)",
            "spin": "signed a=J/M^2; positive a has positive coordinate-phi frame dragging",
            "orbitDirection": "direction=sign(dphi/dt) in the shared BL chart; corotation iff spin*direction>0",
            "isco": "energy minimum of the requested signed circular root; analytic comparator uses sign(spin*direction)",
            "mappedTetradAxes": ["u", "+r", "+theta", "+phi"],
            "sim5RawAxes": ["u", "+r", "-theta", "+phi"],
            "gyotoRawAxes": ["u", "screen1=-phi", "screen2=-theta", "screen3=-r"],
            "photon": "future-directed k=e_(0)+n_r e_(r)+n_theta e_(theta)+n_phi e_(phi), |n|=1",
            "constants": ["E=-k_t", "Lz=k_phi", "Q=k_theta^2+cos(theta)^2*(Lz^2/sin(theta)^2-a^2 E^2)"],
            "exactSingularities": "theta=0,pi and r=r_plus are outside the BL coordinate-domain corpus",
        },
        "grid": {
            "spins": list(SPINS), "thetaRadians": list(THETAS),
            "nearHorizonOffsetsM": list(NEAR_HORIZON_OFFSETS),
            "nearHorizonPolicyFrozenBeforeRun": "retained stress rows; finite-output gate only; not counted in strict 1e-12 inverse-identity gate",
            "nearPoleConventionPolicy": (
                "theta<=1e-3 or pi-theta<=1e-3 is retained and each API is gated against its native representable polar coordinate; "
                "direct component equality is diagnostic because SIM5 accepts mu=cos(theta) while Gyoto accepts theta"
            ),
            "exteriorOffsetsM": list(EXTERIOR_OFFSETS), "fixedExteriorRadiiM": list(FIXED_EXTERIOR_RADII),
            "eventOffsetsM": list(EVENT_OFFSETS), "eventFixedRadiiM": list(EVENT_FIXED_RADII),
            "circularRadiiM": list(CIRCULAR_RADII), "orbitDirections": list(ORBIT_DIRECTIONS),
            "rayDirections": [list(normalize3(values)) for values in RAY_DIRECTIONS_RAW],
            "iscoRefinementLevels": [
                {"samples": samples, "goldenSectionWidthM": tolerance}
                for samples, tolerance in ISCO_LEVELS
            ],
            "counts": expected_counts,
            "excludedSamples": [],
        },
        "hardCaps": HARD_CAPS,
        "gates": {
            "strictExteriorMetricInverseHorizon": strict_metric_pass,
            "predeclaredNearHorizonStressRowsFinite": stress_finite_pass,
            "zamoTetradGeneralNullAndConstants": event_pass,
            "signedCircularTetrads": circular_pass,
            "signedIscoThreeLevel": isco_pass,
        },
        "summary": {
            "metricStrictMaxima": maxima(metric_results, only_strict=True),
            "metricStrictWellConditionedCrossCodeMaxima": conditioned_maxima(metric_results, strict=True),
            "metricAllIncludingStressMaxima": maxima(metric_results),
            "eventMaxima": maxima(event_results),
            "eventWellConditionedCrossCodeMaxima": conditioned_maxima(event_results),
            "circularMaxima": maxima(circular_results),
            "iscoMaximaAllLevels": maxima(isco_results),
            "iscoFinestMaxima": maxima([row for row in isco_results if row["level"] == len(ISCO_LEVELS) - 1]),
            "failedMetricRows": sum(not row["passed"] for row in metric_results),
            "failedEventRows": sum(not row["passed"] for row in event_results),
            "failedCircularRows": sum(not row["passed"] for row in circular_results),
            "failedIscoFamilies": len({(row["spin"], row["direction"]) for row in isco_results if not row["familyPassed"]}),
        },
        "referenceLimitations": {
            "sim5NegativeSpin": (
                "negative-a rows call the unmodified compiled public metric/orbit APIs directly and are reported, "
                "but SIM5 examples and the existing project NT audit document a non-negative primary domain; "
                "these signed rows are diagnostic corroboration, not an undocumented-domain promotion claim"
            ),
            "publicRms": (
                "SIM5 r_ms and Gyoto getRms expose the corotating/prograde magnitude branch only. "
                "The requested coordinate-sign branch is therefore located independently by minimizing circular-orbit energy through each public API at three frozen refinement levels."
            ),
            "gyotoToolchain": "library-only Apple Clang build; pinned Gyoto INSTALL.Gyoto.md discourages Clang/LLVM",
        },
        "results": {
            "metric": metric_results, "event": event_results,
            "circular": circular_results, "isco": isco_results,
        },
    }
    metrics_path = args.out_dir / "geo0_external_metric_tetrad_metrics.json"
    metrics_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    manifest = {
        "schema": "bh.geo0_external_metric_tetrad_manifest.v1",
        "generatedUtc": report["generatedUtc"],
        "project": project_manifest(),
        "references": {
            "sim5": {**sim5_ref, "sourceFiles": {
                "src/sim5kerr.c": sha256_file(args.sim5_root / "src" / "sim5kerr.c"),
                "src/sim5lib.h": sha256_file(args.sim5_root / "src" / "sim5lib.h"),
            }},
            "gyoto": {**gyoto_ref, "sourceFiles": {
                "lib/KerrBL.C": sha256_file(args.gyoto_root / "lib" / "KerrBL.C"),
                "include/GyotoKerrBL.h": sha256_file(args.gyoto_root / "include" / "GyotoKerrBL.h"),
                "INSTALL.Gyoto.md": sha256_file(args.gyoto_root / "INSTALL.Gyoto.md"),
            }},
        },
        "toolchain": {
            "platform": platform.platform(), "machine": platform.machine(),
            "python": sys.version, "clang": command_text([args.clang, "--version"]),
            "clangxx": command_text([args.clangxx, "--version"]),
            "floatingPointFlags": ["-fno-fast-math", "-ffp-contract=off"],
            "gyotoConfigure": command_text(["./config.status", "--config"], args.gyoto_build),
            "gyotoCoreDependencies": command_text(["otool", "-L", str(gyoto_build["core"])]),
        },
        "builds": {"sim5": artifact_manifest(sim5_build), "gyoto": artifact_manifest(gyoto_build)},
        "inputs": {"corpus": str(corpus_path), "corpusSha256": sha256_file(corpus_path)},
        "outputs": {
            "metrics": str(metrics_path), "metricsSha256": sha256_file(metrics_path),
            **{f"{name}Raw": path for name, path in outputs.items()},
            **{f"{name}RawSha256": sha256_file(Path(path)) for name, path in outputs.items()},
        },
        "comparisonScript": str(Path(__file__).resolve()),
        "comparisonScriptSha256": sha256_file(Path(__file__).resolve()),
        "exitStatus": 0 if passed else 1,
        "exclusionLedger": [],
    }
    manifest_path = args.out_dir / "geo0_external_metric_tetrad_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if not args.quiet:
        print(f"[{'PASS-SCOPED' if passed else 'FAIL-RUN'}] GEO-0 external metric/tetrad: {metrics_path}")
        print(f"  manifest: {manifest_path}")
        print(f"  rows M/E/C/I: {expected_counts['M']}/{expected_counts['E']}/{expected_counts['C']}/{expected_counts['I']}")
        for name, value in report["gates"].items():
            print(f"  [{'PASS' if value else 'FAIL'}] {name}")
        print("  scope: algebraic/event GEO-0 only; no production-Metal corpus equality or integrated geodesics")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
