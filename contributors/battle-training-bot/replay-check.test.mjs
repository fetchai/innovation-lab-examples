import assert from 'node:assert/strict';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { verifyFiles } from './replay-check.mjs';

test('routes by recorded rules, reports each file, and fails closed', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'replay-check-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const cases = [
    { header: { rulesVersion: 's1.2.0' }, checksum: 'expected' },
    { header: { rulesVersion: 's1.2.0' }, checksum: 'changed' },
    { header: { rulesVersion: 'unknown' } },
    { header: {} },
  ];
  const files = await Promise.all(cases.map(async (replay, index) => {
    const file = join(dir, `${index}.jsonl`);
    await writeFile(file, JSON.stringify({ ticks: [{ t: 0, h: 123 }], result: { ticks: 1 }, ...replay }));
    return file;
  }));
  const reports = [];
  const rules = { version: 's1.2.0' };
  const sdk = {
    decodeReplay: JSON.parse,
    rulesFor: (version) => version === rules.version ? rules : { version: 'fallback' },
    verifyReplay: (replay, options) => {
      assert.equal(options.rules, rules);
      return { ok: replay.checksum === 'expected', reason: 'checksum mismatch', states: [{}, {}] };
    },
  };
  assert.equal(await verifyFiles([...files, join(dir, 'missing')], sdk, (row) => reports.push(row)), 1);
  assert.deepEqual(reports.map((row) => row.ok), [true, false, false, false, false]);
  assert.match(reports[1].error, /checksum mismatch/);
  assert.match(reports[2].error, /Unsupported rules version/);
  assert.match(reports[3].error, /no rules version/);
  assert.equal(await verifyFiles([files[0]], sdk, () => {}), 0);
});
