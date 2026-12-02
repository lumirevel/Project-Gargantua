#!/usr/bin/env python3
"""Regression checks for atlas selection and invalid surface inputs (fixture-only)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import h5py
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'Blackhole/scripts'), str(ROOT / 'scripts')]
from build_shearing_box_atlas import surface_indices, validate_atlas_artifact
from build_shearing_box_atlas_stack import validate_stack_manifest
from mri_identity_fixture import attach_external_mri_identity
from swift_toolchain import swift_compile_prefix


def run(argv, **kwargs):
    return subprocess.run(argv, text=True, capture_output=True, check=True, **kwargs)


def main():
    out = Path(tempfile.mkdtemp(prefix='blackhole_input_regression_', dir='/private/tmp'))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    results = {}
    for name, reverse, bad_tau, orbit in [('ascending', False, False, 2), ('descending', True, False, 3), ('nan_tau', False, True, 4)]:
        z = np.linspace(-2, 2, 5)
        bx = np.ones((3, 4, 5))
        by = -np.broadcast_to(np.arange(1., 6.), bx.shape).copy()
        if reverse:
            z, bx, by = z[::-1], bx[..., ::-1], by[..., ::-1]
        source = out / f'{name}.h5'
        with h5py.File(source, 'w') as h5:
            h5['z'], h5['Bx'], h5['By'], h5['rho'] = z, bx, by, np.ones_like(bx)
            if bad_tau:
                h5['tau'] = np.full_like(bx, np.nan)
            attach_external_mri_identity(h5, run_id='review-fixture', series_id='review-fixture', snapshot_id=name, orbit=orbit, grid_shape_xyz=(3, 4, 5), domain_extents_xyz={'x': (-1, 1), 'y': (-1, 1), 'z': (-2, 2)})
        target = out / f'{name}.bin'
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'Blackhole/scripts/build_shearing_box_atlas.py'), '--input', str(source), '--output', str(target), '--width', '8', '--height', '4', '--activity-normalization', '5'], capture_output=True, text=True, env=env)
        if bad_tau:
            assert result.returncode != 0 and 'optical depth must be a finite' in result.stderr
            assert not target.exists()
        else:
            assert result.returncode == 0, result.stderr
            validate_atlas_artifact(target)
    assert (out / 'ascending.bin').read_bytes() == (out / 'descending.bin').read_bytes()
    results['reversed_coordinates_identical'] = True
    results['nan_tau_rejected_before_publication'] = True

    z = np.arange(5., dtype=float)
    field = np.ones((2, 3, 5))
    for bad in (np.nan, np.inf, -1.):
        for lane in ('tau', 'density'):
            args = {'tau': None, 'density': None, lane: np.full_like(field, bad)}
            try:
                surface_indices(z, **args, opacity=1., tau_target=1.)
            except ValueError:
                pass
            else:
                raise AssertionError((lane, bad))
    for bad_z in (np.array([0., 1., 1., 3., 4.]), np.array([0., 2., 1., 3., 4.]), np.array([0., 1., 2., 3., np.nan])):
        try:
            surface_indices(bad_z, None, field, 1., 1.)
        except ValueError:
            pass
        else:
            raise AssertionError(bad_z)
    results['invalid_fields_and_coordinates_rejected'] = True

    stack = out / 'stack'
    run([sys.executable, '-B', str(ROOT / 'Blackhole/scripts/build_shearing_box_atlas_stack.py'), '--output-dir', str(stack), '--width', '8', '--height', '4', '--input', str(out / 'ascending.h5'), '--input', str(out / 'descending.h5')], env=env)
    manifest = validate_stack_manifest(stack / 'manifest.json')
    base = (stack / manifest['frames'][0]['path']).resolve()
    # Exercise the actual shell admission block without starting a renderer.
    shell = (ROOT / 'Blackhole/run_pipeline.sh').read_text()
    block = shell[shell.index('# A temporal stack owns'):shell.index('# Data-backed MRI source discovery.')]
    setup = '''set -euo pipefail
ensure_h5py_python() { :; }
DISK_HDF5_PATH="${TEST_RAW:-}"
DISK_HDF5_NEXT_PATH=""
DISK_VOLUME_HDF5_PATH=""
DISK_HDF5_SAMPLE=0
DISK_PLUTO_MODE=0
SWIFT_ARGS=()
'''
    shell_env = dict(env, PYTHON_BIN=sys.executable, SCRIPT_DIR=str(ROOT / 'Blackhole/scripts'), DISK_ATLAS_STACK_VALUE=str(stack / 'manifest.json'), DISK_ATLAS_VALUE='', BH_MRI_SHEARING_BOX_HDF5=str(out / 'nan_tau.h5'))
    result = run(['bash', '-c', setup + block + '\nprintf "%s" "$DISK_ATLAS_VALUE"'], env=shell_env)
    assert result.stdout == str(base), result.stdout
    for overrides in ({'DISK_ATLAS_VALUE': str(out / 'ascending.bin')}, {'TEST_RAW': str(out / 'ascending.h5')}):
        result = subprocess.run(['bash', '-c', setup + block], env=dict(shell_env, **overrides), capture_output=True, text=True)
        assert result.returncode == 2, result.stderr
    results['shell_stack_base_and_conflict_admission'] = True

    # Compile the production resolver with its real manifest types.
    source = (ROOT / 'Blackhole/Sources/Params/ParamsBuilderAssets.swift').read_text()
    types = source[:source.index('struct DiskVolumeResourceResolution')]
    start = source.index('    private static func stackMemberURL')
    end = source.index('    static func loadDiskAtlasStack(', start)
    harness = types + '\nfunc fail(_ text: String) -> Never { fputs(text, stderr); exit(2) }\nenum ParamsBuilderAssets {\n' + source[start:end] + '\n}\nprint(ParamsBuilderAssets.resolveDiskAtlasBasePath(path: CommandLine.arguments[1], stackPath: CommandLine.arguments[2]))\n'
    swift = out / 'main.swift'
    swift.write_text(harness)
    compiler, compile_env = swift_compile_prefix()
    binary = out / 'resolver'
    run(compiler + [str(swift), '-o', str(binary)], env=compile_env)
    assert run([str(binary), '', str(stack / 'manifest.json')]).stdout.strip() == str(base)
    assert run([str(binary), str(base), str(stack / 'manifest.json')]).stdout.strip() == str(base)
    assert run([str(binary), 'single.bin', '']).stdout.strip() == 'single.bin'
    assert subprocess.run([str(binary), str(out / 'ascending.bin'), str(stack / 'manifest.json')], capture_output=True).returncode == 2
    results['swift_stack_base_and_conflict_admission'] = True
    renderer = (ROOT / 'Blackhole/Sources/Render/Support/Renderer.swift').read_text()
    start = renderer.index('                    if !cfg2.diskAtlasStackFrames.isEmpty {')
    end = renderer.index('                    localConfig = cfg2', start)
    guard_block = renderer[start:end]
    warm_source = out / 'warm.swift'
    warm_source.write_text('import Foundation\nstruct Config { let diskAtlasStackFrames: [Int] }\nstruct Params { let diskFlowTime: Float = 0 }\nvar calls = 0\nfunc updateAtlasTexture(time: Double, config: Config, params: Params) throws {\n    precondition(config.diskAtlasStackFrames.count >= 2)\n    calls += 1\n}\nlet p2 = Params()\nfor frames in [[], [1, 2]] {\n    let cfg2 = Config(diskAtlasStackFrames: frames)\n' + guard_block + '}\nprecondition(calls == 1)\nprint("warm reconfig: single/static skipped, temporal updated")\n')
    warm_binary = out / 'warm'
    run(compiler + [str(warm_source), '-o', str(warm_binary)], env=compile_env)
    run([str(warm_binary)])
    results['swift_warm_static_and_temporal_reconfig'] = True
    (out / 'results.json').write_text(json.dumps(results, indent=2))
    print(json.dumps({'passed': results, 'output': str(out)}, indent=2))


if __name__ == '__main__':
    main()
