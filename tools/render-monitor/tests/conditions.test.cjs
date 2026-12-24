const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readConditions, runConditions } = require('../dist/runs/conditions.js');

test('conditions come from the renderer flags of a command, also through a wrapper', () => {
  const flags = ['--width', '3840', '--height', '2160', '--downsample', '2', '--metric', 'kerr', '--spin', '0.9',
    '--bh-mass', '7.953880e+40', '--roll', '-8', '--look', 'cinema-film', '--exposure-mode', 'photographic',
    '--camera-iso', '400', '--camera-shutter', '1/48', '--camera-nd', '27.3', '--hdr-intermediate'];
  const expected = {
    width: 1920, height: 1080, samples: 4, metric: 'kerr', spin: 0.9, solarMasses: 4e10, roll: -8, look: 'cinema-film',
    exposureMode: 'photographic', iso: 400, shutterSeconds: 1 / 48, ndStops: 27.3,
  };
  for (const start of [['/x/Blackhole'], ['bash', './run_pipeline.sh'], ['python3', 'pipeline_eta.py', '--width', '4', '--cmd', '/x/Blackhole']]) {
    const found = readConditions([...start, ...flags]);
    assert.ok(Math.abs(found.solarMasses / 4e10 - 1) < 1e-6);
    assert.deepEqual({ ...found, solarMasses: 4e10 }, expected);
  }
});

test('the scripts give the size in their own way', () => {
  const size = ['--width', '1280', '--height', '720'];
  assert.deepEqual(readConditions(['/bin/bash', '/x/run_pipeline.sh', ...size, '--ssaa', '2']), { width: 1280, height: 720, samples: 4 });
  assert.deepEqual(readConditions(['/bin/bash', '/x/run_pipeline.sh', ...size]), { width: 1280, height: 720 });
  assert.deepEqual(readConditions(['/bin/bash', '/x/run_scene.sh', '--build', '--mri-library', '/l', '--', ...size, '--downsample', '2']),
    { width: 640, height: 360, samples: 4 });
});

test('the first of repeated flags counts, and unusable values are left out', () => {
  assert.deepEqual(readConditions(['Blackhole', '--spin', '0.5', '--spin', '0.9', '--fov', 'wide', '--camera-iso']), { spin: 0.5 });
  assert.equal(readConditions(['Blackhole', '--help']), null);
  assert.equal(readConditions(['python3', 'mock.py', '--width', '4']), null);
});

test('what the renderer reports wins over the command, and odd values are left out', () => {
  const command = ['Blackhole', '--spin', '0.5', '--disk-mdot-edd', '0.1', '--look', 'x'];
  assert.deepEqual(runConditions(command, { spin: 0.9, cameraUsed: false, iso: '400', other: 1, look: 'y'.repeat(200) }),
    { spin: 0.9, eddingtonRate: 0.1, look: 'y'.repeat(80), cameraUsed: false });
  assert.deepEqual(runConditions(command, null), readConditions(command));
  assert.equal(runConditions(['python3', 'mock.py'], null), null);
});
