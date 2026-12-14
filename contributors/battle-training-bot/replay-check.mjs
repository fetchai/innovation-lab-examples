import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

export async function verifyFiles(files, sdk, report = console.log) {
  let failed = false;
  for (const file of files) {
    try {
      const replay = sdk.decodeReplay(await readFile(file, 'utf8'));
      const version = replay.header?.rulesVersion;
      if (typeof version !== 'string' || !version) {
        throw new Error('Replay has no rules version');
      }
      const rules = sdk.rulesFor(version);
      if (rules?.version !== version) throw new Error(`Unsupported rules version: ${version}`);
      if (replay.ticks.length === 0 || replay.ticks.length !== replay.result?.ticks) {
        throw new Error('Replay tick count does not match the recorded result');
      }
      if (replay.ticks.some((tick, index) => tick.t !== index || !Number.isInteger(tick.h))) {
        throw new Error('Replay contains missing or invalid tick records');
      }
      const result = await sdk.verifyReplay(replay, { rules });
      if (result?.ok !== true) {
        const detail = result?.reason ?? result?.error ?? JSON.stringify(result);
        const position = Number.isInteger(result?.firstMismatch) && result.firstMismatch >= 0
          ? ` at tick ${result.firstMismatch}`
          : '';
        throw new Error(`Replay verification failed: ${detail ?? 'no verdict'}${position}`);
      }
      if (result.states.length !== replay.ticks.length + 1) {
        throw new Error('Simulation stopped before all recorded ticks were checked');
      }
      report({ file, rulesVersion: version, ticks: replay.ticks.length, ok: true });
    } catch (error) {
      failed = true;
      report({ file, ok: false, error: error.message });
    }
  }
  return failed ? 1 : 0;
}

async function main([sdkPath, ...files]) {
  if (!sdkPath || files.length === 0) {
    console.error('Usage: node replay-check.mjs <trusted-local-arena-sim.mjs> <replay.jsonl> [...]');
    return 2;
  }
  try {
    const sdk = await import(pathToFileURL(resolve(sdkPath)).href);
    for (const name of ['decodeReplay', 'rulesFor', 'verifyReplay']) {
      if (typeof sdk[name] !== 'function') throw new Error(`SDK does not export ${name}`);
    }
    return await verifyFiles(files, sdk, (result) => console.log(JSON.stringify(result)));
  } catch (error) {
    console.error(`Cannot load battle.training SDK: ${error.message}`);
    return 2;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  process.exitCode = await main(process.argv.slice(2));
}
