const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readConditions } = require('../dist/runs/conditions.js');

test('conditions come from the renderer flags of a command, also through a wrapper', () => {
  const flags = ['--width', '3840', '--height', '2160', '--downsample', '2', '--metric', 'kerr', '--spin', '0.9',
    '--bh-mass', '7.953880e+40', '--roll', '-8', '--look', 'cinema-film', '--exposure-mode', 'photographic',
    '--camera-iso', '400', '--camera-shutter', '1/48', '--camera-nd', '27.3', '--hdr-intermediate'];
  const expected = {
    width: 1920, height: 1080, samples: 4, metric: 'kerr', spin: 0.9, solarMasses: 4e10, roll: -8, look: 'cinema-film',
    exposureMode: 'photographic', iso: 400, shutter: '1/48', ndStops: 27.3,
  };
  for (const start of [['/x/Blackhole'], ['bash', './run_pipeline.sh'], ['python3', 'pipeline_eta.py', '--width', '4', '--cmd', '/x/Blackhole']]) {
    const found = readConditions([...start, ...flags]);
    assert.ok(Math.abs(found.solarMasses / 4e10 - 1) < 1e-6);
    assert.deepEqual({ ...found, solarMasses: 4e10 }, expected);
  }
});

test('the first of repeated flags counts, and unusable values are left out', () => {
  assert.deepEqual(readConditions(['Blackhole', '--spin', '0.5', '--spin', '0.9', '--fov', 'wide', '--camera-iso']), { spin: 0.5 });
  assert.equal(readConditions(['Blackhole', '--help']), null);
  assert.equal(readConditions(['python3', 'mock.py', '--width', '4']), null);
});
