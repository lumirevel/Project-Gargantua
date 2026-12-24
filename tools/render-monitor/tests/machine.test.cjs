const assert = require('node:assert/strict');
const { test } = require('node:test');
const { MachineService, parseLoad } = require('../dist/machine/machine.service.js');

test('the load is read from the driver counters', () => {
  const output = '"PerformanceStatistics" = {"In use system memory (driver)"=0,"Device Utilization %"=37,"In use system memory"=614498304}';
  assert.deepEqual(parseLoad(output), { utilization: 37, memoryBytes: 614498304 });
  assert.equal(parseLoad('"Device Utilization %"=37'), null);
  assert.equal(parseLoad(''), null);
});

test('it is measured only while a dashboard is open', { skip: process.platform !== 'darwin' }, async () => {
  const published = [];
  const events = { watched: false, publish: (type, data) => published.push([type, data]) };
  const closed = new MachineService(events);
  await closed.sample();
  closed.onModuleDestroy();
  assert.deepEqual(published, []);
  const open = new MachineService({ ...events, watched: true });
  await open.sample();
  open.onModuleDestroy();
  assert.equal(published[0][0], 'machine');
  assert.ok(published[0][1].utilization <= 100 && published[0][1].memoryBytes > 0);
});
